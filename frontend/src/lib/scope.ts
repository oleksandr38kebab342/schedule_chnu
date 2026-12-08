/**
 * Область дії адміністратора: у яких факультетах і кафедрах він може працювати.
 *
 * /auth/me віддає права плоским списком, без привʼязки до призначень, тому область
 * обчислюємо так: беремо призначення тих ролей, що мають потрібне право (за матрицею
 * нижче), і розгортаємо їх у набір факультетів і кафедр. Бекенд лишається
 * авторитетним — тут лише прибираємо кнопки, які однозначно дадуть 403.
 */

import type { AssignmentRead, CurrentUser, DepartmentOption, FacultyRecord } from '../api/types'

const SUPER = 'super_admin'
const CHIEF = 'chief_admin'
const FACULTY = 'faculty_admin'
const DEPARTMENT = 'department_admin'
const DISPATCHER = 'dispatcher'

const ADMIN_ROLES = [SUPER, CHIEF, FACULTY] as const
const DEPARTMENT_ROLES = [SUPER, CHIEF, FACULTY, DEPARTMENT] as const
const SCHEDULE_ROLES = [SUPER, CHIEF, FACULTY, DISPATCHER] as const

/** Які ролі мають право (для обчислення області). Невідоме право — враховуємо всі призначення. */
export const PERMISSION_ROLES: Readonly<Record<string, readonly string[]>> = {
  'faculty.manage': ADMIN_ROLES,
  'department.manage': DEPARTMENT_ROLES,
  'teacher.manage': DEPARTMENT_ROLES,
  'group.manage': DEPARTMENT_ROLES,
  'subject.manage': DEPARTMENT_ROLES,
  'users.manage': DEPARTMENT_ROLES,
  'room.manage': ADMIN_ROLES,
  'calendar.manage': ADMIN_ROLES,
  'audit.view': ADMIN_ROLES,
  'roles.manage': [SUPER],
  'settings.manage': [SUPER],
}

function rolesFor(permission: string): readonly string[] | undefined {
  if (permission in PERMISSION_ROLES) return PERMISSION_ROLES[permission]
  if (permission.startsWith('schedule.')) return SCHEDULE_ROLES
  return undefined
}

export interface ScopeInfo {
  /** Призначення без області (весь університет) — обмежень немає. */
  isGlobal: boolean
  facultyIds: ReadonlySet<number>
  /** Кафедри разом із підкафедрами й кафедрами обраних факультетів. */
  departmentIds: ReadonlySet<number>
}

type ScopeUser = Pick<CurrentUser, 'assignments' | 'permissions'>
type FacultyRef = Pick<FacultyRecord, 'id'>
type DepartmentRef = Pick<DepartmentOption, 'id' | 'faculty_id' | 'parent_id'>

const NO_SCOPE: ScopeInfo = { isGlobal: false, facultyIds: new Set(), departmentIds: new Set() }

/**
 * Обчислює область дії для одного права.
 * Без цього права (або без призначень) повертає порожню область.
 */
export function computeScope(
  user: ScopeUser | null | undefined,
  permission: string,
  faculties: readonly FacultyRef[],
  departments: readonly DepartmentRef[],
): ScopeInfo {
  if (!user || !user.permissions.includes(permission)) return NO_SCOPE

  const roles = rolesFor(permission)
  const relevant: AssignmentRead[] = user.assignments.filter(
    (assignment) => roles === undefined || roles.includes(assignment.role),
  )

  if (relevant.some((assignment) => assignment.scope_type === null)) {
    const facultyIds = new Set<number>([
      ...faculties.map((faculty) => faculty.id),
      ...departments.map((department) => department.faculty_id),
    ])
    const departmentIds = new Set(departments.map((department) => department.id))
    return { isGlobal: true, facultyIds, departmentIds }
  }

  const facultyIds = new Set<number>()
  const departmentIds = new Set<number>()
  const children = new Map<number, number[]>()
  for (const department of departments) {
    if (department.parent_id === null) continue
    const siblings = children.get(department.parent_id) ?? []
    siblings.push(department.id)
    children.set(department.parent_id, siblings)
  }

  const addSubtree = (rootId: number) => {
    const queue = [rootId]
    while (queue.length > 0) {
      const id = queue.shift() as number
      if (departmentIds.has(id)) continue
      departmentIds.add(id)
      queue.push(...(children.get(id) ?? []))
    }
  }

  for (const assignment of relevant) {
    if (assignment.scope_id === null) continue
    if (assignment.scope_type === 'faculty') facultyIds.add(assignment.scope_id)
    if (assignment.scope_type === 'department') addSubtree(assignment.scope_id)
  }

  for (const department of departments) {
    if (facultyIds.has(department.faculty_id)) departmentIds.add(department.id)
  }

  return { isGlobal: false, facultyIds, departmentIds }
}

/** Чи є хоч якийсь доступ (глобальний, факультетський або кафедральний). */
export function hasAnyScope(scope: ScopeInfo): boolean {
  return scope.isGlobal || scope.facultyIds.size > 0 || scope.departmentIds.size > 0
}

export function canManageFaculty(scope: ScopeInfo, facultyId: number): boolean {
  return scope.isGlobal || scope.facultyIds.has(facultyId)
}

export function canManageDepartment(scope: ScopeInfo, departmentId: number): boolean {
  return scope.isGlobal || scope.departmentIds.has(departmentId)
}

/** Викладач доступний, якщо хоча б одна його кафедра в області. */
export function canManageDepartments(scope: ScopeInfo, departmentIds: readonly number[]): boolean {
  return scope.isGlobal || departmentIds.some((id) => scope.departmentIds.has(id))
}

export function scopedFaculties<T extends FacultyRef>(scope: ScopeInfo, faculties: readonly T[]): T[] {
  return faculties.filter((faculty) => scope.isGlobal || scope.facultyIds.has(faculty.id))
}

export function scopedDepartments<T extends DepartmentRef>(
  scope: ScopeInfo,
  departments: readonly T[],
): T[] {
  return departments.filter((department) => scope.isGlobal || scope.departmentIds.has(department.id))
}

/** Глобальне право (без прив'язки до факультету чи кафедри) — для ресурсів «лише для всього університету». */
export function isGlobalFor(user: ScopeUser | null | undefined, permission: string): boolean {
  return computeScope(user, permission, [], []).isGlobal
}
