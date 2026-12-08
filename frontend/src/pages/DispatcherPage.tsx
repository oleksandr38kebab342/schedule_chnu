import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'

import { adminApi, publicApi } from '../api/endpoints'
import type {
  DayView,
  GroupOption,
  LessonTypeOption,
  LessonView,
  PairTimeOption,
  RoomOption,
  ScheduleEntry,
  SemesterOption,
  StreamOption,
  SubgroupOption,
  SubjectOption,
  TeacherOption,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { DayStrip } from '../components/DayStrip'
import { Dialog } from '../components/Dialog'
import { EmptyState, ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { ExceptionForm } from '../components/ExceptionForm'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { ManageNav } from '../components/ManageNav'
import { LessonCard } from '../components/LessonCard'
import { LessonForm } from '../components/LessonForm'
import { Menu } from '../components/Menu'
import { Picker } from '../components/Picker'
import { addDays, formatLongDate, isoWeekday, todayISO, weekDates } from '../lib/dates'
import { PARITY_LABEL, sortLessonTypes, typeToken } from '../lib/lessons'

interface Refs {
  subjects: SubjectOption[]
  lessonTypes: LessonTypeOption[]
  times: PairTimeOption[]
  teachers: TeacherOption[]
  rooms: RoomOption[]
  groups: GroupOption[]
  streams: StreamOption[]
}

const EMPTY_REFS: Refs = {
  subjects: [],
  lessonTypes: [],
  times: [],
  teachers: [],
  rooms: [],
  groups: [],
  streams: [],
}

interface PendingDelete {
  entryId: number
  subject: string
}

export function DispatcherPage() {
  const { user, loading: authLoading, can } = useAuth()

  const [refs, setRefs] = useState<Refs>(EMPTY_REFS)
  const [subgroups, setSubgroups] = useState<SubgroupOption[]>([])
  const [semesters, setSemesters] = useState<SemesterOption[]>([])
  const [semesterId, setSemesterId] = useState<number | null>(null)
  const [groupId, setGroupId] = useState<number | null>(null)
  const [date, setDate] = useState(todayISO())
  const [day, setDay] = useState<DayView | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [editing, setEditing] = useState<ScheduleEntry | null | 'new'>(null)
  const [changing, setChanging] = useState<LessonView | null>(null)
  const [pendingDelete, setPendingDelete] = useState<PendingDelete | null>(null)

  const reload = useCallback(() => setReloadToken((value) => value + 1), [])

  useEffect(() => {
    if (!user) return
    let active = true
    Promise.all([
      adminApi.subjects(),
      publicApi.lessonTypes(),
      publicApi.times(),
      publicApi.teachers(),
      publicApi.rooms(),
      publicApi.groups(),
      adminApi.streams(),
      adminApi.semesters(),
    ])
      .then(([subjects, lessonTypes, times, teachers, rooms, groups, streams, semesterList]) => {
        if (!active) return
        setRefs({
          subjects,
          lessonTypes: sortLessonTypes(lessonTypes),
          times,
          teachers,
          rooms,
          groups,
          streams,
        })
        setSemesters(semesterList)
        setGroupId((current) => current ?? groups[0]?.id ?? null)
        // Типово — семестр, що триває сьогодні; інакше останній створений.
        const today = todayISO()
        const running = semesterList.find(
          (semester) => semester.start_date <= today && today <= semester.end_date,
        )
        setSemesterId(
          (current) => current ?? running?.id ?? semesterList[semesterList.length - 1]?.id ?? null,
        )
      })
      .catch((cause: Error) => {
        if (active) setError(cause.message)
      })
    return () => {
      active = false
    }
  }, [user])

  useEffect(() => {
    if (groupId === null) {
      setSubgroups([])
      return
    }
    let active = true
    publicApi
      .subgroups(groupId)
      .then((loaded) => {
        if (active) setSubgroups(loaded)
      })
      .catch(() => {
        if (active) setSubgroups([])
      })
    return () => {
      active = false
    }
  }, [groupId])

  useEffect(() => {
    if (groupId === null) return
    let active = true
    setLoading(true)
    setError(null)
    publicApi
      .groupDay(groupId, date)
      .then((loaded) => {
        if (active) setDay(loaded)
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
  }, [groupId, date, reloadToken])

  const weekdays = useMemo(() => {
    // Пн–Сб завжди; якщо диспетчер дійшов стрілками до неділі — показуємо її.
    const base = weekDates(date, 6)
    return base.includes(date) ? base : [...base, date].sort()
  }, [date])
  const canEdit = can('schedule.edit')
  const canCreate = can('schedule.create')
  const canDelete = can('schedule.delete')
  const canChange = can('schedule.cancel') || can('schedule.move') || canEdit
  const canExport = can('schedule.export')

  /** Семестр і дата мають збігатися, інакше диспетчер редагує «не той» тиждень. */
  const pickSemester = (nextId: number) => {
    setSemesterId(nextId)
    const semester = semesters.find((item) => item.id === nextId)
    if (!semester) return
    if (date < semester.start_date || date > semester.end_date) {
      const today = todayISO()
      const inside = today >= semester.start_date && today <= semester.end_date
      setDate(inside ? today : semester.start_date)
    }
  }

  const removeEntry = async () => {
    if (!pendingDelete) return
    const { entryId } = pendingDelete
    setPendingDelete(null)
    try {
      await adminApi.deleteEntry(entryId)
      setNotice('Заняття видалено — дію записано в журнал аудиту')
      reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося видалити заняття')
    }
  }

  const openEditor = async (entryId: number) => {
    try {
      setEditing(await adminApi.entry(entryId))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося відкрити заняття')
    }
  }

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

  if (!can('schedule.edit') && !can('schedule.cancel') && !can('schedule.move')) {
    return (
      <Layout>
        <ManageNav />
        <div className="shell page-head">
          <div>
            <p className="eyebrow">Керування</p>
            <h1 className="page-head__title">Розклад</h1>
          </div>
        </div>
        <div className="shell">
          <EmptyState
            title="Немає доступу до редагування розкладу"
            description="Потрібне право schedule.edit, schedule.cancel або schedule.move. Переглянути розклад можна на публічній сторінці."
            icon="lock"
          />
        </div>
      </Layout>
    )
  }

  const groupOptions = refs.groups.map((group) => ({
    value: String(group.id),
    label: group.name,
    hint: [group.course ? `${group.course} курс` : null, group.department_name]
      .filter(Boolean)
      .join(' · '),
  }))

  const toolbar = (
    <div className="board board--admin">
      <ManageNav />
      <div className="shell board__context">
        <label className="field field--inline" htmlFor="semester">
          <span className="field__label">Семестр</span>
          <select
            id="semester"
            className="select"
            value={semesterId ?? ''}
            onChange={(event) => pickSemester(Number(event.target.value))}
          >
            {semesters.length === 0 ? <option value="">—</option> : null}
            {semesters.map((semester) => (
              <option key={semester.id} value={semester.id}>
                {semester.name} ({semester.start_date.slice(0, 4)})
              </option>
            ))}
          </select>
        </label>

        <Picker
          caption="Група"
          valueLabel={refs.groups.find((group) => group.id === groupId)?.name ?? '—'}
          icon="layers"
          options={groupOptions}
          value={groupId === null ? '' : String(groupId)}
          onChange={(next) => setGroupId(Number(next))}
          searchPlaceholder="Номер або назва групи…"
          ariaLabel="Обрати групу для редагування"
        />

        <div className="board__grow" />

        <div className="board__actions">
          {canExport ? (
            <Link className="btn btn--soft btn--sm btn--with-icon" to="/export">
              <Icon name="download" size={17} />
              <span className="btn__text">Excel</span>
            </Link>
          ) : null}
          {can('audit.view') ? (
            <Link className="btn btn--soft btn--sm btn--with-icon" to="/audit">
              <Icon name="shield" size={17} />
              <span className="btn__text">Журнал</span>
            </Link>
          ) : null}
          <button
            type="button"
            className="btn btn--primary btn--sm btn--with-icon"
            disabled={!canCreate || semesterId === null}
            onClick={() => setEditing('new')}
          >
            <Icon name="plus" size={17} />
            <span>Заняття</span>
          </button>
        </div>
      </div>

      <div className="shell board__days">
        <DayStrip dates={weekdays} value={date} onChange={setDate} />
      </div>
    </div>
  )

  return (
    <Layout toolbar={toolbar}>
      <div className="shell schedule">
        <div className="schedule__main">
          <div className="day-head">
            <div className="day-head__lead">
              <p className="eyebrow">Редактор розкладу</p>
              <h1 className="day-head__title">{formatLongDate(date)}</h1>
              <p className="day-head__meta">
                {day?.week_number ? (
                  <span className="meta-chip">{day.week_number}-й тиждень</span>
                ) : null}
                {day?.parity && day.parity !== 'BOTH' ? (
                  <span className="meta-chip meta-chip--muted">{PARITY_LABEL[day.parity]}</span>
                ) : null}
                {day?.semester_name ? (
                  <span className="meta-chip meta-chip--muted">{day.semester_name}</span>
                ) : null}
                <span className="badge badge--info">Режим редагування</span>
              </p>
            </div>

            <div className="day-head__tools">
              <div className="weeknav">
                <button
                  type="button"
                  className="iconbtn"
                  title="Попередній день"
                  aria-label="Попередній день"
                  onClick={() => setDate(addDays(date, -1))}
                >
                  <Icon name="chevron-left" size={18} />
                </button>
                <button
                  type="button"
                  className="iconbtn"
                  title="Наступний день"
                  aria-label="Наступний день"
                  onClick={() => setDate(addDays(date, 1))}
                >
                  <Icon name="chevron-right" size={18} />
                </button>
                <span className="weeknav__sep" aria-hidden="true" />
                <button type="button" className="btn btn--soft btn--sm" onClick={() => setDate(todayISO())}>
                  Сьогодні
                </button>
              </div>
            </div>
          </div>

          {notice ? <Notice message={notice} onClose={() => setNotice(null)} /> : null}
          {error ? (
            <ErrorAlert message={error} onRetry={() => setReloadToken((value) => value + 1)} />
          ) : null}
          {!canCreate && !canEdit ? (
            <div className="alert alert--warning" role="status">
              <Icon name="lock" size={18} />
              <span className="alert__text">
                У вашій ролі немає прав на зміну розкладу — доступний лише перегляд.
              </span>
            </div>
          ) : null}

          {loading ? (
            <Skeletons />
          ) : day && !day.is_working ? (
            <EmptyState title={day.closed_reason ?? 'Навчання немає'} icon="calendar" />
          ) : day && day.lessons.length > 0 ? (
            <div className="stack">
              {day.lessons.map((lesson) => (
                <LessonCard
                  key={`${lesson.entry_id}-${lesson.exception_id ?? 'base'}`}
                  lesson={lesson}
                  day={day.day}
                  actions={
                    <Menu
                      label="Дії"
                      ariaLabel={`Дії з парою «${lesson.subject_name}»`}
                      icon="more"
                      items={[
                        {
                          label: 'Редагувати заняття',
                          icon: 'edit',
                          disabled: !canEdit,
                          onSelect: () => openEditor(lesson.entry_id),
                        },
                        {
                          label: 'Заміна / перенесення',
                          icon: 'swap',
                          disabled: !canChange,
                          onSelect: () => setChanging(lesson),
                        },
                        {
                          label: 'Видалити',
                          icon: 'trash',
                          tone: 'danger',
                          disabled: !canDelete,
                          onSelect: () =>
                            setPendingDelete({
                              entryId: lesson.entry_id,
                              subject: lesson.subject_name,
                            }),
                        },
                      ]}
                    />
                  }
                />
              ))}
            </div>
          ) : (
            <EmptyState
              title="Цього дня пар немає"
              description="Додайте заняття кнопкою «Заняття» або оберіть інший день."
              icon="clock"
              action={
                <button
                  type="button"
                  className="btn btn--primary btn--sm"
                  disabled={!canCreate || semesterId === null}
                  onClick={() => setEditing('new')}
                >
                  <Icon name="plus" size={17} />
                  Додати заняття
                </button>
              }
            />
          )}
        </div>

        <aside className="schedule__aside" aria-label="Параметри редактора">
          <section className="panel panel--week">
            <p className="eyebrow">Навчальний тиждень</p>
            <div className="week-badge">
              <span className="week-badge__num">{day?.week_number ?? '—'}</span>
              <span className="week-badge__meta">
                <strong>{day?.parity ? PARITY_LABEL[day.parity] : 'Поза семестром'}</strong>
                <span>{day?.semester_name ?? 'Календар недоступний'}</span>
              </span>
            </div>
          </section>

          <section className="panel">
            <p className="eyebrow">Ваші права</p>
            <ul className="perm-list">
              {[
                { label: 'Створювати заняття', ok: canCreate },
                { label: 'Редагувати заняття', ok: canEdit },
                { label: 'Заміни й перенесення', ok: canChange },
                { label: 'Видаляти заняття', ok: canDelete },
                { label: 'Експорт у Excel', ok: canExport },
              ].map((item) => (
                <li key={item.label} className={item.ok ? 'perm-list__item' : 'perm-list__item perm-list__item--off'}>
                  <Icon name={item.ok ? 'check' : 'close'} size={16} />
                  {item.label}
                </li>
              ))}
            </ul>
            <p className="panel__hint">
              Кожен запит усе одно перевіряється на сервері — інтерфейс лише ховає зайві дії.
            </p>
          </section>

          {refs.lessonTypes.length > 0 ? (
            <section className="panel">
              <p className="eyebrow">Типи занять</p>
              <ul className="legend">
                {refs.lessonTypes.map((type) => (
                  <li key={type.id} className="legend__item">
                    <span
                      className="legend__dot"
                      style={{ background: `var(--type-${typeToken(type.code)})` }}
                    />
                    {type.name}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </aside>
      </div>

      {editing !== null && semesterId !== null ? (
        <LessonForm
          refs={{ ...refs, subgroups }}
          semesterId={semesterId}
          entry={editing === 'new' ? null : editing}
          defaults={{ dayOfWeek: isoWeekday(date), groupId }}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            setNotice('Зміни збережено')
            reload()
          }}
        />
      ) : null}

      {changing !== null ? (
        <ExceptionForm
          lesson={changing}
          date={date}
          teachers={refs.teachers}
          rooms={refs.rooms}
          times={refs.times}
          onClose={() => setChanging(null)}
          onSaved={() => {
            setChanging(null)
            setNotice('Зміну збережено')
            reload()
          }}
        />
      ) : null}

      {pendingDelete ? (
        <Dialog
          title="Видалити заняття?"
          description={`«${pendingDelete.subject}» зникне з базового розкладу на весь семестр.`}
          onClose={() => setPendingDelete(null)}
          size="sm"
          footer={
            <>
              <button type="button" className="btn" onClick={() => setPendingDelete(null)}>
                Скасувати
              </button>
              <button type="button" className="btn btn--danger" onClick={removeEntry}>
                <Icon name="trash" size={17} />
                Видалити
              </button>
            </>
          }
        >
          <p className="dialog__text">
            Точкові зміни на конкретні дати залишаться. Дію буде записано в журнал аудиту разом з
            вашим обліковим записом.
          </p>
        </Dialog>
      ) : null}
    </Layout>
  )
}
