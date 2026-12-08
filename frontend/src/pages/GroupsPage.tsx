import { useDeferredValue, useEffect, useMemo, useState } from 'react'
import { Navigate } from 'react-router-dom'

import { adminApi } from '../api/endpoints'
import type { DepartmentOption, GroupPayload, GroupRecord } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Dialog } from '../components/Dialog'
import { EmptyState, ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { ManageNav } from '../components/ManageNav'
import { errorText } from '../lib/errors'
import { courseFromGroupName } from '../lib/groups'
import { canManageDepartment, computeScope, scopedDepartments } from '../lib/scope'

export function GroupsPage() {
  const { user, loading: authLoading, can } = useAuth()
  const canManage = can('group.manage')

  const [groups, setGroups] = useState<GroupRecord[]>([])
  const [departments, setDepartments] = useState<DepartmentOption[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [editing, setEditing] = useState<GroupRecord | 'new' | null>(null)
  const [deleting, setDeleting] = useState<GroupRecord | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)

  const load = () => {
    let active = true
    setLoading(true)
    setError(null)
    Promise.all([
      canManage ? adminApi.groups() : Promise.resolve<GroupRecord[]>([]),
      adminApi.departments(),
    ])
      .then(([groupList, departmentList]) => {
        if (!active) return
        setGroups(groupList)
        setDepartments(departmentList)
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

  useEffect(load, [canManage])

  const departmentNames = useMemo(
    () => new Map(departments.map((department) => [department.id, department.name])),
    [departments],
  )

  /** Групи можна створювати й змінювати лише в межах кафедр, доступних користувачу. */
  const scope = useMemo(
    () => computeScope(user, 'group.manage', [], departments),
    [user, departments],
  )
  const creatableDepartments = useMemo(() => scopedDepartments(scope, departments), [scope, departments])

  const needle = useDeferredValue(query).trim().toLocaleLowerCase('uk')
  const visibleGroups = useMemo(() => {
    const sorted = [...groups].sort(
      (left, right) =>
        (left.course ?? 99) - (right.course ?? 99) || left.name.localeCompare(right.name, 'uk'),
    )
    if (!needle) return sorted
    return sorted.filter((group) =>
      [group.name, String(group.course ?? ''), departmentNames.get(group.department_id) ?? '']
        .join(' ')
        .toLocaleLowerCase('uk')
        .includes(needle),
    )
  }, [groups, needle, departmentNames])

  const removeGroup = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    setError(null)
    try {
      await adminApi.deleteGroup(deleting.id)
      setGroups((current) => current.filter((group) => group.id !== deleting.id))
      setDeleting(null)
      setNotice(`Групу ${deleting.name} видалено`)
    } catch (cause) {
      setError(errorText(cause, 'Не вдалося видалити групу'))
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
          <h1 className="page-head__title">Групи</h1>
          <p className="page-head__lead">
            Навчальні групи, їхній курс і кількість студентів. Група одразу зʼявляється у формі
            заняття та в публічному розкладі.
          </p>
        </div>
      </div>

      <div className="shell data">
        {notice ? <Notice message={notice} onClose={() => setNotice(null)} /> : null}
        {error ? <ErrorAlert message={error} onRetry={load} /> : null}

        {!canManage ? (
          <EmptyState
            title="Немає доступу до груп"
            description="Потрібне право group.manage."
            icon="lock"
          />
        ) : (
          <section className="panel data__panel" aria-label="Групи">
            <div className="data__toolbar">
              <label className="input-wrap data__search" htmlFor="group-search">
                <Icon name="search" size={17} />
                <input
                  id="group-search"
                  className="input input--icon"
                  type="search"
                  value={query}
                  placeholder="Назва групи, курс або кафедра…"
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              <span className="data__count">
                Показано {visibleGroups.length} із {groups.length}
              </span>
              {creatableDepartments.length > 0 ? (
                <button
                  type="button"
                  className="btn btn--primary btn--sm"
                  onClick={() => setEditing('new')}
                >
                  <Icon name="plus" size={17} />
                  Додати групу
                </button>
              ) : null}
            </div>

            {loading ? (
              <Skeletons count={3} />
            ) : visibleGroups.length === 0 ? (
              <EmptyState
                title={groups.length === 0 ? 'Груп ще немає' : 'Нічого не знайдено'}
                description={
                  groups.length === 0
                    ? 'Додайте першу групу — вона зʼявиться у виборі групи.'
                    : 'Спробуйте інший запит: номер, курс або кафедра.'
                }
                icon="layers"
              />
            ) : (
              <ul className="person-list">
                {visibleGroups.map((group) => (
                  <li key={group.id} className={group.is_active ? 'person' : 'person person--inactive'}>
                    <span className="person__avatar person__avatar--icon" aria-hidden="true">
                      <Icon name="layers" size={19} />
                    </span>
                    <div className="person__body">
                      <p className="person__name">{group.name}</p>
                      <p className="person__meta">
                        {[
                          group.course ? `${group.course} курс` : null,
                          group.students_count !== null
                            ? `${group.students_count} студентів`
                            : null,
                        ]
                          .filter(Boolean)
                          .join(' · ') || 'Курс і кількість не вказані'}
                      </p>
                    </div>
                    <p className="person__dept">
                      {departmentNames.get(group.department_id) ?? `Кафедра #${group.department_id}`}
                    </p>
                    <div className="person__side">
                      {!group.is_active ? (
                        <span className="badge badge--muted">Неактивна</span>
                      ) : null}
                      {canManageDepartment(scope, group.department_id) ? (
                        <>
                          <button
                            type="button"
                            className="btn btn--ghost btn--sm"
                            aria-label={`Редагувати групу ${group.name}`}
                            onClick={() => setEditing(group)}
                          >
                            <Icon name="edit" size={16} />
                            <span className="btn__text">Редагувати</span>
                          </button>
                          <button
                            type="button"
                            className="btn btn--ghost btn--sm btn--danger-ghost"
                            aria-label={`Видалити групу ${group.name}`}
                            onClick={() => setDeleting(group)}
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
      </div>

      {editing !== null ? (
        <GroupDialog
          group={editing === 'new' ? null : editing}
          departments={departments.filter(
            (department) =>
              scope.isGlobal ||
              scope.departmentIds.has(department.id) ||
              department.id === (editing === 'new' ? null : editing.department_id),
          )}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null)
            setNotice(message)
            load()
          }}
        />
      ) : null}

      {deleting ? (
        <Dialog
          title={`Видалити ${deleting.name}?`}
          description="Група зникне з вибору та публічного розкладу. Якщо в неї вже є заняття, сервер не дасть видалити — тоді деактивуйте її."
          onClose={() => setDeleting(null)}
          size="sm"
          footer={
            <>
              <button type="button" className="btn" onClick={() => setDeleting(null)}>
                Скасувати
              </button>
              <button
                type="button"
                className="btn btn--danger"
                onClick={removeGroup}
                disabled={deleteBusy}
              >
                <Icon name="trash" size={17} />
                {deleteBusy ? 'Видаляємо…' : 'Видалити'}
              </button>
            </>
          }
        >
          <p className="dialog__text">
            {deleting.course ? `${deleting.course} курс · ` : ''}
            {departmentNames.get(deleting.department_id) ?? `Кафедра #${deleting.department_id}`}
          </p>
        </Dialog>
      ) : null}
    </Layout>
  )
}

interface GroupDialogProps {
  group: GroupRecord | null
  departments: DepartmentOption[]
  onClose: () => void
  onSaved: (message: string) => void
}

function GroupDialog({ group, departments, onClose, onSaved }: GroupDialogProps) {
  const [form, setForm] = useState({
    name: group?.name ?? '',
    department_id: group?.department_id ?? departments[0]?.id ?? 0,
    students_count: group?.students_count ?? 0,
    is_active: group?.is_active ?? true,
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.name.trim()) {
      setError('Вкажіть назву групи')
      return
    }
    if (!form.department_id) {
      setError('Оберіть кафедру')
      return
    }
    setBusy(true)
    setError(null)
    const payload: GroupPayload = {
      name: form.name.trim(),
      department_id: form.department_id,
      course: courseFromGroupName(form.name.trim()),
      students_count: form.students_count || null,
      ...(group ? { is_active: form.is_active } : {}),
    }
    try {
      if (group) await adminApi.updateGroup(group.id, payload)
      else await adminApi.createGroup(payload)
      onSaved(group ? 'Групу оновлено' : 'Групу додано')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося зберегти групу')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={group ? 'Редагування групи' : 'Нова група'}
      description="Після збереження група стане доступною в редакторі розкладу."
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="group-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Зберігаємо…' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="group-form" className="form" onSubmit={submit}>
        <label className="field" htmlFor="group-name">
          <span className="field__label">Назва</span>
          <input
            id="group-name"
            className="input"
            value={form.name}
            placeholder="124"
            required
            onChange={(event) => patch({ name: event.target.value })}
          />
          <span className="field__hint">
            Курс визначається автоматично за першою цифрою: 124 → 1 курс, 224 → 2 курс.
          </span>
        </label>

        <label className="field" htmlFor="group-department">
          <span className="field__label">Кафедра</span>
          <select
            id="group-department"
            className="select"
            value={form.department_id}
            onChange={(event) => patch({ department_id: Number(event.target.value) })}
          >
            <option value="">Оберіть кафедру</option>
            {departments.map((department) => (
              <option key={department.id} value={department.id}>
                {department.name}
              </option>
            ))}
          </select>
        </label>

        <label className="field" htmlFor="group-students">
          <span className="field__label">Студентів</span>
          <input
            id="group-students"
            className="input"
            type="number"
            min={0}
            value={form.students_count}
            onChange={(event) => patch({ students_count: Number(event.target.value) })}
          />
        </label>

        {group ? (
          <label className="data__checkbox" htmlFor="group-active">
            <input
              id="group-active"
              type="checkbox"
              checked={form.is_active}
              onChange={(event) => patch({ is_active: event.target.checked })}
            />
            Група активна — показується в розкладі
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
