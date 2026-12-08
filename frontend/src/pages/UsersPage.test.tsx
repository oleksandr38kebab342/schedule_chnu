import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { AuthProvider } from '../auth/AuthContext'
import { mockApi } from '../test/mockApi'
import { UsersPage } from './UsersPage'

const me = {
  id: 5,
  email: 'dekan@chnu.edu.ua',
  full_name: 'Олена Коваль',
  is_active: true,
  roles: ['faculty_admin'],
  permissions: ['users.manage', 'department.manage'],
  assignments: [
    {
      role: 'faculty_admin',
      scope_type: 'faculty',
      scope_id: 1,
      role_name: 'Адміністратор факультету',
      scope_name: 'ФТКН',
    },
  ],
  level: 60,
}

const routes: Record<string, unknown> = {
  '/auth/me': me,
  '/users': [
    {
      id: 5,
      email: 'dekan@chnu.edu.ua',
      full_name: 'Олена Коваль',
      is_active: true,
      roles: ['faculty_admin'],
      role_names: ['Адміністратор факультету'],
      assignments: me.assignments,
      can_manage: true,
    },
    {
      id: 7,
      email: 'dispatch@chnu.edu.ua',
      full_name: 'Іван Петренко',
      is_active: true,
      roles: ['dispatcher'],
      role_names: ['Диспетчер'],
      assignments: [
        {
          role: 'dispatcher',
          scope_type: 'faculty',
          scope_id: 1,
          role_name: 'Диспетчер',
          scope_name: 'ФТКН',
        },
      ],
      can_manage: true,
    },
    {
      id: 9,
      email: 'chief@chnu.edu.ua',
      full_name: 'Петро Чиж',
      is_active: true,
      roles: ['chief_admin'],
      role_names: ['Головний адміністратор'],
      assignments: [
        {
          role: 'chief_admin',
          scope_type: null,
          scope_id: null,
          role_name: 'Головний адміністратор',
          scope_name: null,
        },
      ],
      can_manage: false,
    },
  ],
  '/roles': [
    {
      code: 'chief_admin',
      name: 'Головний адміністратор',
      level: 80,
      allowed_scopes: [null],
      grantable: false,
    },
    {
      code: 'faculty_admin',
      name: 'Адміністратор факультету',
      level: 60,
      allowed_scopes: ['faculty'],
      grantable: true,
    },
    { code: 'dispatcher', name: 'Диспетчер', level: 40, allowed_scopes: [null, 'faculty'], grantable: true },
    { code: 'student', name: 'Студент', level: 0, allowed_scopes: [null], grantable: false },
  ],
  '/faculties': [
    { id: 1, name: 'ФТКН', code: 'FTKN', short_name: null, is_active: true },
    { id: 2, name: 'Економічний', code: 'ECO', short_name: null, is_active: true },
  ],
  '/departments': [
    {
      id: 10,
      faculty_id: 1,
      name: 'Кафедра КН',
      code: 'KN',
      short_name: null,
      parent_id: null,
      is_active: true,
    },
    {
      id: 20,
      faculty_id: 2,
      name: 'Кафедра обліку',
      code: 'ACC',
      short_name: null,
      parent_id: null,
      is_active: true,
    },
  ],
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/users']}>
      <AuthProvider>
        <UsersPage />
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('сторінка користувачів', () => {
  beforeEach(() => {
    localStorage.setItem('rozklad.token', 'test-token')
    vi.stubGlobal('fetch', mockApi(routes))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  it('показує призначення чіпами з областю, а чужі записи лише для перегляду', async () => {
    renderPage()

    expect(await screen.findByText('Диспетчер · ФТКН')).toBeInTheDocument()
    expect(screen.getAllByText('Адміністратор факультету · ФТКН').length).toBeGreaterThan(0)

    expect(screen.getByRole('button', { name: 'Редагувати Іван Петренко' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Редагувати Петро Чиж' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Видалити Петро Чиж' })).not.toBeInTheDocument()
  })

  it('у формі нового користувача пропонує лише дозволені ролі й області свого факультету', async () => {
    renderPage()
    await screen.findByText('Диспетчер · ФТКН')

    fireEvent.click(screen.getByRole('button', { name: /Додати користувача/ }))
    const dialog = screen.getByRole('dialog')

    const roleSelect = within(dialog).getByRole('combobox', { name: 'Роль, призначення 1' })
    expect(within(roleSelect).getAllByRole('option').map((item) => item.textContent)).toEqual([
      'Адміністратор факультету',
      'Диспетчер',
    ])
    expect(roleSelect).toHaveValue('dispatcher')

    const scopeSelect = within(dialog).getByRole('combobox', { name: 'Область дії, призначення 1' })
    expect(within(scopeSelect).getAllByRole('option').map((item) => item.textContent)).toEqual([
      'ФТКН',
    ])
    expect(scopeSelect).toHaveValue('faculty:1')
  })

  it('не відправляє форму, якщо призначення повторюються', async () => {
    renderPage()
    await screen.findByText('Диспетчер · ФТКН')

    fireEvent.click(screen.getByRole('button', { name: /Додати користувача/ }))
    const dialog = screen.getByRole('dialog')
    // Другий рядок — та сама роль і та сама область, що й перший.
    fireEvent.click(within(dialog).getByRole('button', { name: /Додати роль/ }))
    fireEvent.change(within(dialog).getByRole('combobox', { name: 'Роль, призначення 2' }), {
      target: { value: 'dispatcher' },
    })

    fireEvent.change(within(dialog).getByLabelText('Імʼя та прізвище'), {
      target: { value: 'Нова Людина' },
    })
    fireEvent.change(within(dialog).getByLabelText('Email'), {
      target: { value: 'new@chnu.edu.ua' },
    })
    fireEvent.change(within(dialog).getByLabelText('Пароль'), {
      target: { value: 'longpassword' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Зберегти' }))

    expect(
      await within(dialog).findByText('Призначення ролі «Диспетчер» повторюється'),
    ).toBeInTheDocument()
    const posts = vi
      .mocked(fetch)
      .mock.calls.filter(([, init]) => (init as RequestInit | undefined)?.method === 'POST')
    expect(posts).toHaveLength(0)
  })

  it('зберігає призначення через PATCH у форматі assignments', async () => {
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Редагувати Іван Петренко' }))
    const dialog = screen.getByRole('dialog')

    fireEvent.click(within(dialog).getByRole('button', { name: 'Зберегти' }))

    await waitFor(() => {
      const patch = vi
        .mocked(fetch)
        .mock.calls.find(
          ([url, init]) =>
            String(url).endsWith('/users/7') && (init as RequestInit | undefined)?.method === 'PATCH',
        )
      expect(patch).toBeDefined()
      const body = JSON.parse(String((patch as [string, RequestInit])[1].body))
      expect(body.roles).toBeUndefined()
      expect(body.assignments).toEqual([{ role: 'dispatcher', scope_type: 'faculty', scope_id: 1 }])
    })
  })
})
