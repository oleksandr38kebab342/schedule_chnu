import { useDeferredValue, useEffect, useMemo, useState } from 'react'
import { Navigate } from 'react-router-dom'

import { adminApi } from '../api/endpoints'
import type {
  AssignmentRead,
  DepartmentOption,
  FacultyRecord,
  RoleAssignment,
  RoleOption,
  UserPayload,
  UserRecord,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { AssignmentsEditor } from '../components/AssignmentsEditor'
import { Dialog } from '../components/Dialog'
import { EmptyState, ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { ManageNav } from '../components/ManageNav'
import {
  assignmentFromDraft,
  assignmentLabel,
  draftFromAssignment,
  firstScopeValue,
  newDraftKey,
  scopeGroupsFor,
  validateDrafts,
  type AssignmentDraft,
} from '../lib/assignments'
import { errorText } from '../lib/errors'
import { computeScope, type ScopeInfo } from '../lib/scope'

function initials(fullName: string): string {
  const parts = fullName.trim().split(/\s+/)
  if (parts.length === 0) return '—'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[1][0]}`.toUpperCase()
}

/** Студентські акаунти не керуються з адмінського розділу користувачів. */
const STUDENT_ROLE = 'student'

/** Від цього рівня можна призначати роль на весь університет (без факультету й кафедри). */
const GLOBAL_LEVEL = 80

/** Роль, яка пропонується першою в новому обліковому записі. */
const DEFAULT_ROLE = 'dispatcher'

function isStaffUser(user: UserRecord): boolean {
  return user.roles.some((role) => role !== STUDENT_ROLE)
}

/** Призначення персоналу (без студентських) — для чіпів у таблиці. */
function staffAssignments(user: UserRecord): AssignmentRead[] {
  return user.assignments.filter((assignment) => assignment.role !== STUDENT_ROLE)
}

function assignmentKey(assignment: AssignmentRead): string {
  return `${assignment.role}:${assignment.scope_type ?? 'global'}:${assignment.scope_id ?? ''}`
}

export function UsersPage() {
  const { user, loading: authLoading, can } = useAuth()
  const canManage = can('users.manage')

  const [users, setUsers] = useState<UserRecord[]>([])
  const [roles, setRoles] = useState<RoleOption[]>([])
  const [faculties, setFaculties] = useState<FacultyRecord[]>([])
  const [departments, setDepartments] = useState<DepartmentOption[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [editing, setEditing] = useState<UserRecord | 'new' | null>(null)
  const [deleting, setDeleting] = useState<UserRecord | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)

  const load = () => {
    let active = true
    setLoading(true)
    setError(null)
    Promise.all([
      canManage ? adminApi.users() : Promise.resolve<UserRecord[]>([]),
      canManage ? adminApi.roles() : Promise.resolve<RoleOption[]>([]),
      canManage ? adminApi.faculties() : Promise.resolve<FacultyRecord[]>([]),
      canManage ? adminApi.departments() : Promise.resolve<DepartmentOption[]>([]),
    ])
      .then(([userList, roleList, facultyList, departmentList]) => {
        if (!active) return
        setUsers(userList.filter(isStaffUser))
        setRoles(roleList.filter((role) => role.code !== STUDENT_ROLE))
        setFaculties(facultyList)
        setDepartments(departmentList)
      })
      .catch((cause: unknown) => {
        if (active) setError(errorText(cause, 'Не вдалося завантажити користувачів'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }

  useEffect(load, [canManage])

  /** Область, у межах якої поточний користувач може призначати ролі. */
  const actorScope = useMemo(
    () => computeScope(user, 'users.manage', faculties, departments),
    [user, faculties, departments],
  )

  const needle = useDeferredValue(query).trim().toLocaleLowerCase('uk')
  const visibleUsers = useMemo(() => {
    if (!needle) return users
    return users.filter((item) =>
      [item.full_name, item.email, ...staffAssignments(item).map(assignmentLabel)]
        .join(' ')
        .toLocaleLowerCase('uk')
        .includes(needle),
    )
  }, [users, needle])

  const removeUser = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    setError(null)
    try {
      await adminApi.deleteUser(deleting.id)
      setUsers((current) => current.filter((item) => item.id !== deleting.id))
      setDeleting(null)
      setNotice(`Користувача ${deleting.full_name} видалено`)
    } catch (cause) {
      setError(errorText(cause, 'Не вдалося видалити користувача'))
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
          <h1 className="page-head__title">Користувачі</h1>
          <p className="page-head__lead">
            Облікові записи адміністраторів, диспетчерів і викладачів. Студентські
            акаунти тут не показуються — цей розділ для керування персоналом. Ви бачите
            лише тих, ким можете керувати.
          </p>
        </div>
      </div>

      <div className="shell data">
        {notice ? <Notice message={notice} onClose={() => setNotice(null)} /> : null}
        {error ? <ErrorAlert message={error} onRetry={load} /> : null}

        {!canManage ? (
          <EmptyState
            title="Немає доступу до користувачів"
            description="Потрібне право users.manage."
            icon="lock"
          />
        ) : (
          <section className="panel data__panel" aria-label="Користувачі">
            <div className="data__toolbar">
              <label className="input-wrap data__search" htmlFor="user-search">
                <Icon name="search" size={17} />
                <input
                  id="user-search"
                  className="input input--icon"
                  type="search"
                  value={query}
                  placeholder="Імʼя, email або роль…"
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              <span className="data__count">
                Показано {visibleUsers.length} із {users.length}
              </span>
              <button
                type="button"
                className="btn btn--primary btn--sm"
                onClick={() => setEditing('new')}
              >
                <Icon name="plus" size={17} />
                Додати користувача
              </button>
            </div>

            {loading ? (
              <Skeletons count={3} />
            ) : visibleUsers.length === 0 ? (
              <EmptyState
                title={users.length === 0 ? 'Користувачів ще немає' : 'Нічого не знайдено'}
                description={
                  users.length === 0
                    ? 'Створіть перший обліковий запис адміністратора.'
                    : 'Спробуйте інший запит: імʼя, email або роль.'
                }
                icon="shield"
              />
            ) : (
              <ul className="person-list">
                {visibleUsers.map((item) => (
                  <li
                    key={item.id}
                    className={
                      item.is_active ? 'person person--user' : 'person person--user person--inactive'
                    }
                  >
                    <span className="person__avatar" aria-hidden="true">
                      {initials(item.full_name)}
                    </span>
                    <div className="person__body">
                      <p className="person__name">
                        {item.full_name}
                        {item.id === user.id ? <span className="badge">Це ви</span> : null}
                      </p>
                      <p className="person__meta">{item.email}</p>
                      <div className="person__roles">
                        {staffAssignments(item).map((assignment) => (
                          <span key={assignmentKey(assignment)} className="badge badge--role">
                            {assignmentLabel(assignment)}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div className="person__side">
                      {!item.is_active ? (
                        <span className="badge badge--muted">Неактивний</span>
                      ) : null}
                      {item.can_manage ? (
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          aria-label={`Редагувати ${item.full_name}`}
                          onClick={() => setEditing(item)}
                        >
                          <Icon name="edit" size={16} />
                          <span className="btn__text">Редагувати</span>
                        </button>
                      ) : null}
                      {item.can_manage && item.id !== user.id ? (
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm btn--danger-ghost"
                          aria-label={`Видалити ${item.full_name}`}
                          onClick={() => setDeleting(item)}
                        >
                          <Icon name="trash" size={16} />
                        </button>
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
        <UserDialog
          account={editing === 'new' ? null : editing}
          roles={roles}
          faculties={faculties}
          departments={departments}
          actorScope={actorScope}
          actorLevel={user.level}
          currentUserId={user.id}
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
          title={`Видалити ${deleting.full_name}?`}
          description="Обліковий запис зникне. Якщо людина ще працює, краще зняти позначку «Активний» — тоді вхід буде заблоковано, а історія змін залишиться."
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
                onClick={removeUser}
                disabled={deleteBusy}
              >
                <Icon name="trash" size={17} />
                {deleteBusy ? 'Видаляємо…' : 'Видалити'}
              </button>
            </>
          }
        >
          <p className="dialog__text">{deleting.email}</p>
        </Dialog>
      ) : null}
    </Layout>
  )
}

interface UserDialogProps {
  account: UserRecord | null
  roles: RoleOption[]
  faculties: FacultyRecord[]
  departments: DepartmentOption[]
  actorScope: ScopeInfo
  actorLevel: number
  currentUserId: number
  onClose: () => void
  onSaved: (message: string) => void
}

function UserDialog({
  account,
  roles,
  faculties,
  departments,
  actorScope,
  actorLevel,
  currentUserId,
  onClose,
  onSaved,
}: UserDialogProps) {
  // Варіанти для форми: те, що дозволяє сервер для поточного користувача, плюс
  // вже наявні призначення облікового запису, щоб їх було видно й не втратити.
  const accountAssignments = account?.assignments.filter((a) => a.role !== STUDENT_ROLE) ?? []
  const usedRoles = new Set(accountAssignments.map((a) => a.role))
  const usedFaculties = new Set(
    accountAssignments.filter((a) => a.scope_type === 'faculty').map((a) => a.scope_id),
  )
  const usedDepartments = new Set(
    accountAssignments.filter((a) => a.scope_type === 'department').map((a) => a.scope_id),
  )
  const hasGlobalUsed = accountAssignments.some((a) => a.scope_type === null)

  const roleChoices = roles.filter((role) => role.grantable || usedRoles.has(role.code))
  const facultyChoices = faculties.filter(
    (faculty) =>
      actorScope.isGlobal || actorScope.facultyIds.has(faculty.id) || usedFaculties.has(faculty.id),
  )
  const departmentChoices = departments.filter(
    (department) =>
      actorScope.isGlobal ||
      actorScope.departmentIds.has(department.id) ||
      usedDepartments.has(department.id),
  )
  const allowGlobal = actorLevel >= GLOBAL_LEVEL || hasGlobalUsed
  const roleName = (code: string) => roles.find((role) => role.code === code)?.name ?? code

  const [form, setForm] = useState(() => ({
    full_name: account?.full_name ?? '',
    email: account?.email ?? '',
    password: '',
    is_active: account?.is_active ?? true,
  }))
  const [rows, setRows] = useState<AssignmentDraft[]>(() => {
    if (account) return accountAssignments.map((a) => draftFromAssignment(a))
    const role = roleChoices.find((item) => item.code === DEFAULT_ROLE) ?? roleChoices[0]
    const groups = scopeGroupsFor(role, {
      allowGlobal,
      faculties: facultyChoices,
      departments: departmentChoices,
      allFaculties: faculties,
    })
    return [{ key: newDraftKey(), role: role?.code ?? '', scope: firstScopeValue(groups) }]
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const isSelf = account?.id === currentUserId

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.full_name.trim()) {
      setError('Вкажіть імʼя')
      return
    }
    if (!account && !form.email.trim()) {
      setError('Вкажіть email')
      return
    }
    if (!account && form.password.length < 8) {
      setError('Пароль має містити щонайменше 8 символів')
      return
    }
    if (account && form.password && form.password.length < 8) {
      setError('Новий пароль має містити щонайменше 8 символів')
      return
    }
    const assignmentError = validateDrafts(rows, roleName)
    if (assignmentError) {
      setError(assignmentError)
      return
    }
    const assignments = rows
      .map(assignmentFromDraft)
      .filter((item): item is RoleAssignment => item !== null)

    setBusy(true)
    setError(null)
    const payload: UserPayload = {
      full_name: form.full_name.trim(),
      is_active: form.is_active,
      assignments,
      ...(!account ? { email: form.email.trim(), password: form.password } : {}),
      ...(account && form.password ? { password: form.password } : {}),
    }
    try {
      if (account) await adminApi.updateUser(account.id, payload)
      else await adminApi.createUser(payload)
      onSaved(account ? 'Користувача оновлено' : 'Користувача створено')
    } catch (cause) {
      setError(errorText(cause, 'Не вдалося зберегти користувача'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={account ? 'Редагування користувача' : 'Новий користувач'}
      description={
        account
          ? 'Змініть призначення ролей або скиньте пароль. Email змінити не можна.'
          : 'Пароль має містити щонайменше 8 символів.'
      }
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="user-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Зберігаємо…' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="user-form" className="form" onSubmit={submit}>
        <div className="form__grid form__grid--two">
          <label className="field" htmlFor="user-name">
            <span className="field__label">Імʼя та прізвище</span>
            <input
              id="user-name"
              className="input"
              value={form.full_name}
              required
              onChange={(event) => patch({ full_name: event.target.value })}
            />
          </label>
          <label className="field" htmlFor="user-email">
            <span className="field__label">Email</span>
            <input
              id="user-email"
              className="input"
              type="email"
              value={form.email}
              placeholder="name@chnu.edu.ua"
              disabled={account !== null}
              required={account === null}
              onChange={(event) => patch({ email: event.target.value })}
            />
          </label>
        </div>

        <label className="field" htmlFor="user-password">
          <span className="field__label">
            {account ? 'Новий пароль (необовʼязково)' : 'Пароль'}
          </span>
          <input
            id="user-password"
            className="input"
            type="password"
            value={form.password}
            autoComplete="new-password"
            placeholder={account ? 'Залиште порожнім, щоб не змінювати' : 'Мінімум 8 символів'}
            onChange={(event) => patch({ password: event.target.value })}
          />
        </label>

        <fieldset className="role-fieldset">
          <legend className="field__label">Ролі та області дії</legend>
          <AssignmentsEditor
            drafts={rows}
            roles={roleChoices}
            faculties={facultyChoices}
            departments={departmentChoices}
            allFaculties={faculties}
            allowGlobal={allowGlobal}
            onChange={setRows}
            idPrefix="user"
          />
          <p className="field__hint">
            Без області роль діє на весь університет. Факультет або кафедра обмежують
            доступ до цього підрозділу.
          </p>
          {isSelf ? (
            <p className="field__hint">
              Це ваш обліковий запис: зняти із себе роль суперадміністратора не вийде.
            </p>
          ) : null}
        </fieldset>

        <label className="data__checkbox" htmlFor="user-active">
          <input
            id="user-active"
            type="checkbox"
            checked={form.is_active}
            disabled={isSelf}
            onChange={(event) => patch({ is_active: event.target.checked })}
          />
          Користувач активний — може входити в систему
        </label>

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
