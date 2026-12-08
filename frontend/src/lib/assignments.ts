/** Рядки редактора призначень ролей: перетворення між формою та API-типами. */

import type {
  AssignmentRead,
  DepartmentOption,
  FacultyRecord,
  RoleAssignment,
  RoleOption,
} from '../api/types'

/** Значення select області: "global", "faculty:12" або "department:7". Порожнє — ще не обрано. */
export const GLOBAL_SCOPE = 'global'

export interface AssignmentDraft {
  key: string
  role: string
  scope: string
}

export interface ScopeOption {
  value: string
  label: string
}

export interface ScopeGroup {
  /** Підпис групи (optgroup); null — окремі пункти без групи. */
  label: string | null
  options: ScopeOption[]
}

let draftCounter = 0

export function newDraftKey(): string {
  draftCounter += 1
  return `assignment-${draftCounter}`
}

type ScopeFields = Pick<RoleAssignment, 'scope_type' | 'scope_id'>

export function scopeValueOf({ scope_type, scope_id }: ScopeFields): string {
  if (scope_type === null) return GLOBAL_SCOPE
  if (scope_id === null) return ''
  return `${scope_type}:${scope_id}`
}

/** Обернене до scopeValueOf; null — якщо значення порожнє або зіпсоване. */
export function parseScopeValue(value: string): ScopeFields | null {
  if (value === GLOBAL_SCOPE) return { scope_type: null, scope_id: null }
  const match = /^(faculty|department):(\d+)$/.exec(value)
  if (!match) return null
  return { scope_type: match[1] as 'faculty' | 'department', scope_id: Number(match[2]) }
}

export function draftFromAssignment(assignment: RoleAssignment, key: string = newDraftKey()): AssignmentDraft {
  return { key, role: assignment.role, scope: scopeValueOf(assignment) }
}

export function assignmentFromDraft(draft: AssignmentDraft): RoleAssignment | null {
  const scope = parseScopeValue(draft.scope)
  if (!draft.role || !scope) return null
  return { role: draft.role, ...scope }
}

/**
 * Групи варіантів області для ролі. Загальний варіант — лише якщо allowGlobal;
 * кафедри групуються за факультетом.
 */
export function scopeGroupsFor(
  role: RoleOption | undefined,
  options: {
    allowGlobal: boolean
    faculties: readonly Pick<FacultyRecord, 'id' | 'name'>[]
    departments: readonly Pick<DepartmentOption, 'id' | 'name' | 'faculty_id'>[]
    /** Факультети для підписів кафедр; за замовчуванням — faculties. */
    allFaculties?: readonly Pick<FacultyRecord, 'id' | 'name'>[]
  },
): ScopeGroup[] {
  if (!role) return []
  const groups: ScopeGroup[] = []
  const allowed = new Set(role.allowed_scopes)

  if (allowed.has(null) && options.allowGlobal) {
    groups.push({ label: null, options: [{ value: GLOBAL_SCOPE, label: 'Весь університет' }] })
  }

  if (allowed.has('faculty') && options.faculties.length > 0) {
    groups.push({
      label: 'Факультети',
      options: options.faculties.map((faculty) => ({
        value: `faculty:${faculty.id}`,
        label: faculty.name,
      })),
    })
  }

  if (allowed.has('department') && options.departments.length > 0) {
    const facultyNames = new Map(
      (options.allFaculties ?? options.faculties).map((faculty) => [faculty.id, faculty.name]),
    )
    const byFaculty = new Map<number, ScopeOption[]>()
    for (const department of options.departments) {
      const list = byFaculty.get(department.faculty_id) ?? []
      list.push({ value: `department:${department.id}`, label: department.name })
      byFaculty.set(department.faculty_id, list)
    }
    for (const [facultyId, list] of byFaculty) {
      const facultyName = facultyNames.get(facultyId) ?? 'Без факультету'
      groups.push({ label: `Кафедри · ${facultyName}`, options: list })
    }
  }

  return groups
}

export function firstScopeValue(groups: readonly ScopeGroup[]): string {
  return groups[0]?.options[0]?.value ?? ''
}

export function hasScopeValue(groups: readonly ScopeGroup[], value: string): boolean {
  return groups.some((group) => group.options.some((option) => option.value === value))
}

/** Перша помилка у рядках форми або null, якщо все заповнено коректно. */
export function validateDrafts(
  drafts: readonly AssignmentDraft[],
  roleName: (code: string) => string,
): string | null {
  if (drafts.length === 0) return 'Додайте хоча б одне призначення ролі'
  const seen = new Set<string>()
  for (const draft of drafts) {
    if (!draft.role) return 'Оберіть роль для кожного призначення'
    if (parseScopeValue(draft.scope) === null) {
      return `Оберіть область дії для ролі «${roleName(draft.role)}»`
    }
    const signature = `${draft.role}|${draft.scope}`
    if (seen.has(signature)) return `Призначення ролі «${roleName(draft.role)}» повторюється`
    seen.add(signature)
  }
  return null
}

/** Текст чіпа в таблиці: «Адміністратор факультету · ФТКН» або лише назва ролі. */
export function assignmentLabel(assignment: AssignmentRead): string {
  return assignment.scope_name ? `${assignment.role_name} · ${assignment.scope_name}` : assignment.role_name
}
