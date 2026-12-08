import { describe, expect, it } from 'vitest'

import { ApiError } from '../api/client'
import type { RoleOption } from '../api/types'
import {
  assignmentFromDraft,
  assignmentLabel,
  parseScopeValue,
  scopeGroupsFor,
  scopeValueOf,
  validateDrafts,
  type AssignmentDraft,
} from './assignments'
import { errorText } from './errors'

const teacherRole: RoleOption = {
  code: 'teacher',
  name: 'Викладач',
  level: 10,
  allowed_scopes: [null, 'faculty', 'department'],
  grantable: true,
}
const facultyAdminRole: RoleOption = {
  code: 'faculty_admin',
  name: 'Адміністратор факультету',
  level: 60,
  allowed_scopes: ['faculty'],
  grantable: true,
}
const chiefRole: RoleOption = {
  code: 'chief_admin',
  name: 'Головний адміністратор',
  level: 80,
  allowed_scopes: [null],
  grantable: true,
}

const faculties = [
  { id: 1, name: 'ФТКН' },
  { id: 2, name: 'Економічний' },
]
const departments = [
  { id: 10, name: 'Кафедра КН', faculty_id: 1 },
  { id: 11, name: 'Кафедра ПЗ', faculty_id: 1 },
  { id: 20, name: 'Кафедра обліку', faculty_id: 2 },
]

describe('значення області у формі', () => {
  it('кодує й декодує global, факультет і кафедру', () => {
    expect(scopeValueOf({ scope_type: null, scope_id: null })).toBe('global')
    expect(scopeValueOf({ scope_type: 'faculty', scope_id: 3 })).toBe('faculty:3')
    expect(parseScopeValue('department:7')).toEqual({ scope_type: 'department', scope_id: 7 })
    expect(parseScopeValue('global')).toEqual({ scope_type: null, scope_id: null })
  })

  it('порожнє або зіпсоване значення не розбирається', () => {
    expect(parseScopeValue('')).toBeNull()
    expect(parseScopeValue('faculty:x')).toBeNull()
    expect(parseScopeValue('region:1')).toBeNull()
  })
})

describe('варіанти області для ролі', () => {
  it('роль з усіма областями пропонує університет, факультети й кафедри за факультетом', () => {
    const groups = scopeGroupsFor(teacherRole, { allowGlobal: true, faculties, departments })

    expect(groups.map((group) => group.label)).toEqual([
      null,
      'Факультети',
      'Кафедри · ФТКН',
      'Кафедри · Економічний',
    ])
    expect(groups[0].options).toEqual([{ value: 'global', label: 'Весь університет' }])
    expect(groups[2].options.map((option) => option.value)).toEqual([
      'department:10',
      'department:11',
    ])
  })

  it('без права на весь університет загальний варіант не пропонується', () => {
    const groups = scopeGroupsFor(teacherRole, { allowGlobal: false, faculties, departments })

    expect(groups.flatMap((group) => group.options).some((option) => option.value === 'global')).toBe(
      false,
    )
  })

  it('адмін факультету бачить лише факультети', () => {
    const groups = scopeGroupsFor(facultyAdminRole, { allowGlobal: true, faculties, departments })

    expect(groups).toEqual([
      {
        label: 'Факультети',
        options: [
          { value: 'faculty:1', label: 'ФТКН' },
          { value: 'faculty:2', label: 'Економічний' },
        ],
      },
    ])
  })

  it('роль лише з «весь університет» без права на нього не має варіантів', () => {
    expect(scopeGroupsFor(chiefRole, { allowGlobal: false, faculties, departments })).toEqual([])
    expect(
      scopeGroupsFor(chiefRole, { allowGlobal: true, faculties, departments })[0].options,
    ).toEqual([{ value: 'global', label: 'Весь університет' }])
  })

  it('кафедри без відомого факультету потрапляють у окрему групу', () => {
    const groups = scopeGroupsFor(
      { ...teacherRole, allowed_scopes: ['department'] },
      { allowGlobal: false, faculties: [], departments: [{ id: 5, name: 'Сирота', faculty_id: 9 }] },
    )

    expect(groups[0].label).toBe('Кафедри · Без факультету')
  })
})

describe('перевірка рядків призначень', () => {
  const draft = (role: string, scope: string): AssignmentDraft => ({ key: `${role}${scope}`, role, scope })
  const roleName = (code: string) => (code === 'faculty_admin' ? 'Адміністратор факультету' : code)

  it('вимагає хоча б один рядок', () => {
    expect(validateDrafts([], roleName)).toBe('Додайте хоча б одне призначення ролі')
  })

  it('вимагає область для кожної ролі', () => {
    expect(validateDrafts([draft('faculty_admin', '')], roleName)).toBe(
      'Оберіть область дії для ролі «Адміністратор факультету»',
    )
  })

  it('відхиляє повторне призначення тієї самої ролі в тій самій області', () => {
    expect(
      validateDrafts([draft('faculty_admin', 'faculty:1'), draft('faculty_admin', 'faculty:1')], roleName),
    ).toBe('Призначення ролі «Адміністратор факультету» повторюється')
  })

  it('коректні рядки проходять перевірку й перетворюються на призначення', () => {
    const drafts = [draft('faculty_admin', 'faculty:1'), draft('chief_admin', 'global')]

    expect(validateDrafts(drafts, roleName)).toBeNull()
    expect(drafts.map(assignmentFromDraft)).toEqual([
      { role: 'faculty_admin', scope_type: 'faculty', scope_id: 1 },
      { role: 'chief_admin', scope_type: null, scope_id: null },
    ])
  })

  it('рядок без ролі чи зі зіпсованою областю не стає призначенням', () => {
    expect(assignmentFromDraft(draft('', 'global'))).toBeNull()
    expect(assignmentFromDraft(draft('teacher', ''))).toBeNull()
  })
})

describe('підпис чіпа призначення', () => {
  it('показує роль і область, якщо вона є', () => {
    expect(
      assignmentLabel({
        role: 'faculty_admin',
        scope_type: 'faculty',
        scope_id: 1,
        role_name: 'Адміністратор факультету',
        scope_name: 'ФТКН',
      }),
    ).toBe('Адміністратор факультету · ФТКН')
  })

  it('для загального призначення лишає тільки назву ролі', () => {
    expect(
      assignmentLabel({
        role: 'super_admin',
        scope_type: null,
        scope_id: null,
        role_name: 'Суперадміністратор',
        scope_name: null,
      }),
    ).toBe('Суперадміністратор')
  })
})

describe('тексти помилок для користувача', () => {
  it('403 без пояснення від сервера називає причину прямо', () => {
    expect(errorText(new ApiError(403, 'Помилка запиту (403)'), 'x')).toBe(
      'Недостатньо прав для цієї дії. Зверніться до адміністратора вищого рівня.',
    )
  })

  it('пояснення сервера показується як є', () => {
    expect(errorText(new ApiError(403, 'Не можна видати роль super_admin'), 'x')).toBe(
      'Не можна видати роль super_admin',
    )
    expect(errorText(new ApiError(409, 'Є заняття'), 'x')).toBe('Є заняття')
  })

  it('невідома помилка дає запасний текст', () => {
    expect(errorText('boom', 'Запасний текст')).toBe('Запасний текст')
  })
})
