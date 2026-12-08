import { useDeferredValue, useEffect, useMemo, useState } from 'react'
import { Navigate } from 'react-router-dom'

import { adminApi } from '../api/endpoints'
import type {
  DepartmentOption,
  PairTimeOption,
  PairTimePayload,
  TeacherPayload,
  TeacherRecord,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Dialog } from '../components/Dialog'
import { EmptyState, ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { ManageNav } from '../components/ManageNav'
import { Segmented } from '../components/Segmented'
import { formatTime, minutesOfDay } from '../lib/dates'
import { errorText } from '../lib/errors'
import { canManageDepartments, computeScope, isGlobalFor, scopedDepartments } from '../lib/scope'

type Tab = 'teachers' | 'times'

function initials(teacher: TeacherRecord): string {
  const last = teacher.last_name.trim()[0] ?? ''
  const first = teacher.first_name.trim()[0] ?? ''
  return `${last}${first}`.toUpperCase()
}

/** «Прізвище І. Б.» — те саме, що генерує форма для нового викладача. */
function autoShortName(lastName: string, firstName: string, middleName: string): string {
  return [
    lastName.trim(),
    `${firstName.trim()[0] ?? ''}.`,
    middleName.trim() ? `${middleName.trim()[0]}.` : '',
  ]
    .filter(Boolean)
    .join(' ')
}

function durationOf(time: PairTimeOption): number {
  return minutesOfDay(time.ends_at) - minutesOfDay(time.starts_at)
}

function pairsWord(count: number): string {
  const last = count % 10
  const lastTwo = count % 100
  if (last === 1 && lastTwo !== 11) return `${count} пара`
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return `${count} пари`
  return `${count} пар`
}

/** «20:40» + 10 хв → «20:50»; для нової пари після останньої. */
function addMinutes(time: string, delta: number): string {
  const total = (minutesOfDay(time) + delta + 24 * 60) % (24 * 60)
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

export function DataPage() {
  const { user, loading: authLoading, can } = useAuth()
  const canTeachers = can('teacher.manage')
  // Дзвінки — розклад для всього університету, тож лише з глобальним призначенням.
  const canTimes = can('room.manage') && isGlobalFor(user, 'room.manage')

  const [tab, setTab] = useState<Tab>('teachers')
  const [teachers, setTeachers] = useState<TeacherRecord[]>([])
  const [departments, setDepartments] = useState<DepartmentOption[]>([])
  const [times, setTimes] = useState<PairTimeOption[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [teacherQuery, setTeacherQuery] = useState('')
  const [timeQuery, setTimeQuery] = useState('')
  const [editingTeacher, setEditingTeacher] = useState<TeacherRecord | 'new' | null>(null)
  const [editingTime, setEditingTime] = useState<PairTimeOption | 'new' | null>(null)
  const [deletingTeacher, setDeletingTeacher] = useState<TeacherRecord | null>(null)
  const [deleteTeacherBusy, setDeleteTeacherBusy] = useState(false)

  const reload = () => setReloadToken((value) => value + 1)

  const removeTeacher = async () => {
    if (!deletingTeacher) return
    setDeleteTeacherBusy(true)
    setError(null)
    try {
      await adminApi.deleteTeacher(deletingTeacher.id)
      setTeachers((current) => current.filter((teacher) => teacher.id !== deletingTeacher.id))
      setNotice(`Викладача ${deletingTeacher.full_name} видалено`)
      setDeletingTeacher(null)
    } catch (cause) {
      setError(
        errorText(cause, 'Не вдалося видалити викладача — можливо, він уже стоїть у заняттях'),
      )
    } finally {
      setDeleteTeacherBusy(false)
    }
  }

  useEffect(() => {
    if (!user) return
    let active = true
    setLoading(true)
    setError(null)
    Promise.all([
      canTeachers ? adminApi.teachers() : Promise.resolve<TeacherRecord[]>([]),
      canTimes ? adminApi.times() : Promise.resolve<PairTimeOption[]>([]),
      canTeachers || canTimes
        ? adminApi.departments()
        : Promise.resolve<DepartmentOption[]>([]),
    ])
      .then(([teacherList, timeList, departmentList]) => {
        if (!active) return
        setTeachers(teacherList)
        setTimes(timeList)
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
  }, [user, canTeachers, canTimes, reloadToken])

  const departmentNames = useMemo(
    () => new Map(departments.map((department) => [department.id, department.name])),
    [departments],
  )

  /** Викладачі — у межах кафедр, доступних користувачу. */
  const teacherScope = useMemo(
    () => computeScope(user, 'teacher.manage', [], departments),
    [user, departments],
  )
  const teacherDepartments = useMemo(
    () => scopedDepartments(teacherScope, departments),
    [teacherScope, departments],
  )

  const teacherNeedle = useDeferredValue(teacherQuery).trim().toLocaleLowerCase('uk')
  const visibleTeachers = useMemo(() => {
    if (!teacherNeedle) return teachers
    return teachers.filter((teacher) =>
      [
        teacher.full_name,
        teacher.short_name ?? '',
        teacher.degree ?? '',
        teacher.position ?? '',
        ...teacher.department_ids.map((id) => departmentNames.get(id) ?? ''),
      ]
        .join(' ')
        .toLocaleLowerCase('uk')
        .includes(teacherNeedle),
    )
  }, [teachers, teacherNeedle, departmentNames])

  const timeNeedle = useDeferredValue(timeQuery).trim().toLocaleLowerCase('uk')
  const sortedTimes = useMemo(
    () => [...times].sort((left, right) => left.number - right.number),
    [times],
  )
  const visibleTimes = useMemo(() => {
    if (!timeNeedle) return sortedTimes
    return sortedTimes.filter((time) =>
      [String(time.number), time.starts_at, time.ends_at, time.label ?? '']
        .join(' ')
        .toLocaleLowerCase('uk')
        .includes(timeNeedle),
    )
  }, [sortedTimes, timeNeedle])

  const breaks = useMemo(() => {
    const result = new Map<number, number | null>()
    sortedTimes.forEach((time, index) => {
      const next = sortedTimes[index + 1]
      result.set(time.id, next ? minutesOfDay(next.starts_at) - minutesOfDay(time.ends_at) : null)
    })
    return result
  }, [sortedTimes])

  const tabs = [
    ...(canTeachers ? [{ value: 'teachers' as Tab, label: 'Викладачі' }] : []),
    ...(canTimes ? [{ value: 'times' as Tab, label: 'Дзвінки' }] : []),
  ]
  const activeTab = tabs.some((item) => item.value === tab) ? tab : (tabs[0]?.value ?? 'teachers')

  if (authLoading) {
    return (
      <Layout>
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
          <h1 className="page-head__title">Дані</h1>
          <p className="page-head__lead">
            Викладачі, кафедри й розклад дзвінків. Пошук фільтрує вже завантажений список — жодних
            запитів на кожне натискання клавіші.
          </p>
        </div>
      </div>

      <div className="shell data">
        {notice ? <Notice message={notice} onClose={() => setNotice(null)} /> : null}
        {error ? (
          <ErrorAlert message={error} onRetry={() => setReloadToken((value) => value + 1)} />
        ) : null}

        {tabs.length === 0 ? (
          <EmptyState
            title="Немає доступу до довідників"
            description="Потрібне право teacher.manage або room.manage."
            icon="lock"
          />
        ) : (
          <>
            <div className="data__switch">
              <Segmented
                options={tabs}
                value={activeTab}
                ariaLabel="Розділ довідників"
                onChange={(next) => setTab(next)}
              />
              <span className="hint">
                {activeTab === 'teachers'
                  ? `Викладачів: ${teachers.length}`
                  : `Пар у дзвінках: ${times.length}`}
              </span>
            </div>

            {loading ? (
              <Skeletons count={3} />
            ) : activeTab === 'teachers' ? (
              <section className="panel data__panel" aria-label="Викладачі">
                <div className="data__toolbar">
                  <label className="input-wrap data__search" htmlFor="teacher-search">
                    <Icon name="search" size={17} />
                    <input
                      id="teacher-search"
                      className="input input--icon"
                      type="search"
                      value={teacherQuery}
                      placeholder="Імʼя, кафедра, посада…"
                      onChange={(event) => setTeacherQuery(event.target.value)}
                    />
                  </label>
                  <span className="data__count">
                    Показано {visibleTeachers.length} із {teachers.length}
                  </span>
                  {teacherDepartments.length > 0 ? (
                    <button
                      type="button"
                      className="btn btn--primary btn--sm"
                      onClick={() => setEditingTeacher('new')}
                    >
                      <Icon name="plus" size={17} />
                      Додати викладача
                    </button>
                  ) : null}
                </div>

                {visibleTeachers.length === 0 ? (
                  <EmptyState
                    title={teachers.length === 0 ? 'Викладачів ще немає' : 'Нічого не знайдено'}
                    description={
                      teachers.length === 0
                        ? 'Додайте першого викладача — він одразу зʼявиться у формі заняття.'
                        : 'Спробуйте інший запит: прізвище, кафедра або посада.'
                    }
                    icon="user"
                  />
                ) : (
                  <ul className="person-list">
                    {visibleTeachers.map((teacher) => (
                      <li
                        key={teacher.id}
                        className={teacher.is_active ? 'person' : 'person person--inactive'}
                      >
                        <span className="person__avatar" aria-hidden="true">
                          {initials(teacher)}
                        </span>
                        <div className="person__body">
                          <p className="person__name">{teacher.full_name}</p>
                          <p className="person__meta">
                            {[teacher.position, teacher.degree].filter(Boolean).join(' · ') ||
                              'Посада не вказана'}
                          </p>
                        </div>
                        <p className="person__dept">
                          {teacher.department_ids.length > 0
                            ? teacher.department_ids
                                .map((id) => departmentNames.get(id))
                                .filter(Boolean)
                                .join(', ')
                            : 'Без кафедри'}
                        </p>
                        <div className="person__side">
                          {!teacher.is_active ? (
                            <span className="badge badge--muted">Неактивний</span>
                          ) : null}
                          {canManageDepartments(teacherScope, teacher.department_ids) ? (
                            <>
                              <button
                                type="button"
                                className="btn btn--ghost btn--sm"
                                aria-label={`Редагувати ${teacher.full_name}`}
                                onClick={() => setEditingTeacher(teacher)}
                              >
                                <Icon name="edit" size={16} />
                                <span className="btn__text">Редагувати</span>
                              </button>
                              <button
                                type="button"
                                className="btn btn--ghost btn--sm btn--danger-ghost"
                                aria-label={`Видалити ${teacher.full_name}`}
                                onClick={() => setDeletingTeacher(teacher)}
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
            ) : (
              <section className="panel data__panel" aria-label="Розклад дзвінків">
                <div className="data__toolbar">
                  <label className="input-wrap data__search" htmlFor="time-search">
                    <Icon name="search" size={17} />
                    <input
                      id="time-search"
                      className="input input--icon"
                      type="search"
                      value={timeQuery}
                      placeholder="Номер, час або позначка…"
                      onChange={(event) => setTimeQuery(event.target.value)}
                    />
                  </label>
                  <span className="data__count">
                    Показано {visibleTimes.length} із {times.length}
                  </span>
                  <button
                    type="button"
                    className="btn btn--primary btn--sm"
                    onClick={() => setEditingTime('new')}
                    disabled={times.length >= 20}
                  >
                    <Icon name="plus" size={17} />
                    Додати пару
                  </button>
                </div>

                {visibleTimes.length === 0 ? (
                  <EmptyState
                    title={times.length === 0 ? 'Дзвінків ще немає' : 'Нічого не знайдено'}
                    description={
                      times.length === 0
                        ? 'Додайте час першої пари — він зʼявиться у формі заняття.'
                        : 'Спробуйте інший номер або час.'
                    }
                    icon="clock"
                  />
                ) : (
                  <ol className="bell-list">
                    {visibleTimes.map((time) => {
                      const gap = breaks.get(time.id) ?? null
                      return (
                        <li key={time.id} className="bell">
                          <span className="bell__num" aria-hidden="true">
                            {time.number}
                          </span>
                          <span className="bell__time">
                            {formatTime(time.starts_at)} – {formatTime(time.ends_at)}
                          </span>
                          <span className="bell__duration">{durationOf(time)} хв</span>
                          <span className="bell__break">
                            {gap === null
                              ? 'кінець дзвінків'
                              : gap > 0
                                ? `перерва ${gap} хв`
                                : 'без перерви'}
                          </span>
                          <button
                            type="button"
                            className="btn btn--ghost btn--sm bell__edit"
                            aria-label={`Редагувати пару №${time.number}`}
                            onClick={() => setEditingTime(time)}
                          >
                            <Icon name="edit" size={16} />
                            <span className="btn__text">Редагувати</span>
                          </button>
                        </li>
                      )
                    })}
                  </ol>
                )}

                <p className="data__note">
                  {pairsWord(times.length)} у розкладі дзвінків. Перерви рахуються з різниці між
                  кінцем пари та початком наступної.
                </p>
              </section>
            )}
          </>
        )}
      </div>

      {editingTeacher !== null ? (
        <TeacherDialog
          teacher={editingTeacher === 'new' ? null : editingTeacher}
          departments={departments.filter(
            (department) =>
              teacherScope.isGlobal ||
              teacherScope.departmentIds.has(department.id) ||
              (editingTeacher !== null &&
                editingTeacher !== 'new' &&
                editingTeacher.department_ids.includes(department.id)),
          )}
          onClose={() => setEditingTeacher(null)}
          onSaved={(message) => {
            setEditingTeacher(null)
            setNotice(message)
            reload()
          }}
        />
      ) : null}

      {deletingTeacher ? (
        <Dialog
          title={`Видалити ${deletingTeacher.full_name}?`}
          description="Якщо викладач уже стоїть у заняттях, сервер не дасть видалити запис — тоді зніміть позначку «Активний» у редагуванні."
          onClose={() => setDeletingTeacher(null)}
          size="sm"
          footer={
            <>
              <button type="button" className="btn" onClick={() => setDeletingTeacher(null)}>
                Скасувати
              </button>
              <button
                type="button"
                className="btn btn--danger"
                onClick={removeTeacher}
                disabled={deleteTeacherBusy}
              >
                <Icon name="trash" size={17} />
                {deleteTeacherBusy ? 'Видаляємо…' : 'Видалити'}
              </button>
            </>
          }
        >
          <p className="dialog__text">
            {[deletingTeacher.position, deletingTeacher.degree].filter(Boolean).join(' · ') ||
              'Посада не вказана'}
          </p>
        </Dialog>
      ) : null}

      {editingTime !== null ? (
        <TimeDialog
          time={editingTime === 'new' ? null : editingTime}
          nextNumber={
            times.length === 0 ? 1 : Math.max(...times.map((item) => item.number)) + 1
          }
          defaultStart={
            sortedTimes.length > 0
              ? addMinutes(formatTime(sortedTimes[sortedTimes.length - 1].ends_at), 10)
              : '08:20'
          }
          defaultEnd={
            sortedTimes.length > 0
              ? addMinutes(
                  addMinutes(formatTime(sortedTimes[sortedTimes.length - 1].ends_at), 10),
                  80,
                )
              : '09:40'
          }
          onClose={() => setEditingTime(null)}
          onSaved={(message) => {
            setEditingTime(null)
            setNotice(message)
            reload()
          }}
        />
      ) : null}
    </Layout>
  )
}

interface TeacherDialogProps {
  teacher: TeacherRecord | null
  departments: DepartmentOption[]
  onClose: () => void
  onSaved: (message: string) => void
}

function TeacherDialog({ teacher, departments, onClose, onSaved }: TeacherDialogProps) {
  const [form, setForm] = useState({
    last_name: teacher?.last_name ?? '',
    first_name: teacher?.first_name ?? '',
    middle_name: teacher?.middle_name ?? '',
    position: teacher?.position ?? '',
    department_id:
      teacher?.primary_department_id ?? teacher?.department_ids[0] ?? 0,
    is_active: teacher?.is_active ?? true,
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.last_name.trim() || !form.first_name.trim()) {
      setError('Заповніть прізвище та імʼя')
      return
    }
    if (!form.department_id) {
      setError('Оберіть кафедру')
      return
    }
    setBusy(true)
    setError(null)
    const first = form.first_name.trim()
    const middle = form.middle_name.trim()
    const generatedShortName = autoShortName(form.last_name, first, middle)
    const previousAutoName = teacher
      ? autoShortName(teacher.last_name, teacher.first_name, teacher.middle_name ?? '')
      : null
    const shortName =
      teacher?.short_name && teacher.short_name !== previousAutoName
        ? teacher.short_name
        : generatedShortName
    const departmentIds = teacher
      ? Array.from(new Set([form.department_id, ...teacher.department_ids]))
      : [form.department_id]
    const payload: TeacherPayload = {
      last_name: form.last_name.trim(),
      first_name: first,
      middle_name: middle || null,
      // Куроване скорочене імʼя (з титулом) не перетираємо; автозгенероване
      // оновлюємо разом із прізвищем/імʼям.
      short_name: shortName,
      // Ступінь більше не редагуємо у формі, але зберігаємо наявний.
      degree: teacher?.degree ?? null,
      position: form.position.trim() || null,
      department_ids: departmentIds,
      primary_department_id: form.department_id,
      ...(teacher ? { is_active: form.is_active } : {}),
    }
    try {
      if (teacher) await adminApi.updateTeacher(teacher.id, payload)
      else await adminApi.createTeacher(payload)
      onSaved(teacher ? 'Викладача оновлено' : 'Викладача додано')
    } catch (cause) {
      setError(errorText(cause, 'Не вдалося зберегти викладача'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={teacher ? 'Редагування викладача' : 'Новий викладач'}
      description={
        teacher
          ? 'Зміни одразу зʼявляться у формі заняття та публічному розкладі.'
          : 'Після створення викладача можна вибрати в будь-якому занятті.'
      }
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="teacher-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Зберігаємо…' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="teacher-form" className="form" onSubmit={submit}>
        <div className="form__grid form__grid--three">
          <label className="field" htmlFor="teacher-last">
            <span className="field__label">Прізвище</span>
            <input
              id="teacher-last"
              className="input"
              value={form.last_name}
              required
              onChange={(event) => patch({ last_name: event.target.value })}
            />
          </label>
          <label className="field" htmlFor="teacher-first">
            <span className="field__label">Імʼя</span>
            <input
              id="teacher-first"
              className="input"
              value={form.first_name}
              required
              onChange={(event) => patch({ first_name: event.target.value })}
            />
          </label>
          <label className="field" htmlFor="teacher-middle">
            <span className="field__label">По батькові</span>
            <input
              id="teacher-middle"
              className="input"
              value={form.middle_name}
              onChange={(event) => patch({ middle_name: event.target.value })}
            />
          </label>
        </div>

        <div className="form__grid form__grid--two">
          <label className="field" htmlFor="teacher-department">
            <span className="field__label">Кафедра</span>
            <select
              id="teacher-department"
              className="select"
              value={form.department_id || ''}
              required
              onChange={(event) => patch({ department_id: Number(event.target.value) })}
            >
              <option value="">Оберіть кафедру</option>
              {departments.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.name}
                </option>
              ))}
            </select>
            {departments.length === 0 ? (
              <span className="field__hint">
                Кафедр ще немає — додайте їх у розділі «Кафедри».
              </span>
            ) : null}
          </label>
          <label className="field" htmlFor="teacher-position">
            <span className="field__label">Посада</span>
            <input
              id="teacher-position"
              className="input"
              value={form.position}
              placeholder="доцент, професор…"
              onChange={(event) => patch({ position: event.target.value })}
            />
          </label>
        </div>

        {teacher ? (
          <label className="data__checkbox" htmlFor="teacher-active">
            <input
              id="teacher-active"
              type="checkbox"
              checked={form.is_active}
              onChange={(event) => patch({ is_active: event.target.checked })}
            />
            Викладач активний — показується в розкладі й у виборі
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

interface TimeDialogProps {
  time: PairTimeOption | null
  nextNumber: number
  defaultStart: string
  defaultEnd: string
  onClose: () => void
  onSaved: (message: string) => void
}

function TimeDialog({
  time,
  nextNumber,
  defaultStart,
  defaultEnd,
  onClose,
  onSaved,
}: TimeDialogProps) {
  const [form, setForm] = useState({
    number: time?.number ?? nextNumber,
    starts_at: time ? formatTime(time.starts_at) : defaultStart,
    ends_at: time ? formatTime(time.ends_at) : defaultEnd,
    label: time?.label ?? '',
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.starts_at || !form.ends_at) {
      setError('Вкажіть початок і кінець пари')
      return
    }
    if (minutesOfDay(form.ends_at) <= minutesOfDay(form.starts_at)) {
      setError('Кінець пари має бути пізніше за початок')
      return
    }
    setBusy(true)
    setError(null)
    const payload: PairTimePayload = {
      number: form.number,
      starts_at: form.starts_at,
      ends_at: form.ends_at,
      label: form.label.trim() || null,
    }
    try {
      if (time) {
        await adminApi.updateTime(time.id, {
          starts_at: payload.starts_at,
          ends_at: payload.ends_at,
          label: payload.label,
        })
      } else {
        await adminApi.createTime(payload)
      }
      onSaved(time ? 'Час пари оновлено' : 'Пару додано до дзвінків')
    } catch (cause) {
      setError(errorText(cause, 'Не вдалося зберегти час пари'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={time ? `Пара №${time.number}` : 'Нова пара в дзвінках'}
      description="Час діє для всього розкладу; заняття посилаються на номер пари."
      onClose={onClose}
      size="sm"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="time-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Зберігаємо…' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="time-form" className="form" onSubmit={submit}>
        <label className="field" htmlFor="time-number">
          <span className="field__label">Номер пари</span>
          <input
            id="time-number"
            className="input"
            type="number"
            min={1}
            max={20}
            value={form.number}
            disabled={time !== null}
            onChange={(event) => patch({ number: Number(event.target.value) })}
          />
          {time ? <span className="field__hint">Номер пари не змінюється.</span> : null}
        </label>

        <div className="form__grid form__grid--two">
          <label className="field" htmlFor="time-start">
            <span className="field__label">Початок</span>
            <input
              id="time-start"
              className="input"
              type="time"
              value={form.starts_at}
              onChange={(event) => patch({ starts_at: event.target.value })}
            />
          </label>
          <label className="field" htmlFor="time-end">
            <span className="field__label">Кінець</span>
            <input
              id="time-end"
              className="input"
              type="time"
              value={form.ends_at}
              onChange={(event) => patch({ ends_at: event.target.value })}
            />
          </label>
        </div>

        <label className="field" htmlFor="time-label">
          <span className="field__label">Позначка</span>
          <input
            id="time-label"
            className="input"
            value={form.label}
            placeholder="Напр. «ранкова пара»"
            onChange={(event) => patch({ label: event.target.value })}
          />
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
