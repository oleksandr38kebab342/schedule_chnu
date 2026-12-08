import { useState } from 'react'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { DepartmentOption, FacultyRecord, RoleOption } from '../api/types'
import type { AssignmentDraft } from '../lib/assignments'
import { AssignmentsEditor } from './AssignmentsEditor'

const roles: RoleOption[] = [
  {
    code: 'faculty_admin',
    name: 'Адміністратор факультету',
    level: 60,
    allowed_scopes: ['faculty'],
    grantable: true,
  },
  { code: 'dispatcher', name: 'Диспетчер', level: 40, allowed_scopes: [null, 'faculty'], grantable: true },
]

const faculties = [
  { id: 1, name: 'ФТКН', code: 'FTKN', short_name: null, is_active: true },
  { id: 2, name: 'Економічний', code: 'ECO', short_name: null, is_active: true },
] as FacultyRecord[]

const departments = [
  {
    id: 10,
    name: 'Кафедра КН',
    faculty_id: 1,
    code: 'KN',
    short_name: null,
    parent_id: null,
    is_active: true,
  },
] as DepartmentOption[]

/** Керований вхід: тримає стан і віддає останнє значення тесту. */
function Harness({
  initial,
  allowGlobal = false,
  onValue,
}: {
  initial: AssignmentDraft[]
  allowGlobal?: boolean
  onValue: (drafts: AssignmentDraft[]) => void
}) {
  const [drafts, setDrafts] = useState(initial)
  onValue(drafts)
  return (
    <AssignmentsEditor
      drafts={drafts}
      roles={roles}
      faculties={faculties}
      departments={departments}
      allowGlobal={allowGlobal}
      onChange={setDrafts}
    />
  )
}

describe('редактор призначень', () => {
  it('для ролі з областю «факультет» пропонує лише факультети', () => {
    render(
      <Harness
        initial={[{ key: 'a', role: 'faculty_admin', scope: 'faculty:1' }]}
        onValue={() => {}}
      />,
    )

    const scope = screen.getByRole('combobox', { name: 'Область дії, призначення 1' })
    const options = within(scope).getAllByRole('option').map((option) => option.textContent)
    expect(options).toEqual(['ФТКН', 'Економічний'])
    expect(scope).toHaveValue('faculty:1')
  })

  it('при зміні ролі область скидається, якщо вона недопустима для нової ролі', () => {
    let latest: AssignmentDraft[] = []
    render(
      <Harness
        initial={[{ key: 'a', role: 'dispatcher', scope: 'global' }]}
        allowGlobal
        onValue={(drafts) => {
          latest = drafts
        }}
      />,
    )

    fireEvent.change(screen.getByRole('combobox', { name: 'Роль, призначення 1' }), {
      target: { value: 'faculty_admin' },
    })

    // «Весь університет» адміну факультету недоступний — беремо перший факультет.
    expect(latest[0]).toEqual({ key: 'a', role: 'faculty_admin', scope: 'faculty:1' })
    expect(
      within(screen.getByRole('combobox', { name: 'Область дії, призначення 1' })).getAllByRole(
        'option',
      ),
    ).toHaveLength(2)
  })

  it('зберігає область, якщо вона допустима для нової ролі', () => {
    let latest: AssignmentDraft[] = []
    render(
      <Harness
        initial={[{ key: 'a', role: 'faculty_admin', scope: 'faculty:2' }]}
        allowGlobal
        onValue={(drafts) => {
          latest = drafts
        }}
      />,
    )

    fireEvent.change(screen.getByRole('combobox', { name: 'Роль, призначення 1' }), {
      target: { value: 'dispatcher' },
    })

    expect(latest[0]).toEqual({ key: 'a', role: 'dispatcher', scope: 'faculty:2' })
  })

  it('додає рядок із роллю за замовчуванням і прибирає рядок', () => {
    let latest: AssignmentDraft[] = []
    render(
      <Harness
        initial={[{ key: 'a', role: 'faculty_admin', scope: 'faculty:1' }]}
        onValue={(drafts) => {
          latest = drafts
        }}
      />,
    )

    // Єдиний рядок не можна прибрати — останнє призначення залишається.
    expect(screen.getByRole('button', { name: 'Прибрати призначення 1' })).toBeDisabled()

    fireEvent.click(screen.getByRole('button', { name: /Додати роль/ }))
    expect(latest).toHaveLength(2)
    expect(latest[1].role).toBe('faculty_admin')
    expect(latest[1].scope).toBe('faculty:1')

    fireEvent.click(screen.getByRole('button', { name: 'Прибрати призначення 2' }))
    expect(latest).toHaveLength(1)
    expect(latest[0].key).toBe('a')
  })

  it('показує підказку, якщо область ще не обрано', () => {
    render(
      <Harness initial={[{ key: 'a', role: 'dispatcher', scope: '' }]} onValue={() => {}} />,
    )

    expect(screen.getByRole('option', { name: 'Оберіть область' })).toBeInTheDocument()
  })
})
