import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { adminApi } from './endpoints'
import { mockApi } from '../test/mockApi'

describe('контракт API користувачів, факультетів і кафедр', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('видалення факультету надсилає confirm=true', async () => {
    const fetchMock = mockApi({ 'DELETE /faculties/3': null })
    vi.stubGlobal('fetch', fetchMock)

    await adminApi.deleteFaculty(3)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/faculties/3?confirm=true')
    expect(init.method).toBe('DELETE')
  })

  it('delete-impact для факультету й кафедри читаються з правильних шляхів', async () => {
    const impact = { departments: 1, groups: 2, subgroups: 0, teachers: 3, lessons: 0 }
    const fetchMock = mockApi({
      '/faculties/3/delete-impact': impact,
      '/departments/9/delete-impact': impact,
    })
    vi.stubGlobal('fetch', fetchMock)

    await expect(adminApi.facultyDeleteImpact(3)).resolves.toEqual(impact)
    await expect(adminApi.departmentDeleteImpact(9)).resolves.toEqual(impact)
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      '/api/v1/faculties/3/delete-impact',
      '/api/v1/departments/9/delete-impact',
    ])
  })

  it('видалення кафедри не додає confirm', async () => {
    const fetchMock = mockApi({ 'DELETE /departments/9': null })
    vi.stubGlobal('fetch', fetchMock)

    await adminApi.deleteDepartment(9)

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/departments/9')
  })

  it('створення користувача надсилає призначення замість ролей', async () => {
    const fetchMock = mockApi({
      'POST /users': { id: 1 },
    })
    vi.stubGlobal('fetch', fetchMock)

    await adminApi.createUser({
      email: 'a@chnu.edu.ua',
      full_name: 'Олена Коваль',
      password: 'longpassword',
      is_active: true,
      assignments: [{ role: 'faculty_admin', scope_type: 'faculty', scope_id: 1 }],
    })

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const body = JSON.parse(String(init.body))
    expect(body.roles).toBeUndefined()
    expect(body.assignments).toEqual([
      { role: 'faculty_admin', scope_type: 'faculty', scope_id: 1 },
    ])
  })
})
