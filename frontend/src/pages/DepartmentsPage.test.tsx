import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { AuthProvider } from '../auth/AuthContext'
import { mockApi, Reply } from '../test/mockApi'
import { DepartmentsPage } from './DepartmentsPage'

const departments = [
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
]

const faculties = [
  { id: 1, name: 'ФТКН', code: 'FTKN', short_name: null, is_active: true },
  { id: 2, name: 'Економічний', code: 'ECO', short_name: null, is_active: true },
]

const impactOk = { departments: 0, groups: 0, subgroups: 0, teachers: 1, lessons: 0 }

function userWith(assignments: unknown[], level: number, permissions = ['department.manage']) {
  return {
    id: 1,
    email: 'admin@chnu.edu.ua',
    full_name: 'Тест Адмін',
    is_active: true,
    roles: [],
    permissions,
    assignments,
    level,
  }
}

const SUPER = userWith(
  [
    {
      role: 'super_admin',
      scope_type: null,
      scope_id: null,
      role_name: 'Суперадміністратор',
      scope_name: null,
    },
  ],
  100,
)

const FACULTY_ADMIN = userWith(
  [
    {
      role: 'faculty_admin',
      scope_type: 'faculty',
      scope_id: 1,
      role_name: 'Адміністратор факультету',
      scope_name: 'ФТКН',
    },
  ],
  60,
)

function renderAs(me: unknown, routes: Record<string, unknown>) {
  localStorage.setItem('rozklad.token', 'test-token')
  const fetchMock = mockApi({ '/auth/me': me, '/departments': departments, '/faculties': faculties, ...routes })
  vi.stubGlobal('fetch', fetchMock)
  render(
    <MemoryRouter initialEntries={['/departments']}>
      <AuthProvider>
        <DepartmentsPage />
      </AuthProvider>
    </MemoryRouter>,
  )
  return fetchMock
}

describe('сторінка кафедр', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('видалення блокується, якщо на кафедрі є заняття', async () => {
    renderAs(SUPER, {
      '/departments/10/delete-impact': { ...impactOk, lessons: 2 },
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Видалити кафедру Кафедра КН' }))
    const dialog = await screen.findByRole('dialog')

    expect(
      await within(dialog).findByText(
        'Видалити неможливо: спершу видаліть або перенесіть 2 занять.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Видалити' })).toBeDisabled()
  })

  it('після перевірки наслідків видаляє кафедру', async () => {
    const fetchMock = renderAs(SUPER, {
      '/departments/10/delete-impact': impactOk,
      'DELETE /departments/10': null,
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Видалити кафедру Кафедра КН' }))
    const dialog = await screen.findByRole('dialog')
    expect(
      await within(dialog).findByText(
        'Буде видалено: 0 кафедр, 0 груп, 0 підгруп; відʼєднано викладачів: 1.',
      ),
    ).toBeInTheDocument()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Видалити' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          ([url, init]) =>
            String(url).endsWith('/departments/10') &&
            (init as RequestInit | undefined)?.method === 'DELETE',
        ),
      ).toBe(true),
    )
    expect(await screen.findByText('Кафедру Кафедра КН видалено')).toBeInTheDocument()
  })

  it('показує пояснення, якщо наслідки не вдалося перевірити', async () => {
    renderAs(SUPER, {
      '/departments/10/delete-impact': new Reply(403, { detail: 'Немає права видаляти цю кафедру' }),
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Видалити кафедру Кафедра КН' }))
    const dialog = await screen.findByRole('dialog')

    expect(await within(dialog).findByText('Немає права видаляти цю кафедру')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Видалити' })).toBeDisabled()
  })

  it('адмін факультету керує лише кафедрами свого факультету', async () => {
    renderAs(FACULTY_ADMIN, {})

    expect(await screen.findByRole('button', { name: 'Редагувати кафедру Кафедра КН' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Видалити кафедру Кафедра КН' })).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Редагувати кафедру Кафедра обліку' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Видалити кафедру Кафедра обліку' }),
    ).not.toBeInTheDocument()
  })

  it('у формі кафедри адмін факультету бачить лише свій факультет', async () => {
    renderAs(FACULTY_ADMIN, {})

    fireEvent.click(await screen.findByRole('button', { name: /Додати кафедру/ }))
    const dialog = await screen.findByRole('dialog')
    // Єдиний select у формі кафедри — це факультет.
    const select = within(dialog).getByRole('combobox')

    expect(within(select).getAllByRole('option').map((item) => item.textContent)).toEqual([
      'Оберіть факультет',
      'ФТКН',
    ])
  })
})

const FACULTY_PERMISSIONS = ['department.manage', 'faculty.manage']

const SUPER_FACULTIES = userWith(
  [
    {
      role: 'super_admin',
      scope_type: null,
      scope_id: null,
      role_name: 'Суперадміністратор',
      scope_name: null,
    },
  ],
  100,
  FACULTY_PERMISSIONS,
)

const FACULTY_ADMIN_FACULTIES = userWith(
  [
    {
      role: 'faculty_admin',
      scope_type: 'faculty',
      scope_id: 1,
      role_name: 'Адміністратор факультету',
      scope_name: 'ФТКН',
    },
  ],
  60,
  FACULTY_PERMISSIONS,
)

/** Усі запити, крім GET: змінюючі виклики з URL і методом. */
function writesOf(fetchMock: ReturnType<typeof mockApi>) {
  return fetchMock.mock.calls
    .map(([url, init]) => ({ url: String(url), method: (init as RequestInit | undefined)?.method ?? 'GET' }))
    .filter((call) => call.method !== 'GET')
}

/** Тіло змінюючого запиту з потрібним методом (після збереження сторінка перечитує GET-и). */
function bodyOf(fetchMock: ReturnType<typeof mockApi>, method: string) {
  const call = fetchMock.mock.calls.find(
    ([, init]) => (init as RequestInit | undefined)?.method === method,
  )
  return JSON.parse(String((call?.[1] as RequestInit | undefined)?.body))
}

describe('сторінка факультетів', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('загальний адмін бачить додавання і видалення факультетів', async () => {
    renderAs(SUPER_FACULTIES, {})

    expect(await screen.findByRole('button', { name: 'Редагувати факультет ФТКН' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Додати факультет' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Видалити факультет ФТКН' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Видалити факультет Економічний' })).toBeInTheDocument()
  })

  it('адмін факультету бачить лише редагування свого факультету', async () => {
    renderAs(FACULTY_ADMIN_FACULTIES, {})

    expect(await screen.findByRole('button', { name: 'Редагувати факультет ФТКН' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Додати факультет' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Видалити факультет ФТКН' })).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Редагувати факультет Економічний' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Видалити факультет Економічний' }),
    ).not.toBeInTheDocument()
  })

  it('видалення спершу перевіряє наслідки, потім шле DELETE з confirm=true', async () => {
    const fetchMock = renderAs(SUPER_FACULTIES, {
      '/faculties/1/delete-impact': { departments: 1, groups: 0, subgroups: 0, teachers: 0, lessons: 0 },
      'DELETE /faculties/1': null,
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Видалити факультет ФТКН' }))
    const dialog = await screen.findByRole('dialog')
    expect(
      await within(dialog).findByText(
        'Буде видалено: 1 кафедр, 0 груп, 0 підгруп; відʼєднано викладачів: 0.',
      ),
    ).toBeInTheDocument()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Видалити' }))

    await waitFor(() =>
      expect(writesOf(fetchMock)).toEqual([
        { url: '/api/v1/faculties/1?confirm=true', method: 'DELETE' },
      ]),
    )
    const calls = fetchMock.mock.calls.map(([url, init]) => `${(init as RequestInit | undefined)?.method ?? 'GET'} ${url}`)
    expect(calls.indexOf('GET /api/v1/faculties/1/delete-impact')).toBeLessThan(
      calls.indexOf('DELETE /api/v1/faculties/1?confirm=true'),
    )
    expect(await screen.findByText('Факультет ФТКН видалено')).toBeInTheDocument()
  })

  it('якщо на факультеті є заняття, видалити не можна', async () => {
    const fetchMock = renderAs(SUPER_FACULTIES, {
      '/faculties/2/delete-impact': { departments: 1, groups: 2, subgroups: 0, teachers: 0, lessons: 3 },
      'DELETE /faculties/2': null,
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Видалити факультет Економічний' }))
    const dialog = await screen.findByRole('dialog')

    expect(
      await within(dialog).findByText(
        'Видалити неможливо: спершу видаліть або перенесіть 3 занять.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Видалити' })).toBeDisabled()
    expect(writesOf(fetchMock)).toEqual([])
  })

  it('створення факультету шле назву, код і скорочення без is_active', async () => {
    const fetchMock = renderAs(SUPER_FACULTIES, {
      'POST /faculties': { id: 3, name: 'Інженерний', code: 'ENG', short_name: null, is_active: true },
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Додати факультет' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Назва'), { target: { value: ' Інженерний ' } })
    fireEvent.change(within(dialog).getByLabelText('Код'), { target: { value: 'ENG' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Зберегти' }))

    await waitFor(() => expect(writesOf(fetchMock)).toHaveLength(1))
    expect(writesOf(fetchMock)[0]).toEqual({ url: '/api/v1/faculties', method: 'POST' })
    expect(bodyOf(fetchMock, 'POST')).toEqual({ name: 'Інженерний', code: 'ENG', short_name: null })
    expect(await screen.findByText('Факультет додано')).toBeInTheDocument()
  })

  it('редагування не надсилає код, бо він незмінний', async () => {
    const fetchMock = renderAs(FACULTY_ADMIN_FACULTIES, {
      'PATCH /faculties/1': { id: 1, name: 'ФТКН нова', code: 'FTKN', short_name: 'ФТКН', is_active: true },
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Редагувати факультет ФТКН' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText('Код')).toBeDisabled()
    fireEvent.change(within(dialog).getByLabelText('Назва'), { target: { value: 'ФТКН нова' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Зберегти' }))

    await waitFor(() => expect(writesOf(fetchMock)).toHaveLength(1))
    expect(writesOf(fetchMock)[0]).toEqual({ url: '/api/v1/faculties/1', method: 'PATCH' })
    // У фікстурі скорочення порожнє, тож на сервер іде null, а не пустий рядок.
    expect(bodyOf(fetchMock, 'PATCH')).toEqual({
      name: 'ФТКН нова',
      short_name: null,
      is_active: true,
    })
    expect(await screen.findByText('Факультет оновлено')).toBeInTheDocument()
  })
})
