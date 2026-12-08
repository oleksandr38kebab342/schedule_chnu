import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { Navigate } from 'react-router-dom'

import { adminApi } from '../api/endpoints'
import type {
  DeleteImpact,
  DepartmentOption,
  DepartmentPayload,
  FacultyRecord,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { DeleteImpactDialog } from '../components/DeleteImpactDialog'
import { Dialog } from '../components/Dialog'
import { EmptyState, ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { FacultiesPanel } from '../components/FacultiesPanel'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { ManageNav } from '../components/ManageNav'
import { errorText } from '../lib/errors'
import {
  canManageDepartment,
  computeScope,
  scopedDepartments,
  scopedFaculties,
  type ScopeInfo,
} from '../lib/scope'

export function DepartmentsPage() {
  const { user, loading: authLoading, can, isGlobal } = useAuth()
  const canManage = can('department.manage')
  const canManageFaculties = can('faculty.manage')

  const [departments, setDepartments] = useState<DepartmentOption[]>([])
  const [faculties, setFaculties] = useState<FacultyRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [editing, setEditing] = useState<DepartmentOption | 'new' | null>(null)
  const [deleting, setDeleting] = useState<DepartmentOption | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)
  const [impact, setImpact] = useState<DeleteImpact | null>(null)
  const [impactError, setImpactError] = useState<string | null>(null)
  /** Відповіді delete-impact для вже закритого вікна ігноруємо. */
  const impactRequest = useRef(0)

  const scope = useMemo(
    () => computeScope(user, 'department.manage', faculties, departments),
    [user, faculties, departments],
  )
  const facultyScope = useMemo(
    () => computeScope(user, 'faculty.manage', faculties, departments),
    [user, faculties, departments],
  )
  // Нову кафедру можна створити, лише якщо є факультет у межах області.
  const canCreate = useMemo(
    () => dialogFaculties(scope, faculties, departments, null).length > 0,
    [scope, faculties, departments],
  )

  const load = () => {
    let active = true
    setLoading(true)
    setError(null)
    Promise.all([
      canManage ? adminApi.departments() : Promise.resolve<DepartmentOption[]>([]),
      canManage || canManageFaculties
        ? adminApi.faculties()
        : Promise.resolve<FacultyRecord[]>([]),
    ])
      .then(([departmentList, facultyList]) => {
        if (!active) return
        setDepartments(departmentList)
        setFaculties(facultyList)
      })
      .catch((cause: Error) => {
        if (active) setError(cause.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }

  useEffect(load, [canManage, canManageFaculties])

  const facultyNames = useMemo(
    () => new Map(faculties.map((faculty) => [faculty.id, faculty.name])),
    [faculties],
  )

  const needle = useDeferredValue(query).trim().toLocaleLowerCase('uk')
  const visibleDepartments = useMemo(() => {
    if (!needle) return departments
    return departments.filter((department) =>
      [
        department.name,
        department.code,
        department.short_name ?? '',
        facultyNames.get(department.faculty_id) ?? '',
      ]
        .join(' ')
        .toLocaleLowerCase('uk')
        .includes(needle),
    )
  }, [departments, needle, facultyNames])

  const openDelete = (department: DepartmentOption) => {
    const id = impactRequest.current + 1
    impactRequest.current = id
    setDeleting(department)
    setImpact(null)
    setImpactError(null)
    adminApi
      .departmentDeleteImpact(department.id)
      .then((result) => {
        if (impactRequest.current === id) setImpact(result)
      })
      .catch((cause: unknown) => {
        if (impactRequest.current === id)
          setImpactError(errorText(cause, 'Не вдалося перевірити, що буде видалено'))
      })
  }

  const closeDelete = () => {
    impactRequest.current += 1
    setDeleting(null)
  }

  const removeDepartment = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    setError(null)
    try {
      await adminApi.deleteDepartment(deleting.id)
      setDepartments((current) => current.filter((item) => item.id !== deleting.id))
      closeDelete()
      setNotice(`Кафедру ${deleting.name} видалено`)
    } catch (cause) {
      setError(errorText(cause, 'Не вдалося видалити кафедру'))
    } finally {
      setDeleteBusy(false)
    }
  }

  if (authLoading) {
    return (
      <Layout>
        <ManageNav />
        <div className="shell">
          <Skeletons />
        </div>
      </Layout>
    )
  }
  if (!user) return <Navigate to="/login" replace />

  return (
    <Layout>
      <ManageNav />
      <div className="shell page-head">
        <div>
          <p className="eyebrow">Керування</p>
          <h1 className="page-head__title">Факультети та кафедри</h1>
          <p className="page-head__lead">
            Довідники факультетів і кафедр для викладачів і груп. Додавайте, перейменовуйте
            або деактивуйте їх — зміни одразу зʼявляться у формах.
          </p>
        </div>
      </div>

      <div className="shell data">
        {notice ? <Notice message={notice} onClose={() => setNotice(null)} /> : null}
        {error ? <ErrorAlert message={error} onRetry={load} /> : null}

        {!canManage ? (
          canManageFaculties ? null : (
            <EmptyState
              title="Немає доступу до кафедр"
              description="Потрібне право department.manage."
              icon="lock"
            />
          )
        ) : (
          <section className="panel data__panel" aria-label="Кафедри">
            <div className="data__toolbar">
              <label className="input-wrap data__search" htmlFor="department-search">
                <Icon name="search" size={17} />
                <input
                  id="department-search"
                  className="input input--icon"
                  type="search"
                  value={query}
                  placeholder="Назва, код або факультет…"
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              <span className="data__count">
                Показано {visibleDepartments.length} із {departments.length}
              </span>
              {canCreate ? (
                <button
                  type="button"
                  className="btn btn--primary btn--sm"
                  onClick={() => setEditing('new')}
                >
                  <Icon name="plus" size={17} />
                  Додати кафедру
                </button>
              ) : null}
            </div>

            {loading ? (
              <Skeletons count={3} />
            ) : visibleDepartments.length === 0 ? (
              <EmptyState
                title={departments.length === 0 ? 'Кафедр ще немає' : 'Нічого не знайдено'}
                description={
                  departments.length === 0
                    ? 'Додайте першу кафедру — вона зʼявиться у формі викладача.'
                    : 'Спробуйте інший запит: назва, код або факультет.'
                }
                icon="grid"
              />
            ) : (
              <ul className="person-list">
                {visibleDepartments.map((department) => (
                  <li
                    key={department.id}
                    className={department.is_active ? 'person' : 'person person--inactive'}
                  >
                    <span className="person__avatar person__avatar--icon" aria-hidden="true">
                      <Icon name="grid" size={19} />
                    </span>
                    <div className="person__body">
                      <p className="person__name">{department.name}</p>
                      <p className="person__meta">
                        {department.code}
                        {department.short_name ? ` · ${department.short_name}` : ''}
                      </p>
                    </div>
                    <p className="person__dept">
                      {facultyNames.get(department.faculty_id) ?? 'Факультет не вказано'}
                    </p>
                    <div className="person__side">
                      {!department.is_active ? (
                        <span className="badge badge--muted">Неактивна</span>
                      ) : null}
                      {canManageDepartment(scope, department.id) ? (
                        <>
                          <button
                            type="button"
                            className="btn btn--ghost btn--sm"
                            aria-label={`Редагувати кафедру ${department.name}`}
                            onClick={() => setEditing(department)}
                          >
                            <Icon name="edit" size={16} />
                            <span className="btn__text">Редагувати</span>
                          </button>
                          <button
                            type="button"
                            className="btn btn--ghost btn--sm btn--danger-ghost"
                            aria-label={`Видалити кафедру ${department.name}`}
                            onClick={() => openDelete(department)}
                          >
                            <Icon name="trash" size={16} />
                          </button>
                        </>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {canManageFaculties ? (
          <FacultiesPanel
            faculties={faculties}
            loading={loading}
            scope={facultyScope}
            isGlobal={isGlobal('faculty.manage')}
            onChanged={(message) => {
              setNotice(message)
              load()
            }}
          />
        ) : null}
      </div>

      {editing !== null ? (
        <DepartmentDialog
          department={editing === 'new' ? null : editing}
          faculties={dialogFaculties(scope, faculties, departments, editing === 'new' ? null : editing)}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null)
            setNotice(message)
            load()
          }}
        />
      ) : null}

      {deleting ? (
        <DeleteImpactDialog
          title={`Видалити ${deleting.name}?`}
          description={`${deleting.code} · ${facultyNames.get(deleting.faculty_id) ?? 'Факультет не вказано'}. Видалення незворотне.`}
          impact={impact}
          loadError={impactError}
          busy={deleteBusy}
          onConfirm={removeDepartment}
          onClose={closeDelete}
        />
      ) : null}
    </Layout>
  )
}

/**
 * Факультети для форми кафедри: у межах області, плюс факультет самої кафедри,
 * якщо вона вже прив'язана до факультету поза областю (щоб не втратити значення).
 */
function dialogFaculties(
  scope: ScopeInfo,
  faculties: FacultyRecord[],
  departments: DepartmentOption[],
  current: DepartmentOption | null,
): FacultyRecord[] {
  const allowed = new Set(scopedFaculties(scope, faculties).map((faculty) => faculty.id))
  // Кафедри в області вказують на факультети, де можна створювати підрозділи.
  for (const department of scopedDepartments(scope, departments)) allowed.add(department.faculty_id)
  if (current) allowed.add(current.faculty_id)
  return faculties.filter((faculty) => allowed.has(faculty.id))
}

interface DepartmentDialogProps {
  department: DepartmentOption | null
  faculties: FacultyRecord[]
  onClose: () => void
  onSaved: (message: string) => void
}

function DepartmentDialog({ department, faculties, onClose, onSaved }: DepartmentDialogProps) {
  const [form, setForm] = useState({
    name: department?.name ?? '',
    code: department?.code ?? '',
    short_name: department?.short_name ?? '',
    faculty_id: department?.faculty_id ?? faculties[0]?.id ?? 0,
    is_active: department?.is_active ?? true,
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.name.trim() || !form.code.trim()) {
      setError('Заповніть назву та код кафедри')
      return
    }
    if (!form.faculty_id) {
      setError('Оберіть факультет')
      return
    }
    setBusy(true)
    setError(null)
    const payload: DepartmentPayload = {
      name: form.name.trim(),
      code: form.code.trim(),
      short_name: form.short_name.trim() || null,
      faculty_id: form.faculty_id,
      ...(department ? { is_active: form.is_active } : {}),
    }
    try {
      if (department) await adminApi.updateDepartment(department.id, payload)
      else await adminApi.createDepartment(payload)
      onSaved(department ? 'Кафедру оновлено' : 'Кафедру додано')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося зберегти кафедру')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={department ? 'Редагування кафедри' : 'Нова кафедра'}
      description="Кафедра використовується у формі викладача та груп."
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="department-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Зберігаємо…' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="department-form" className="form" onSubmit={submit}>
        <label className="field" htmlFor="department-name">
          <span className="field__label">Назва</span>
          <input
            id="department-name"
            className="input"
            value={form.name}
            required
            placeholder="Кафедра компʼютерних наук"
            onChange={(event) => patch({ name: event.target.value })}
          />
        </label>

        <div className="form__grid form__grid--two">
          <label className="field" htmlFor="department-code">
            <span className="field__label">Код</span>
            <input
              id="department-code"
              className="input"
              value={form.code}
              required
              placeholder="CS"
              onChange={(event) => patch({ code: event.target.value })}
            />
          </label>
          <label className="field" htmlFor="department-short">
            <span className="field__label">Скорочена назва</span>
            <input
              id="department-short"
              className="input"
              value={form.short_name}
              placeholder="Компʼютерних наук"
              onChange={(event) => patch({ short_name: event.target.value })}
            />
          </label>
        </div>

        <label className="field" htmlFor="department-faculty">
          <span className="field__label">Факультет</span>
          <select
            id="department-faculty"
            className="select"
            value={form.faculty_id || ''}
            required
            onChange={(event) => patch({ faculty_id: Number(event.target.value) })}
          >
            <option value="">Оберіть факультет</option>
            {faculties.map((faculty) => (
              <option key={faculty.id} value={faculty.id}>
                {faculty.name}
              </option>
            ))}
          </select>
        </label>

        {department ? (
          <label className="data__checkbox" htmlFor="department-active">
            <input
              id="department-active"
              type="checkbox"
              checked={form.is_active}
              onChange={(event) => patch({ is_active: event.target.checked })}
            />
            Кафедра активна
          </label>
        ) : null}

        {error ? (
          <div className="alert alert--danger" role="alert">
            <Icon name="alert" size={18} />
            <span className="alert__text">{error}</span>
          </div>
        ) : null}
      </form>
    </Dialog>
  )
}
