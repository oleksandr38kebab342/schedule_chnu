import { describe, expect, it } from 'vitest'

import type { AssignmentRead, DepartmentOption } from '../api/types'
import {
  canManageDepartment,
  canManageDepartments,
  canManageFaculty,
  computeScope,
  hasAnyScope,
  isGlobalFor,
  scopedDepartments,
  scopedFaculties,
} from './scope'

const faculties = [{ id: 1 }, { id: 2 }]

// Факультет 1: кафедра 10 з підкафедрами 11 → 12; факультет 2: кафедра 20.
const departments: Pick<DepartmentOption, 'id' | 'faculty_id' | 'parent_id'>[] = [
  { id: 10, faculty_id: 1, parent_id: null },
  { id: 11, faculty_id: 1, parent_id: 10 },
  { id: 12, faculty_id: 1, parent_id: 11 },
  { id: 20, faculty_id: 2, parent_id: null },
]

function assign(
  role: string,
  scope_type: AssignmentRead['scope_type'] = null,
  scope_id: number | null = null,
): AssignmentRead {
  return { role, scope_type, scope_id, role_name: role, scope_name: null }
}

const DEPARTMENT_PERMS = ['department.manage', 'users.manage', 'group.manage', 'teacher.manage']

describe('область дії адміністратора', () => {
  it('суперадмін без обмежень бачить усі факультети й кафедри', () => {
    const scope = computeScope(
      { assignments: [assign('super_admin')], permissions: DEPARTMENT_PERMS },
      'department.manage',
      faculties,
      departments,
    )

    expect(scope.isGlobal).toBe(true)
    expect([...scope.facultyIds].sort()).toEqual([1, 2])
    expect([...scope.departmentIds].sort()).toEqual([10, 11, 12, 20])
  })

  it('адмін факультету отримує його кафедри разом із підкафедрами, але не чужі', () => {
    const scope = computeScope(
      { assignments: [assign('faculty_admin', 'faculty', 1)], permissions: DEPARTMENT_PERMS },
      'department.manage',
      faculties,
      departments,
    )

    expect(scope.isGlobal).toBe(false)
    expect([...scope.facultyIds]).toEqual([1])
    expect([...scope.departmentIds].sort()).toEqual([10, 11, 12])
    expect(canManageDepartment(scope, 20)).toBe(false)
    expect(canManageFaculty(scope, 2)).toBe(false)
  })

  it('адмін кафедри бачить свою кафедру й нижчі, але не батьківську', () => {
    const scope = computeScope(
      { assignments: [assign('department_admin', 'department', 11)], permissions: DEPARTMENT_PERMS },
      'users.manage',
      faculties,
      departments,
    )

    expect(scope.isGlobal).toBe(false)
    expect(scope.facultyIds.size).toBe(0)
    expect([...scope.departmentIds].sort()).toEqual([11, 12])
    expect(canManageDepartment(scope, 10)).toBe(false)
    expect(canManageDepartment(scope, 12)).toBe(true)
  })

  it('без відповідного права область порожня, навіть за наявності призначення', () => {
    const scope = computeScope(
      { assignments: [assign('faculty_admin', 'faculty', 1)], permissions: ['schedule.export'] },
      'department.manage',
      faculties,
      departments,
    )

    expect(scope.isGlobal).toBe(false)
    expect(hasAnyScope(scope)).toBe(false)
  })

  it('враховує лише ролі, що мають право: диспетчер не дає права на кафедри', () => {
    const scope = computeScope(
      {
        assignments: [assign('dispatcher', 'faculty', 1)],
        permissions: ['department.manage', 'schedule.edit'],
      },
      'department.manage',
      faculties,
      departments,
    )

    expect(hasAnyScope(scope)).toBe(false)
  })

  it('для права розкладу диспетчер має область свого факультету', () => {
    const scope = computeScope(
      { assignments: [assign('dispatcher', 'faculty', 2)], permissions: ['schedule.edit'] },
      'schedule.edit',
      faculties,
      departments,
    )

    expect([...scope.facultyIds]).toEqual([2])
    expect([...scope.departmentIds]).toEqual([20])
  })

  it('студентське призначення не дає адмінських прав', () => {
    const scope = computeScope(
      { assignments: [assign('student')], permissions: ['department.manage'] },
      'department.manage',
      faculties,
      departments,
    )

    expect(hasAnyScope(scope)).toBe(false)
  })

  it('без користувача область порожня', () => {
    expect(hasAnyScope(computeScope(null, 'department.manage', faculties, departments))).toBe(false)
  })

  it('ресурси лише для всього університету вимагають глобального призначення', () => {
    const facultyAdmin = {
      assignments: [assign('faculty_admin', 'faculty', 1)],
      permissions: ['room.manage', 'calendar.manage'],
    }
    const chief = {
      assignments: [assign('chief_admin')],
      permissions: ['room.manage', 'calendar.manage'],
    }

    expect(isGlobalFor(facultyAdmin, 'room.manage')).toBe(false)
    expect(isGlobalFor(facultyAdmin, 'calendar.manage')).toBe(false)
    expect(isGlobalFor(chief, 'room.manage')).toBe(true)
    expect(isGlobalFor(chief, 'calendar.manage')).toBe(true)
  })

  it('викладач доступний, якщо хоча б одна його кафедра в області', () => {
    const scope = computeScope(
      { assignments: [assign('department_admin', 'department', 11)], permissions: DEPARTMENT_PERMS },
      'teacher.manage',
      faculties,
      departments,
    )

    expect(canManageDepartments(scope, [10, 11])).toBe(true)
    expect(canManageDepartments(scope, [10])).toBe(false)
    expect(canManageDepartments(scope, [])).toBe(false)
  })

  it('фільтрує списки кафедр і факультетів за областю', () => {
    const scope = computeScope(
      { assignments: [assign('faculty_admin', 'faculty', 1)], permissions: DEPARTMENT_PERMS },
      'department.manage',
      faculties,
      departments,
    )

    expect(scopedDepartments(scope, departments).map((item) => item.id)).toEqual([10, 11, 12])
    expect(scopedFaculties(scope, faculties).map((item) => item.id)).toEqual([1])
  })
})
