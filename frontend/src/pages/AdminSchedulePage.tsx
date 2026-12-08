import { useDeferredValue, useEffect, useMemo, useState } from 'react'
import { Navigate } from 'react-router-dom'

import { adminApi, publicApi } from '../api/endpoints'
import type {
  GroupOption,
  LessonTypeOption,
  PairTimeOption,
  Parity,
  RoomOption,
  ScheduleEntry,
  SemesterOption,
  StreamOption,
  SubgroupOption,
  SubjectOption,
  TeacherOption,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { ComboBox } from '../components/ComboBox'
import type { ComboOption } from '../components/ComboBox'
import { Dialog } from '../components/Dialog'
import { EmptyState, ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'
import { LessonForm } from '../components/LessonForm'
import { ManageNav } from '../components/ManageNav'
import { Menu } from '../components/Menu'
import { DAY_NAMES_SHORT, formatTime, isoWeekday, todayISO } from '../lib/dates'
import { PARITY_LABEL, typeToken } from '../lib/lessons'

interface Refs {
  subjects: SubjectOption[]
  lessonTypes: LessonTypeOption[]
  times: PairTimeOption[]
  teachers: TeacherOption[]
  rooms: RoomOption[]
  groups: GroupOption[]
  subgroups: SubgroupOption[]
  streams: StreamOption[]
}

const EMPTY_REFS: Refs = {
  subjects: [],
  lessonTypes: [],
  times: [],
  teachers: [],
  rooms: [],
  groups: [],
  subgroups: [],
  streams: [],
}

interface Filters {
  search: string
  faculty: string
  day: string
  group: string
  teacher: string
  type: string
  parity: string
  room: string
}

const EMPTY_FILTERS: Filters = {
  search: '',
  faculty: '',
  day: '',
  group: '',
  teacher: '',
  type: '',
  parity: '',
  room: '',
}

const PAGE_SIZE = 25

const PARITY_FILTERS: { value: '' | Parity; label: string }[] = [
  { value: '', label: 'Усі тижні' },
  // Ті самі підписи, що в картках і формі заняття.
  { value: 'ODD', label: PARITY_LABEL.ODD },
  { value: 'EVEN', label: PARITY_LABEL.EVEN },
  { value: 'BOTH', label: PARITY_LABEL.BOTH },
]

function isCurrentSemester(semester: SemesterOption, today: string): boolean {
  return semester.start_date <= today && today <= semester.end_date
}

function semesterLabel(semester: SemesterOption, today: string): string {
  const range = `${semester.start_date.slice(0, 4)}`
  return `${semester.name} (${range})${isCurrentSemester(semester, today) ? ' · поточний' : ''}`
}

export function AdminSchedulePage() {
  const { user, loading: authLoading, can } = useAuth()
  const canCreate = can('schedule.create')
  const canEdit = can('schedule.edit')
  const canDelete = can('schedule.delete')

  const [refs, setRefs] = useState<Refs>(EMPTY_REFS)
  const [semesters, setSemesters] = useState<SemesterOption[]>([])
  const [semesterId, setSemesterId] = useState<number | null>(null)
  const [entries, setEntries] = useState<ScheduleEntry[]>([])
  const [refsLoading, setRefsLoading] = useState(true)
  const [entriesLoading, setEntriesLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<ScheduleEntry | 'new' | null>(null)
  const [deleting, setDeleting] = useState<ScheduleEntry | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)

  const today = todayISO()
  const sortedSemesters = useMemo(
    () =>
      [...semesters].sort((left, right) => {
        const leftCurrent = isCurrentSemester(left, today)
        const rightCurrent = isCurrentSemester(right, today)
        if (leftCurrent !== rightCurrent) return leftCurrent ? -1 : 1
        return left.start_date.localeCompare(right.start_date)
      }),
    [semesters, today],
  )

  useEffect(() => {
    let active = true
    setRefsLoading(true)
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
      .then(async ([subjects, lessonTypes, times, teachers, rooms, groups, streams, semesterList]) => {
        if (!active) return
        const subgroupLists = await Promise.all(groups.map((group) => publicApi.subgroups(group.id)))
        if (!active) return
        const current = semesterList.find((semester) => isCurrentSemester(semester, today))
        setRefs({
          subjects,
          lessonTypes,
          times,
          teachers,
          rooms,
          groups,
          subgroups: subgroupLists.flat(),
          streams,
        })
        setSemesters(semesterList)
        setSemesterId((previous) => previous ?? current?.id ?? semesterList[0]?.id ?? null)
      })
      .catch((cause: Error) => {
        if (active) setError(cause.message)
      })
      .finally(() => {
        if (active) setRefsLoading(false)
      })
    return () => {
      active = false
    }
  }, [today])

  useEffect(() => {
    if (semesterId === null) return
    let active = true
    setEntriesLoading(true)
    setError(null)
    adminApi
      .entries(semesterId)
      .then((loaded) => {
        if (active) setEntries(loaded)
      })
      .catch((cause: Error) => {
        if (active) setError(cause.message)
      })
      .finally(() => {
        if (active) setEntriesLoading(false)
      })
    return () => {
      active = false
    }
  }, [semesterId, reloadToken])

  const subjectMap = useMemo(
    () => new Map(refs.subjects.map((item) => [item.id, item])),
    [refs.subjects],
  )
  const typeMap = useMemo(
    () => new Map(refs.lessonTypes.map((item) => [item.id, item])),
    [refs.lessonTypes],
  )
  const pairMap = useMemo(
    () => new Map(refs.times.map((item) => [item.id, item])),
    [refs.times],
  )
  const teacherMap = useMemo(
    () => new Map(refs.teachers.map((item) => [item.id, item])),
    [refs.teachers],
  )
  const roomMap = useMemo(
    () => new Map(refs.rooms.map((item) => [item.id, item])),
    [refs.rooms],
  )
  const groupMap = useMemo(
    () => new Map(refs.groups.map((item) => [item.id, item])),
    [refs.groups],
  )
  const subgroupMap = useMemo(
    () => new Map(refs.subgroups.map((item) => [item.id, item])),
    [refs.subgroups],
  )
  const streamMap = useMemo(
    () => new Map(refs.streams.map((item) => [item.id, item])),
    [refs.streams],
  )
  const streamGroups = useMemo(
    () => new Map(refs.streams.map((stream) => [stream.id, new Set(stream.group_ids)])),
    [refs.streams],
  )

  const labelsFor = (entry: ScheduleEntry) => {
    const subject = subjectMap.get(entry.subject_id)
    const type = typeMap.get(entry.lesson_type_id)
    const pair = pairMap.get(entry.pair_time_id)
    const teachers = entry.teacher_ids
      .map((id) => teacherMap.get(id)?.short_name)
      .filter(Boolean) as string[]
    const rooms = entry.room_ids
      .map((id) => roomMap.get(id)?.number)
      .filter(Boolean) as string[]
    const groups = entry.group_ids
      .map((id) => groupMap.get(id)?.name)
      .filter(Boolean) as string[]
    const streams = entry.stream_ids
      .map((id) => streamMap.get(id)?.name)
      .filter(Boolean) as string[]
    const subgroups = entry.subgroup_ids
      .map((id) => subgroupMap.get(id))
      .filter(Boolean)
      .map((subgroup) => ({
        group: groupMap.get(subgroup!.group_id)?.name ?? '',
        name: subgroup!.name,
      }))
    return { subject, type, pair, teachers, rooms, groups, streams, subgroups }
  }

  // Факультети беремо з груп: адміністратор бачить лише ті, де в нього є групи.
  const facultyOptions = useMemo<ComboOption[]>(() => {
    const seen = new Map<number, ComboOption>()
    for (const group of refs.groups) {
      if (group.faculty_id === null || seen.has(group.faculty_id)) continue
      seen.set(group.faculty_id, {
        value: String(group.faculty_id),
        label: group.faculty_name ?? `Факультет #${group.faculty_id}`,
        hint: group.faculty_short_name ?? undefined,
      })
    }
    return [...seen.values()].sort((a, b) => a.label.localeCompare(b.label, 'uk'))
  }, [refs.groups])

  const groupOptions = useMemo<ComboOption[]>(
    () =>
      refs.groups
        .filter((group) => !filters.faculty || String(group.faculty_id) === filters.faculty)
        .map((group) => ({
          value: String(group.id),
          label: group.name,
          hint: [
            group.course ? `${group.course} курс` : null,
            group.department_name,
          ]
            .filter(Boolean)
            .join(' · '),
        })),
    [refs.groups, filters.faculty],
  )

  const teacherOptions = useMemo<ComboOption[]>(
    () =>
      [...refs.teachers]
        .sort((a, b) => a.full_name.localeCompare(b.full_name, 'uk'))
        .map((teacher) => ({
          value: String(teacher.id),
          label: teacher.short_name,
          hint: [teacher.full_name, ...teacher.department_names].join(' · '),
        })),
    [refs.teachers],
  )

  const roomOptions = useMemo<ComboOption[]>(
    () =>
      refs.rooms.map((room) => ({
        value: String(room.id),
        label: room.number,
        hint: [room.building_name, room.capacity ? `${room.capacity} місць` : null]
          .filter(Boolean)
          .join(' · '),
      })),
    [refs.rooms],
  )

  const deferredSearch = useDeferredValue(filters.search)
  const visibleEntries = useMemo(() => {
    const needle = deferredSearch.trim().toLocaleLowerCase('uk')
    const day = filters.day ? Number(filters.day) : null
    const group = filters.group ? Number(filters.group) : null
    const teacher = filters.teacher ? Number(filters.teacher) : null
    const type = filters.type ? Number(filters.type) : null
    const room = filters.room ? Number(filters.room) : null
    const parity = filters.parity as '' | Parity
    const faculty = filters.faculty ? Number(filters.faculty) : null

    const result = entries.filter((entry) => {
      if (day !== null && entry.day_of_week !== day) return false
      if (teacher !== null && !entry.teacher_ids.includes(teacher)) return false
      if (type !== null && entry.lesson_type_id !== type) return false
      if (room !== null && !entry.room_ids.includes(room)) return false
      if (parity && entry.week_parity !== parity) return false
      if (faculty !== null) {
        const inFaculty = (groupId: number | undefined) =>
          groupId !== undefined && groupMap.get(groupId)?.faculty_id === faculty
        const touches =
          entry.group_ids.some(inFaculty) ||
          entry.stream_ids.some((streamId) =>
            [...(streamGroups.get(streamId) ?? [])].some(inFaculty),
          ) ||
          entry.subgroup_ids.some((subgroupId) =>
            inFaculty(subgroupMap.get(subgroupId)?.group_id),
          )
        if (!touches) return false
      }
      if (group !== null) {
        const direct = entry.group_ids.includes(group)
        const viaStream = entry.stream_ids.some((streamId) =>
          streamGroups.get(streamId)?.has(group),
        )
        const viaSubgroup = entry.subgroup_ids.some(
          (subgroupId) => subgroupMap.get(subgroupId)?.group_id === group,
        )
        if (!direct && !viaStream && !viaSubgroup) return false
      }
      if (!needle) return true

      const labels = labelsFor(entry)
      return [
        labels.subject?.name ?? '',
        labels.subject?.short_name ?? '',
        labels.type?.name ?? '',
        ...labels.teachers,
        ...labels.rooms,
        ...labels.groups,
        ...labels.streams.map((name) => `потік ${name}`),
        ...labels.subgroups.map((subgroup) => `${subgroup.group} ${subgroup.name}`),
        entry.note ?? '',
      ]
        .join(' ')
        .toLocaleLowerCase('uk')
        .includes(needle)
    })

    return result.sort((left, right) => {
      if (left.day_of_week !== right.day_of_week) return left.day_of_week - right.day_of_week
      const leftPair = pairMap.get(left.pair_time_id)?.number ?? 99
      const rightPair = pairMap.get(right.pair_time_id)?.number ?? 99
      if (leftPair !== rightPair) return leftPair - rightPair
      return (subjectMap.get(left.subject_id)?.name ?? '').localeCompare(
        subjectMap.get(right.subject_id)?.name ?? '',
        'uk',
      )
    })
  }, [entries, deferredSearch, filters, pairMap, subjectMap, streamGroups, subgroupMap, groupMap])

  const hasActiveFilters =
    filters.search !== '' ||
    filters.faculty !== '' ||
    filters.day !== '' ||
    filters.group !== '' ||
    filters.teacher !== '' ||
    filters.type !== '' ||
    filters.parity !== '' ||
    filters.room !== ''

  const pageCount = Math.max(1, Math.ceil(visibleEntries.length / PAGE_SIZE))
  const safePage = Math.min(page, pageCount)
  const pageEntries = visibleEntries.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  const patchFilters = (changes: Partial<Filters>) => {
    setFilters((previous) => ({ ...previous, ...changes }))
    setPage(1)
  }

  const reload = () => {
    setReloadToken((value) => value + 1)
    setPage(1)
  }

  const removeEntry = async () => {
    if (!deleting) return
    setDeleteBusy(true)
    setError(null)
    try {
      await adminApi.deleteEntry(deleting.id)
      setDeleting(null)
      setNotice('Заняття видалено')
      reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося видалити заняття')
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

  const editingEntry = editing === 'new' ? null : editing
  const currentGroupId = filters.group ? Number(filters.group) : refs.groups[0]?.id ?? null
  const defaultDay = filters.day ? Number(filters.day) : isoWeekday(today)
  const deletingLabels = deleting ? labelsFor(deleting) : null

  return (
    <Layout>
      <ManageNav />
      <div className="shell page-head">
        <div>
          <p className="eyebrow">Керування</p>
          <h1 className="page-head__title">Заняття</h1>
          <p className="page-head__lead">
            Усі заняття семестру одним списком. Фільтри працюють локально — сервер не
            навантажується на кожне натискання.
          </p>
        </div>
      </div>

      <div className="shell admin-schedule">
        {notice ? <Notice message={notice} onClose={() => setNotice(null)} /> : null}
        {error ? <ErrorAlert message={error} onRetry={reload} /> : null}

        <div className="admin-toolbar">
          <label className="field field--inline" htmlFor="admin-semester">
            <span className="field__label">Семестр</span>
            <select
              id="admin-semester"
              className="select"
              value={semesterId ?? ''}
              onChange={(event) => {
                setSemesterId(Number(event.target.value))
                setPage(1)
              }}
            >
              {sortedSemesters.length === 0 ? <option value="">—</option> : null}
              {sortedSemesters.map((semester) => (
                <option key={semester.id} value={semester.id}>
                  {semesterLabel(semester, today)}
                </option>
              ))}
            </select>
          </label>
          <div className="admin-toolbar__spacer" />
          <button
            type="button"
            className="btn btn--primary btn--sm"
            disabled={!canCreate || semesterId === null}
            onClick={() => setEditing('new')}
          >
            <Icon name="plus" size={17} />
            Заняття
          </button>
        </div>

        <section className="panel admin-filters" aria-label="Фільтри занять">
          <label className="input-wrap admin-filters__search" htmlFor="entry-search">
            <Icon name="search" size={17} />
            <input
              id="entry-search"
              className="input input--icon"
              type="search"
              value={filters.search}
              placeholder="Дисципліна, викладач, група…"
              onChange={(event) => patchFilters({ search: event.target.value })}
            />
          </label>

          <div className="admin-filters__grid">
            {facultyOptions.length > 1 ? (
              <div className="filter">
                <span className="filter__label">Факультет</span>
                <ComboBox
                  id="filter-faculty"
                  value={filters.faculty}
                  options={facultyOptions}
                  emptyLabel="Усі факультети"
                  searchPlaceholder="Назва факультету…"
                  ariaLabel="Факультет"
                  onChange={(faculty) => {
                    // Група з іншого факультету після зміни факультету вже не підходить.
                    const keepGroup =
                      !faculty ||
                      !filters.group ||
                      String(groupMap.get(Number(filters.group))?.faculty_id) === faculty
                    patchFilters({ faculty, group: keepGroup ? filters.group : '' })
                  }}
                />
              </div>
            ) : null}
            <label className="filter" htmlFor="filter-day">
              <span className="filter__label">День</span>
              <select
                id="filter-day"
                className="select"
                value={filters.day}
                onChange={(event) => patchFilters({ day: event.target.value })}
              >
                <option value="">Усі дні</option>
                {DAY_NAMES_SHORT.map((name, index) => (
                  <option key={name} value={index + 1}>
                    {name}
                  </option>
                ))}
              </select>
            </label>

            <div className="filter">
              <span className="filter__label">Група</span>
              <ComboBox
                id="filter-group"
                value={filters.group}
                options={groupOptions}
                emptyLabel="Усі групи"
                searchPlaceholder="Назва групи…"
                ariaLabel="Група"
                onChange={(group) => patchFilters({ group })}
              />
            </div>

            <div className="filter">
              <span className="filter__label">Викладач</span>
              <ComboBox
                id="filter-teacher"
                value={filters.teacher}
                options={teacherOptions}
                emptyLabel="Усі викладачі"
                searchPlaceholder="Прізвище або кафедра…"
                ariaLabel="Викладач"
                onChange={(teacher) => patchFilters({ teacher })}
              />
            </div>

            <label className="filter" htmlFor="filter-type">
              <span className="filter__label">Тип заняття</span>
              <select
                id="filter-type"
                className="select"
                value={filters.type}
                onChange={(event) => patchFilters({ type: event.target.value })}
              >
                <option value="">Усі типи</option>
                {refs.lessonTypes.map((type) => (
                  <option key={type.id} value={type.id}>
                    {type.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="filter" htmlFor="filter-parity">
              <span className="filter__label">Тиждень</span>
              <select
                id="filter-parity"
                className="select"
                value={filters.parity}
                onChange={(event) => patchFilters({ parity: event.target.value })}
              >
                {PARITY_FILTERS.map((item) => (
                  <option key={item.value || 'all'} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>

            <div className="filter">
              <span className="filter__label">Аудиторія</span>
              <ComboBox
                id="filter-room"
                value={filters.room}
                options={roomOptions}
                emptyLabel="Усі аудиторії"
                searchPlaceholder="Номер або корпус…"
                ariaLabel="Аудиторія"
                onChange={(room) => patchFilters({ room })}
              />
            </div>
          </div>

          <div className="admin-filters__bottom">
            <span className="data__count">
              Знайдено {visibleEntries.length} із {entries.length}
              {pageCount > 1 ? ` · сторінка ${safePage}/${pageCount}` : ''}
            </span>
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              disabled={!hasActiveFilters}
              onClick={() => {
                setFilters(EMPTY_FILTERS)
                setPage(1)
              }}
            >
              Скинути фільтри
            </button>
          </div>
        </section>

        <section className="panel admin-list" aria-label="Список занять">
          {refsLoading || entriesLoading ? (
            <div className="admin-list__state">
              <Skeletons count={4} />
            </div>
          ) : visibleEntries.length === 0 ? (
            <div className="admin-list__state">
              <EmptyState
                title={
                  entries.length === 0 ? 'У цьому семестрі ще немає занять' : 'Нічого не знайдено'
                }
                description={
                  entries.length === 0
                    ? 'Додайте перше заняття кнопкою «Заняття».'
                    : 'Змініть фільтри або скиньте їх.'
                }
                icon="clock"
                action={
                  entries.length === 0 && canCreate && semesterId !== null ? (
                    <button
                      type="button"
                      className="btn btn--primary btn--sm"
                      onClick={() => setEditing('new')}
                    >
                      <Icon name="plus" size={17} />
                      Додати заняття
                    </button>
                  ) : undefined
                }
              />
            </div>
          ) : (
            <>
            <table className="entries-table">
              <thead>
                <tr>
                  <th>Коли</th>
                  <th>Дисципліна</th>
                  <th>Тип</th>
                  <th>Викладач</th>
                  <th>Аудиторія</th>
                  <th>Кого навчаємо</th>
                  <th>Тиждень</th>
                  <th aria-label="Дії" />
                </tr>
              </thead>
              <tbody>
                {pageEntries.map((entry) => {
                  const labels = labelsFor(entry)
                  const audience = [
                    ...labels.groups,
                    ...labels.streams.map((name) => `Потік ${name}`),
                    ...labels.subgroups.map((subgroup) =>
                      subgroup.group
                        ? `${subgroup.group} · ${subgroup.name} підгр.`
                        : `${subgroup.name} підгр.`,
                    ),
                  ]
                  const dayName = DAY_NAMES_SHORT[entry.day_of_week - 1] ?? '—'
                  return (
                    <tr key={entry.id}>
                      <td data-label="Коли">
                        <span className="entry-day">{dayName}</span>
                        <span className="entry-time">
                          {labels.pair?.number ?? '—'} пара ·{' '}
                          {labels.pair ? `${formatTime(labels.pair.starts_at)}–${formatTime(labels.pair.ends_at)}` : '—'}
                        </span>
                      </td>
                      <td data-label="Дисципліна">
                        <strong>{labels.subject?.name ?? `#${entry.subject_id}`}</strong>
                        {entry.note ? <span className="entry-note">{entry.note}</span> : null}
                      </td>
                      <td data-label="Тип">
                        <span
                          className="entry-type"
                          style={{
                            background: `var(--type-${typeToken(labels.type?.code ?? '')})`,
                          }}
                        >
                          {labels.type?.name ?? '—'}
                        </span>
                      </td>
                      <td data-label="Викладач">{labels.teachers.join(', ') || '—'}</td>
                      <td data-label="Аудиторія">
                        {labels.rooms.length > 0 ? labels.rooms.join(', ') : '—'}
                      </td>
                      <td data-label="Кого навчаємо">{audience.join(', ') || '—'}</td>
                      <td data-label="Тиждень">
                        <span className={`entry-parity entry-parity--${entry.week_parity.toLowerCase()}`}>
                          {PARITY_LABEL[entry.week_parity]}
                        </span>
                      </td>
                      <td className="entry-actions">
                        <Menu
                          label="Дії"
                          ariaLabel={`Дії з заняттям «${labels.subject?.name ?? entry.id}»`}
                          icon="more"
                          items={[
                            {
                              label: 'Редагувати заняття',
                              icon: 'edit',
                              disabled: !canEdit,
                              onSelect: () => setEditing(entry),
                            },
                            {
                              label: 'Видалити',
                              icon: 'trash',
                              tone: 'danger',
                              disabled: !canDelete,
                              onSelect: () => setDeleting(entry),
                            },
                          ]}
                        />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {pageCount > 1 ? (
              <div className="entries-pager">
                <button
                  type="button"
                  className="btn btn--sm"
                  disabled={safePage === 1}
                  onClick={() => setPage(safePage - 1)}
                >
                  ← Попередня
                </button>
                <span className="data__count">
                  Сторінка {safePage} з {pageCount}
                </span>
                <button
                  type="button"
                  className="btn btn--sm"
                  disabled={safePage === pageCount}
                  onClick={() => setPage(safePage + 1)}
                >
                  Наступна →
                </button>
              </div>
            ) : null}
            </>
          )}
        </section>
      </div>

      {editing !== null && semesterId !== null ? (
        <LessonForm
          refs={refs}
          semesterId={semesterId}
          entry={editingEntry}
          defaults={{ dayOfWeek: defaultDay, groupId: currentGroupId }}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            setNotice('Зміни збережено')
            reload()
          }}
        />
      ) : null}

      {deleting && deletingLabels ? (
        <Dialog
          title="Видалити заняття?"
          description="Заняття зникне з базового розкладу на весь семестр. Точкові зміни на дату не видаляються."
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
                onClick={removeEntry}
                disabled={deleteBusy}
              >
                <Icon name="trash" size={17} />
                {deleteBusy ? 'Видаляємо…' : 'Видалити'}
              </button>
            </>
          }
        >
          <p className="dialog__text">
            {deletingLabels.subject?.name ?? `#${deleting.subject_id}`} ·{' '}
            {DAY_NAMES_SHORT[deleting.day_of_week - 1]} ·{' '}
            {deletingLabels.pair?.number ?? '—'} пара
          </p>
        </Dialog>
      ) : null}
    </Layout>
  )
}
