import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { publicApi } from '../api/endpoints'
import type {
  CalendarInfo,
  GroupOption,
  LessonTypeOption,
  Parity,
  RoomOption,
  SubgroupOption,
  TeacherOption,
  WeekView,
} from '../api/types'
import { DayStrip } from '../components/DayStrip'
import { EmptyState, ErrorAlert, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { LessonCard } from '../components/LessonCard'
import { Picker } from '../components/Picker'
import type { PickerOption } from '../components/Picker'
import { Segmented } from '../components/Segmented'
import { WeekGrid } from '../components/WeekGrid'
import {
  addDays,
  formatDayMonth,
  formatLongDate,
  isoWeekday,
  mondayOf,
  todayISO,
  weekDates,
} from '../lib/dates'
import { PARITY_LABEL, sortLessonTypes, subgroupShort, typeToken } from '../lib/lessons'
import type { IconName } from '../components/Icon'

type TargetKind = 'group' | 'teacher' | 'room'
type Scope = 'day' | 'week'

interface TargetOption {
  id: number
  label: string
  hint?: string
}

const KIND_TABS = [
  { value: 'group', label: 'Група' },
  { value: 'teacher', label: 'Викладач' },
  { value: 'room', label: 'Аудиторія' },
]

const KIND_ICON: Record<TargetKind, IconName> = {
  group: 'layers',
  teacher: 'user',
  room: 'pin',
}

const SCOPE_OPTIONS = [
  { value: 'day' as const, label: 'День', title: 'Розклад на день' },
  { value: 'week' as const, label: 'Тиждень', title: 'Розклад на весь тиждень' },
]

const PARITY_OPTIONS = [
  { value: 'ODD' as const, label: 'I Непарний' },
  { value: 'EVEN' as const, label: 'II Парний' },
]

const STORAGE_KEY = 'rozklad.lastTarget'

function readStoredTarget(): { kind: TargetKind; id: number } | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as { kind?: string; id?: number }
    if (!parsed.id || !parsed.kind) return null
    if (parsed.kind !== 'group' && parsed.kind !== 'teacher' && parsed.kind !== 'room') return null
    return { kind: parsed.kind, id: parsed.id }
  } catch {
    return null
  }
}

function storeTarget(kind: TargetKind, id: number): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ kind, id }))
  } catch {
    /* сховище може бути недоступним — тоді просто не запам'ятовуємо */
  }
}

function courseLabel(course: number | null): string | null {
  return course ? `${course} курс` : null
}

export function SchedulePage() {
  const [params, setParams] = useSearchParams()

  const stored = useMemo(() => readStoredTarget(), [])
  const kind = (params.get('kind') as TargetKind | null) ?? stored?.kind ?? 'group'
  const targetId = Number(params.get('id') ?? 0) || null
  const date = params.get('date') ?? todayISO()
  const scope: Scope = params.get('scope') === 'week' ? 'week' : 'day'
  const subgroupId = Number(params.get('subgroup') ?? 0) || null

  const [options, setOptions] = useState<TargetOption[]>([])
  const [optionsLoading, setOptionsLoading] = useState(true)
  const [optionsError, setOptionsError] = useState<string | null>(null)
  const [subgroups, setSubgroups] = useState<SubgroupOption[]>([])
  const [lessonTypes, setLessonTypes] = useState<LessonTypeOption[]>([])
  const [calendar, setCalendar] = useState<CalendarInfo | null>(null)
  const [week, setWeek] = useState<WeekView | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const updateParams = useCallback(
    (patch: Record<string, string | null>) => {
      const next = new URLSearchParams(params)
      for (const [key, value] of Object.entries(patch)) {
        if (value === null) next.delete(key)
        else next.set(key, value)
      }
      setParams(next, { replace: true })
    },
    [params, setParams],
  )

  // Довідник для вибору залежно від того, чий розклад дивляться.
  useEffect(() => {
    let active = true
    setOptionsError(null)
    setOptionsLoading(true)
    setOptions([])

    const load = async (): Promise<TargetOption[]> => {
      if (kind === 'teacher') {
        const teachers: TeacherOption[] = await publicApi.teachers()
        return teachers.map((teacher) => ({
          id: teacher.id,
          label: teacher.short_name,
          hint: teacher.department_names[0],
        }))
      }
      if (kind === 'room') {
        const rooms: RoomOption[] = await publicApi.rooms()
        return rooms.map((room) => ({
          id: room.id,
          label: room.number,
          hint: room.building_name,
        }))
      }
      const groups: GroupOption[] = await publicApi.groups()
      return groups.map((group) => ({
        id: group.id,
        label: group.name,
        hint: [group.faculty_short_name ?? group.faculty_name, courseLabel(group.course)]
          .filter(Boolean)
          .join(' · '),
      }))
    }

    load()
      .then((loaded) => {
        if (active) setOptions(loaded)
      })
      .catch((cause: Error) => {
        if (active) setOptionsError(cause.message)
      })
      .finally(() => {
        if (active) setOptionsLoading(false)
      })

    return () => {
      active = false
    }
  }, [kind])

  // Якщо в адресі немає (або є неіснуючий) обʼєкт — беремо запамʼятований або перший.
  useEffect(() => {
    if (options.length === 0) return
    if (options.some((option) => option.id === targetId)) return
    const preferred = stored?.kind === kind ? stored.id : null
    const next = options.find((option) => option.id === preferred)?.id ?? options[0].id
    updateParams({ id: String(next) })
  }, [options, targetId, kind, stored, updateParams])

  useEffect(() => {
    publicApi
      .lessonTypes()
      .then((types) => setLessonTypes(sortLessonTypes(types)))
      .catch(() => setLessonTypes([]))
  }, [])

  useEffect(() => {
    if (kind !== 'group' || targetId === null) {
      setSubgroups([])
      return
    }
    let active = true
    publicApi
      .subgroups(targetId)
      .then((loaded) => {
        if (active) setSubgroups(loaded)
      })
      .catch(() => {
        if (active) setSubgroups([])
      })
    return () => {
      active = false
    }
  }, [kind, targetId])

  useEffect(() => {
    let active = true
    publicApi
      .calendar(date)
      .then((info) => {
        if (active) setCalendar(info)
      })
      .catch(() => {
        if (active) setCalendar(null)
      })
    return () => {
      active = false
    }
  }, [date])

  // Завжди беремо тиждень: з нього ж складається день. Один запит замість двох,
  // і стрічка днів одразу знає кількість пар на кожен день.
  useEffect(() => {
    if (targetId === null) {
      setLoading(false)
      return
    }
    let active = true
    setLoading(true)
    setError(null)

    const load = (): Promise<WeekView> =>
      kind === 'teacher'
        ? publicApi.teacherWeek(targetId, date)
        : kind === 'room'
          ? publicApi.roomWeek(targetId, date)
          : publicApi.groupWeek(targetId, date, subgroupId)

    load()
      .then((loaded) => {
        if (!active) return
        setWeek(loaded)
        storeTarget(kind, targetId)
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
  }, [kind, targetId, date, subgroupId, reloadToken])

  const day = useMemo(
    () => week?.days.find((item) => item.day === date) ?? null,
    [week, date],
  )

  const parity: Parity | null = calendar?.parity ?? null

  // Пн-Пт завжди; субота й неділя — лише якщо того дня справді є пари
  // (робоча субота, перенесення) або користувач саме на них дивиться.
  const weekdays = useMemo(() => {
    const base = weekDates(date, 5)
    const weekend = (week?.days ?? [])
      .filter((item) => item.day_of_week > 5 && item.lessons.length > 0)
      .map((item) => item.day)
    const current = isoWeekday(date) > 5 ? [date] : []
    return [...new Set([...base, ...weekend, ...current])].sort()
  }, [date, week])

  const currentTarget = options.find((option) => option.id === targetId)
  // Поки не завантажився довідник, показуємо скелетон, а не «оберіть групу».
  const busy = loading || (targetId === null && optionsLoading)

  const emptyDates = useMemo(() => {
    const empty = new Set<string>()
    for (const item of week?.days ?? []) {
      if (item.lessons.length === 0) empty.add(item.day)
    }
    return empty
  }, [week])

  const counts = useMemo(() => {
    const result: Record<string, number> = {}
    for (const item of week?.days ?? []) result[item.day] = item.lessons.length
    return result
  }, [week])

  const visibleWeekDays = useMemo(
    () =>
      (week?.days ?? []).filter(
        (item) => item.day_of_week <= 5 || item.lessons.length > 0 || item.day === date,
      ),
    [week, date],
  )

  /** Парність — властивість тижня, тож перемикач зсуває дату на сусідній тиждень. */
  const switchParity = (next: Parity) => {
    if (parity === null || next === parity) return
    const forward = addDays(date, 7)
    const backward = addDays(date, -7)
    const semesterEnd = calendar?.semester_end
    const withinSemester = semesterEnd === null || semesterEnd === undefined || forward <= semesterEnd
    updateParams({ date: withinSemester ? forward : backward })
  }

  const currentWeekNumber = calendar?.week_number ?? day?.week_number ?? week?.week_number ?? null

  // Стрілки рухаються так, як вибрано: у режимі дня — на день, у режимі
  // тижня — на тиждень. Інакше «Сьогодні» й вибраний день поруч зі стрілками,
  // які стрибають на тиждень, збивають з пантелику.
  const previousDate = scope === 'week' ? addDays(mondayOf(date), -7) : addDays(date, -1)
  const nextDate = scope === 'week' ? addDays(mondayOf(date), 7) : addDays(date, 1)
  const previousLabel = scope === 'week' ? 'Попередній тиждень' : 'Попередній день'
  const nextLabel = scope === 'week' ? 'Наступний тиждень' : 'Наступний день'

  const subgroupOptions = [
    { value: 0, label: 'Вся', title: 'Уся група', ariaLabel: 'Уся група' },
    ...subgroups.map((subgroup) => ({
      value: subgroup.id,
      // На вузькому екрані число читається краще за «1 підгр.», а скрінрідер
      // отримує повну назву через aria-label.
      label: subgroup.name,
      ariaLabel: subgroupShort(subgroup.name),
      title: subgroupShort(subgroup.name),
    })),
  ]

  const headerRight = (
    <span className="head-chip">
      {calendar?.is_working ? <span className="head-chip__dot" aria-hidden="true" /> : null}
      <span className="head-chip__date">{formatLongDate(date)}</span>
      {currentWeekNumber ? (
        <span className="head-chip__week">· {currentWeekNumber}-й тижд.</span>
      ) : null}
    </span>
  )

  const pickerOptions: PickerOption[] = options.map((option) => ({
    value: String(option.id),
    label: option.label,
    hint: option.hint,
  }))

  const kindLabel = kind === 'group' ? 'Група' : kind === 'teacher' ? 'Викладач' : 'Аудиторія'

  const toolbar = (
    <div className="board">
      <div className="shell board__context">
        <Picker
          caption={kindLabel}
          valueLabel={currentTarget?.label ?? '—'}
          icon={KIND_ICON[kind]}
          options={pickerOptions}
          value={targetId === null ? '' : String(targetId)}
          onChange={(next) => updateParams({ id: next, subgroup: null })}
          tabs={KIND_TABS}
          tab={kind}
          onTabChange={(next) => updateParams({ kind: next, id: null, subgroup: null })}
          searchPlaceholder={
            kind === 'group'
              ? 'Номер або назва групи…'
              : kind === 'teacher'
                ? 'Прізвище викладача…'
                : 'Номер аудиторії або корпус…'
          }
          emptyText="Нічого не знайдено — спробуйте інший запит"
          ariaLabel={`Обрати: ${kindLabel.toLowerCase()}`}
        />

        {kind === 'group' && subgroups.length > 0 ? (
          <div className="board__group board__group--subgroup">
            <span className="board__label">Підгрупа</span>
            <Segmented
              options={subgroupOptions}
              value={subgroupId ?? 0}
              ariaLabel="Підгрупа"
              small
              onChange={(next) => updateParams({ subgroup: next === 0 ? null : String(next) })}
            />
          </div>
        ) : null}

        <div className="board__grow" />

        {parity ? (
          <div className="board__group board__group--parity">
            <span className="board__label">Тиждень</span>
            <Segmented
              options={PARITY_OPTIONS}
              value={parity === 'EVEN' ? 'EVEN' : 'ODD'}
              ariaLabel="Парність тижня"
              small
              dark
              onChange={switchParity}
            />
          </div>
        ) : null}
      </div>

      <div className="shell board__days">
        <DayStrip
          dates={weekdays}
          value={date}
          counts={counts}
          emptyDates={emptyDates}
          onChange={(next) => updateParams({ date: next, scope: 'day' })}
        />
      </div>
    </div>
  )

  const weekRange =
    weekdays.length > 0
      ? `${formatDayMonth(weekdays[0])} – ${formatDayMonth(weekdays[weekdays.length - 1])}`
      : ''

  return (
    <Layout headerRight={headerRight} toolbar={toolbar}>
      <div className={scope === 'week' ? 'shell schedule schedule--week' : 'shell schedule'}>
        <div className="schedule__main">
          <div className="day-head">
            <div className="day-head__lead">
              <p className="eyebrow">{scope === 'day' ? 'Розклад на день' : 'Розклад на тиждень'}</p>
              <h1 className="day-head__title">
                {scope === 'day' ? formatLongDate(date) : weekRange}
              </h1>
              <p className="day-head__meta">
                {currentTarget ? <span className="day-head__target">{currentTarget.label}</span> : null}
                {parity ? (
                  <span className="meta-chip">
                    <span className={`meta-chip__dot meta-chip__dot--${parity === 'EVEN' ? 'even' : 'odd'}`} />
                    {PARITY_LABEL[parity]}
                  </span>
                ) : null}
                {calendar?.semester_name ? (
                  <span className="meta-chip meta-chip--muted">{calendar.semester_name}</span>
                ) : null}
                {calendar && !calendar.is_working ? (
                  <span className="badge badge--danger">{calendar.closed_reason ?? 'Навчання немає'}</span>
                ) : null}
              </p>
            </div>

            <div className="day-head__tools">
              <Segmented
                options={SCOPE_OPTIONS}
                value={scope}
                ariaLabel="Режим перегляду"
                small
                onChange={(next) => updateParams({ scope: next })}
              />

              <div className="weeknav">
                <button
                  type="button"
                  className="iconbtn"
                  title={previousLabel}
                  aria-label={previousLabel}
                  onClick={() => updateParams({ date: previousDate })}
                >
                  <Icon name="chevron-left" size={18} />
                </button>
                <button
                  type="button"
                  className="iconbtn"
                  title={nextLabel}
                  aria-label={nextLabel}
                  onClick={() => updateParams({ date: nextDate })}
                >
                  <Icon name="chevron-right" size={18} />
                </button>
                <span className="weeknav__sep" aria-hidden="true" />
                <button
                  type="button"
                  className="btn btn--soft btn--sm"
                  onClick={() => updateParams({ date: todayISO() })}
                >
                  Сьогодні
                </button>
              </div>
            </div>
          </div>

          {optionsError ? (
            <ErrorAlert message={optionsError} onRetry={() => updateParams({ id: null })} />
          ) : null}
          {error ? (
            <ErrorAlert message={error} onRetry={() => setReloadToken((value) => value + 1)} />
          ) : null}

          {busy ? (
            <Skeletons />
          ) : error ? null : scope === 'week' ? (
            visibleWeekDays.length > 0 ? (
              <WeekGrid
                days={visibleWeekDays}
                onPickDay={(picked) => updateParams({ date: picked, scope: 'day' })}
              />
            ) : (
              <EmptyState
                title="Розкладу на цей тиждень немає"
                description="Можливо, тиждень поза межами семестру або заняття ще не внесені."
                icon="calendar"
                action={
                  <button
                    type="button"
                    className="btn btn--soft btn--sm"
                    onClick={() => updateParams({ scope: 'day' })}
                  >
                    Перейти до дня
                  </button>
                }
              />
            )
          ) : !day && calendar && !calendar.is_working ? (
            <EmptyState
              title={calendar.closed_reason ?? 'Навчання немає'}
              description="Цього дня занять не заплановано."
              icon="calendar"
            />
          ) : day && !day.is_working ? (
            <EmptyState
              title={day.closed_reason ?? 'Навчання немає'}
              description="Цього дня занять не заплановано."
              icon="calendar"
            />
          ) : day && day.lessons.length > 0 ? (
            <div className="stack">
              {day.lessons.map((lesson) => (
                <LessonCard
                  key={`${lesson.entry_id}-${lesson.exception_id ?? 'base'}`}
                  lesson={lesson}
                  day={day.day}
                />
              ))}
            </div>
          ) : (
            <EmptyState
              title="Пар немає"
              description={
                currentTarget
                  ? `Для «${currentTarget.label}» цього дня занять не знайдено.`
                  : 'Оберіть групу, викладача або аудиторію.'
              }
              icon="clock"
              action={
                <button
                  type="button"
                  className="btn btn--soft btn--sm"
                  onClick={() => updateParams({ date: addDays(date, 1) })}
                >
                  Наступний день
                  <Icon name="chevron-right" size={16} />
                </button>
              }
            />
          )}

          {lessonTypes.length > 0 ? (
            <div className="legend legend--inline" aria-label="Типи занять">
              {lessonTypes.map((type) => (
                <span key={type.id} className="legend__item">
                  <span
                    className="legend__dot"
                    style={{ background: `var(--type-${typeToken(type.code)})` }}
                  />
                  {type.name}
                </span>
              ))}
            </div>
          ) : null}
        </div>

        <aside className="schedule__aside" aria-label="Деталі розкладу">
          <section className="panel panel--week">
            <p className="eyebrow">Навчальний тиждень</p>
            <div className="week-badge">
              <span className="week-badge__num">{currentWeekNumber ?? '—'}</span>
              <span className="week-badge__meta">
                <strong>{parity ? PARITY_LABEL[parity] : 'Поза семестром'}</strong>
                <span>{calendar?.semester_name ?? 'Календар недоступний'}</span>
              </span>
            </div>
          </section>

          {lessonTypes.length > 0 ? (
            <section className="panel">
              <p className="eyebrow">Типи занять</p>
              <ul className="legend">
                {lessonTypes.map((type) => (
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
    </Layout>
  )
}
