import { useEffect, useMemo, useState } from 'react'
import { Navigate } from 'react-router-dom'

import { adminApi } from '../api/endpoints'
import type {
  AcademicYearRecord,
  SemesterCreatePayload,
  SemesterPayload,
  SemesterRecord,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { DateSelect } from '../components/DateSelect'
import { Dialog } from '../components/Dialog'
import { EmptyState, ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { ManageNav } from '../components/ManageNav'
import { formatLongDate, parseISODate, todayISO } from '../lib/dates'

const PARITY_LABEL: Record<string, string> = {
  ODD: 'I Непарний',
  EVEN: 'II Парний',
}

function plural(count: number, one: string, few: string, many: string): string {
  const last = count % 10
  const lastTwo = count % 100
  if (last === 1 && lastTwo !== 11) return one
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return few
  return many
}

/** Стандартні дати семестру для навчального року, що починається з startsOn. */
function standardSemesterDates(startsOn: string, ordinal: number) {
  const startYear = Number(startsOn.slice(0, 4))
  if (ordinal === 2) {
    return {
      start_date: `${startYear + 1}-02-01`,
      end_date: `${startYear + 1}-06-20`,
    }
  }
  return {
    start_date: `${startYear}-09-01`,
    end_date: `${startYear + 1}-01-10`,
  }
}

function durationInfo(start: string, end: string) {
  const days = Math.round((parseISODate(end).getTime() - parseISODate(start).getTime()) / 86400000) + 1
  if (!Number.isFinite(days) || days <= 0) {
    return { bad: true, warning: false, text: 'Дата завершення раніше за початок' }
  }
  const weeks = Math.ceil(days / 7)
  return {
    bad: false,
    warning: weeks < 10,
    text: `Тривалість: ${weeks} ${plural(weeks, 'тиждень', 'тижні', 'тижнів')} (${days} ${plural(days, 'день', 'дні', 'днів')})`,
  }
}

export function SemesterPage() {
  const { user, loading: authLoading, can, isGlobal } = useAuth()
  // Календар навчального року змінює весь університет — лише з глобальним призначенням.
  const canManage = can('calendar.manage') && isGlobal('calendar.manage')

  const [semesters, setSemesters] = useState<SemesterRecord[]>([])
  const [years, setYears] = useState<AcademicYearRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [editing, setEditing] = useState<SemesterRecord | null>(null)
  const [creating, setCreating] = useState(false)

  const load = () => {
    let active = true
    setLoading(true)
    setError(null)
    Promise.all([
      canManage ? adminApi.semesters() : Promise.resolve<SemesterRecord[]>([]),
      canManage ? adminApi.academicYears() : Promise.resolve<AcademicYearRecord[]>([]),
    ])
      .then(([semesterList, yearList]) => {
        if (!active) return
        setSemesters(semesterList)
        setYears(yearList)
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

  const yearNames = useMemo(
    () => new Map(years.map((year) => [year.id, year.name])),
    [years],
  )
  const sorted = useMemo(
    () => [...semesters].sort((left, right) => left.start_date.localeCompare(right.start_date)),
    [semesters],
  )
  const today = todayISO()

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
          <h1 className="page-head__title">Семестр</h1>
          <p className="page-head__lead">
            Дати семестру й парність першого тижня. Саме від дати початку залежить, який тиждень
            вважати непарним, а який — парним.
          </p>
        </div>
        {canManage ? (
          <div className="page-head__actions">
            <button
              type="button"
              className="btn btn--primary btn--sm"
              onClick={() => setCreating(true)}
              disabled={years.length === 0}
            >
              <Icon name="plus" size={16} />
              Додати семестр
            </button>
          </div>
        ) : null}
      </div>

      <div className="shell data">
        {notice ? <Notice message={notice} onClose={() => setNotice(null)} /> : null}
        {error ? <ErrorAlert message={error} onRetry={load} /> : null}

        {!canManage ? (
          <EmptyState
            title="Немає доступу до семестрів"
            description="Потрібне право calendar.manage."
            icon="lock"
          />
        ) : loading ? (
          <Skeletons count={2} />
        ) : (
          <>
            <div className="semester-grid">
              {sorted.map((semester) => {
                const isCurrent =
                  semester.start_date <= today && today <= semester.end_date
                return (
                  <article
                    key={semester.id}
                    className={isCurrent ? 'semester-card semester-card--current' : 'semester-card'}
                  >
                    <div className="semester-card__head">
                      <div>
                        <p className="semester-card__year">
                          {yearNames.get(semester.academic_year_id) ?? 'Навчальний рік'}
                        </p>
                        <h2 className="semester-card__name">{semester.name}</h2>
                      </div>
                      {isCurrent ? <span className="badge badge--accent">Поточний</span> : null}
                    </div>

                    <dl className="semester-card__facts">
                      <div>
                        <dt>Початок</dt>
                        <dd>{formatLongDate(semester.start_date)}</dd>
                      </div>
                      <div>
                        <dt>Кінець</dt>
                        <dd>{formatLongDate(semester.end_date)}</dd>
                      </div>
                      <div>
                        <dt>Перший тиждень</dt>
                        <dd>{PARITY_LABEL[semester.first_week_parity] ?? semester.first_week_parity}</dd>
                      </div>
                      <div>
                        <dt>Семестр</dt>
                        <dd>{semester.ordinal}-й</dd>
                      </div>
                    </dl>

                    <div className="semester-card__actions">
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        onClick={() => setEditing(semester)}
                      >
                        <Icon name="edit" size={16} />
                        Змінити дати
                      </button>
                    </div>
                  </article>
                )
              })}
            </div>

            <p className="semester-note">
              Після зміни дати початку <strong>тижні перегенеровуються автоматично</strong>:
              перший тиждень отримує обрану парність, далі вона чергується. Якщо змінити дату
              посеред семестру, номери тижнів і парність у розкладі перерахуються від нового
              старту.
            </p>
          </>
        )}
      </div>

      {editing ? (
        <SemesterDialog
          semester={editing}
          year={years.find((item) => item.id === editing.academic_year_id)}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null)
            setNotice(message)
            load()
          }}
        />
      ) : null}

      {creating ? (
        <CreateSemesterDialog
          years={years}
          semesters={semesters}
          onClose={() => setCreating(false)}
          onSaved={(message) => {
            setCreating(false)
            setNotice(message)
            load()
          }}
        />
      ) : null}
    </Layout>
  )
}

interface SemesterDialogProps {
  semester: SemesterRecord
  year?: AcademicYearRecord
  onClose: () => void
  onSaved: (message: string) => void
}

function SemesterDialog({ semester, year, onClose, onSaved }: SemesterDialogProps) {
  const [form, setForm] = useState({
    name: semester.name,
    start_date: semester.start_date,
    end_date: semester.end_date,
    first_week_parity: semester.first_week_parity,
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.name.trim()) {
      setError('Вкажіть назву семестру')
      return
    }
    if (!form.start_date || !form.end_date) {
      setError('Вкажіть дати початку й завершення')
      return
    }
    if (form.end_date <= form.start_date) {
      setError('Дата завершення має бути пізнішою за початок')
      return
    }
    setBusy(true)
    setError(null)
    const payload: SemesterPayload = {
      name: form.name.trim(),
      start_date: form.start_date,
      end_date: form.end_date,
      first_week_parity: form.first_week_parity === 'EVEN' ? 'EVEN' : 'ODD',
    }
    try {
      await adminApi.updateSemester(semester.id, payload)
      onSaved('Семестр оновлено, тижні перегенеровано')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося зберегти семестр')
    } finally {
      setBusy(false)
    }
  }

  const duration = durationInfo(form.start_date, form.end_date)

  return (
    <Dialog
      title={semester.name}
      description={year ? `Навчальний рік ${year.name}` : 'Налаштування семестру'}
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="semester-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Зберігаємо…' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="semester-form" className="form" onSubmit={submit}>
        <label className="field" htmlFor="semester-name">
          <span className="field__label">Назва</span>
          <input
            id="semester-name"
            className="input"
            value={form.name}
            required
            onChange={(event) => patch({ name: event.target.value })}
          />
        </label>

        <div className="date-fields">
          <div className="field">
            <span className="field__label">Дата початку</span>
            <DateSelect
              idPrefix="semester-start"
              value={form.start_date}
              onChange={(value) => patch({ start_date: value })}
            />
          </div>
          <div className="field">
            <span className="field__label">Дата завершення</span>
            <DateSelect
              idPrefix="semester-end"
              value={form.end_date}
              onChange={(value) => patch({ end_date: value })}
            />
          </div>
        </div>

        <div className="date-presets">
          <button
            type="button"
            className="btn btn--ghost btn--sm"
            onClick={() => {
              if (year) patch(standardSemesterDates(year.starts_on, semester.ordinal))
            }}
            disabled={!year}
          >
            <Icon name="calendar" size={16} />
            Стандартні дати
          </button>
          <span className="hint">I: 01.09–10.01 · II: 01.02–20.06</span>
        </div>
        <p className={duration.bad ? 'date-duration date-duration--bad' : 'date-duration'}>
          {duration.text}
          {duration.warning ? (
            <span className="date-duration__warning">
              {' '}
              · зазвичай семестр триває 16–20 тижнів
            </span>
          ) : null}
        </p>

        <label className="field" htmlFor="semester-parity">
          <span className="field__label">Парність першого тижня</span>
          <select
            id="semester-parity"
            className="select"
            value={form.first_week_parity}
            onChange={(event) =>
              patch({ first_week_parity: event.target.value as 'ODD' | 'EVEN' })
            }
          >
            <option value="ODD">I Непарний</option>
            <option value="EVEN">II Парний</option>
          </select>
          <span className="field__hint">
            Від цього залежить, які пари показуватимуться в непарні та парні тижні.
          </span>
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

interface CreateSemesterDialogProps {
  years: AcademicYearRecord[]
  semesters: SemesterRecord[]
  onClose: () => void
  onSaved: (message: string) => void
}

function CreateSemesterDialog({ years, semesters, onClose, onSaved }: CreateSemesterDialogProps) {
  const firstYear = years[0]
  const initialOrdinal: 1 | 2 = semesters.some(
    (semester) => semester.academic_year_id === firstYear?.id && semester.ordinal === 1,
  )
    ? 2
    : 1
  const initialDates = firstYear
    ? standardSemesterDates(firstYear.starts_on, initialOrdinal)
    : { start_date: todayISO(), end_date: todayISO() }
  const [form, setForm] = useState({
    academic_year_id: firstYear?.id ?? 0,
    ordinal: initialOrdinal,
    name: initialOrdinal === 1 ? 'I семестр' : 'II семестр',
    start_date: initialDates.start_date,
    end_date: initialDates.end_date,
    first_week_parity: 'ODD' as 'ODD' | 'EVEN',
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const selectedYear = years.find((item) => item.id === form.academic_year_id)
  const duration = durationInfo(form.start_date, form.end_date)

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const pickYear = (yearId: number) => {
    const year = years.find((item) => item.id === yearId)
    if (!year) {
      patch({ academic_year_id: yearId })
      return
    }
    const occupied = semesters.some(
      (semester) => semester.academic_year_id === yearId && semester.ordinal === 1,
    )
    const ordinal: 1 | 2 = occupied ? 2 : 1
    patch({
      academic_year_id: yearId,
      ordinal,
      name: ordinal === 1 ? 'I семестр' : 'II семестр',
      ...standardSemesterDates(year.starts_on, ordinal),
    })
  }

  const pickOrdinal = (ordinal: 1 | 2) => {
    const year = years.find((item) => item.id === form.academic_year_id)
    patch({
      ordinal,
      name: ordinal === 1 ? 'I семестр' : 'II семестр',
      ...(year ? standardSemesterDates(year.starts_on, ordinal) : {}),
    })
  }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.academic_year_id) {
      setError('Оберіть навчальний рік')
      return
    }
    if (!form.name.trim()) {
      setError('Вкажіть назву семестру')
      return
    }
    if (form.end_date <= form.start_date) {
      setError('Дата завершення має бути пізнішою за початок')
      return
    }
    setBusy(true)
    setError(null)
    const payload: SemesterCreatePayload = {
      academic_year_id: form.academic_year_id,
      ordinal: form.ordinal,
      name: form.name.trim(),
      start_date: form.start_date,
      end_date: form.end_date,
      first_week_parity: form.first_week_parity,
    }
    try {
      await adminApi.createSemester(payload)
      onSaved('Семестр створено, тижні згенеровано')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося створити семестр')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title="Новий семестр"
      description="Новий семестр з'явиться у виборі семестру в редакторі."
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="create-semester-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Створюємо…' : 'Створити'}
          </button>
        </>
      }
    >
      <form id="create-semester-form" className="form" onSubmit={submit}>
        <label className="field" htmlFor="new-semester-year">
          <span className="field__label">Навчальний рік</span>
          <select
            id="new-semester-year"
            className="select"
            value={form.academic_year_id}
            onChange={(event) => pickYear(Number(event.target.value))}
          >
            {years.map((year) => (
              <option key={year.id} value={year.id}>
                {year.name}
              </option>
            ))}
          </select>
        </label>

        <div className="form__grid form__grid--two">
          <label className="field" htmlFor="new-semester-ordinal">
            <span className="field__label">Семестр</span>
            <select
              id="new-semester-ordinal"
              className="select"
              value={form.ordinal}
              onChange={(event) => pickOrdinal(Number(event.target.value) as 1 | 2)}
            >
              <option value={1}>I семестр</option>
              <option value={2}>II семестр</option>
            </select>
          </label>
          <label className="field" htmlFor="new-semester-name">
            <span className="field__label">Назва</span>
            <input
              id="new-semester-name"
              className="input"
              value={form.name}
              required
              onChange={(event) => patch({ name: event.target.value })}
            />
          </label>
        </div>

        <div className="date-fields">
          <div className="field">
            <span className="field__label">Дата початку</span>
            <DateSelect
              idPrefix="new-semester-start"
              value={form.start_date}
              onChange={(value) => patch({ start_date: value })}
            />
          </div>
          <div className="field">
            <span className="field__label">Дата завершення</span>
            <DateSelect
              idPrefix="new-semester-end"
              value={form.end_date}
              onChange={(value) => patch({ end_date: value })}
            />
          </div>
        </div>

        <div className="date-presets">
          <button
            type="button"
            className="btn btn--ghost btn--sm"
            onClick={() => {
              if (selectedYear) {
                patch(standardSemesterDates(selectedYear.starts_on, form.ordinal))
              }
            }}
            disabled={!selectedYear}
          >
            <Icon name="calendar" size={16} />
            Стандартні дати
          </button>
          <span className="hint">I: 01.09–10.01 · II: 01.02–20.06</span>
        </div>
        <p className={duration.bad ? 'date-duration date-duration--bad' : 'date-duration'}>
          {duration.text}
          {duration.warning ? (
            <span className="date-duration__warning">
              {' '}
              · зазвичай семестр триває 16–20 тижнів
            </span>
          ) : null}
        </p>

        <label className="field" htmlFor="new-semester-parity">
          <span className="field__label">Парність першого тижня</span>
          <select
            id="new-semester-parity"
            className="select"
            value={form.first_week_parity}
            onChange={(event) =>
              patch({ first_week_parity: event.target.value as 'ODD' | 'EVEN' })
            }
          >
            <option value="ODD">I Непарний</option>
            <option value="EVEN">II Парний</option>
          </select>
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
