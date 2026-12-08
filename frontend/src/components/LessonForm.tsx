import { useEffect, useRef, useState } from 'react'

import { adminApi } from '../api/endpoints'
import type {
  Conflict,
  GroupOption,
  LessonTypeOption,
  PairTimeOption,
  Parity,
  RoomOption,
  ScheduleEntry,
  ScheduleEntryPayload,
  SubgroupOption,
  SubjectOption,
  TeacherOption,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { conflictText, slotText } from '../lib/conflicts'
import { DAY_NAMES } from '../lib/dates'
import { subgroupLabel } from '../lib/lessons'
import { Dialog } from './Dialog'
import { Icon } from './Icon'
import { MultiSelect } from './MultiSelect'
import type { MultiOption } from './MultiSelect'

export interface LessonFormRefs {
  subjects: SubjectOption[]
  lessonTypes: LessonTypeOption[]
  times: PairTimeOption[]
  teachers: TeacherOption[]
  rooms: RoomOption[]
  groups: GroupOption[]
  subgroups: SubgroupOption[]
  streams: { id: number; name: string }[]
}

interface LessonFormProps {
  refs: LessonFormRefs
  semesterId: number
  /** Заняття для редагування; порожньо — створюємо нове. */
  entry?: ScheduleEntry | null
  defaults?: { dayOfWeek: number; groupId: number | null }
  onClose: () => void
  onSaved: () => void
}

const PARITIES: { value: Parity; label: string }[] = [
  { value: 'BOTH', label: 'Щотижня' },
  { value: 'ODD', label: 'I Непарний' },
  { value: 'EVEN', label: 'II Парний' },
]

export function LessonForm({
  refs,
  semesterId,
  entry,
  defaults,
  onClose,
  onSaved,
}: LessonFormProps) {
  const { can } = useAuth()
  const [form, setForm] = useState<ScheduleEntryPayload>(() => ({
    semester_id: semesterId,
    subject_id: entry?.subject_id ?? refs.subjects[0]?.id ?? 0,
    lesson_type_id: entry?.lesson_type_id ?? refs.lessonTypes[0]?.id ?? 0,
    pair_time_id: entry?.pair_time_id ?? refs.times[0]?.id ?? 0,
    day_of_week: entry?.day_of_week ?? defaults?.dayOfWeek ?? 1,
    week_parity: entry?.week_parity ?? 'BOTH',
    note: entry?.note ?? '',
    teacher_ids: entry?.teacher_ids ?? [],
    room_ids: entry?.room_ids ?? [],
    group_ids: entry?.group_ids ?? (defaults?.groupId ? [defaults.groupId] : []),
    subgroup_ids: entry?.subgroup_ids ?? [],
    stream_ids: entry?.stream_ids ?? [],
  }))
  const [conflicts, setConflicts] = useState<Conflict[]>([])
  const [overrideReason, setOverrideReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const conflictsRef = useRef<HTMLDivElement>(null)

  // Конфлікти зʼявляються внизу довгої форми — підводимо їх до очей.
  useEffect(() => {
    if (conflicts.length > 0) {
      conflictsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [conflicts])

  const blocking = conflicts.filter((conflict) => conflict.severity === 'ERROR')
  const canOverride = can('schedule.override_conflict')
  const slot = slotText(
    form.day_of_week,
    refs.times.find((time) => time.id === form.pair_time_id)?.number ?? null,
  )

  const patch = (changes: Partial<ScheduleEntryPayload>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const payload: ScheduleEntryPayload = {
        ...form,
        note: form.note?.trim() ? form.note.trim() : null,
        override_reason: overrideReason.trim() ? overrideReason.trim() : null,
      }
      const result = entry
        ? await adminApi.updateEntry(entry.id, payload)
        : await adminApi.createEntry(payload)

      setConflicts(result.conflicts)
      if (result.saved) {
        onSaved()
        return
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося зберегти заняття')
    } finally {
      setBusy(false)
    }
  }

  const teacherOptions: MultiOption[] = refs.teachers.map((teacher) => ({
    value: teacher.id,
    label: teacher.short_name,
    hint: teacher.department_names[0],
  }))
  const roomOptions: MultiOption[] = refs.rooms.map((room) => ({
    value: room.id,
    label: `${room.number}`,
    hint: room.building_name,
  }))
  const groupOptions: MultiOption[] = refs.groups.map((group) => ({
    value: group.id,
    label: group.name,
    hint: group.course ? `${group.course} курс` : undefined,
  }))
  const subgroupOptions: MultiOption[] = refs.subgroups.map((subgroup) => ({
    value: subgroup.id,
    label: subgroupLabel(subgroup.name),
  }))
  const streamOptions: MultiOption[] = refs.streams.map((stream) => ({
    value: stream.id,
    label: stream.name,
  }))

  const ready = refs.subjects.length > 0 && refs.times.length > 0 && refs.lessonTypes.length > 0
  const submitBlocked = busy || !ready || (blocking.length > 0 && (!canOverride || !overrideReason.trim()))

  return (
    <Dialog
      title={entry ? 'Редагування заняття' : 'Нове заняття'}
      description={`${DAY_NAMES[form.day_of_week - 1] ?? ''} · ${
        refs.times.find((time) => time.id === form.pair_time_id)?.number ?? '—'
      } пара`}
      onClose={onClose}
      size="lg"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="lesson-form" className="btn btn--primary" disabled={submitBlocked}>
            <Icon name={blocking.length > 0 ? 'shield' : 'check'} size={17} />
            {blocking.length > 0 ? 'Зберегти попри конфлікт' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="lesson-form" className="form" onSubmit={submit}>
        {!ready ? (
          <div className="alert alert--warning" role="status">
            <Icon name="alert" size={18} />
            <span className="alert__text">
              Довідники (дисципліни, пари, типи занять) ще не завантажені — спробуйте закрити й
              відкрити форму знову.
            </span>
          </div>
        ) : null}

        <section className="form-section">
          <h3 className="form-section__title">Що і коли</h3>
          <div className="form__grid">
            <label className="field field--wide" htmlFor="subject">
              <span className="field__label">Дисципліна</span>
              <select
                id="subject"
                className="select"
                value={form.subject_id}
                onChange={(event) => patch({ subject_id: Number(event.target.value) })}
              >
                {refs.subjects.map((subject) => (
                  <option key={subject.id} value={subject.id}>
                    {subject.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="field" htmlFor="lesson-type">
              <span className="field__label">Тип заняття</span>
              <select
                id="lesson-type"
                className="select"
                value={form.lesson_type_id}
                onChange={(event) => patch({ lesson_type_id: Number(event.target.value) })}
              >
                {refs.lessonTypes.map((type) => (
                  <option key={type.id} value={type.id}>
                    {type.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="field" htmlFor="day">
              <span className="field__label">День тижня</span>
              <select
                id="day"
                className="select"
                value={form.day_of_week}
                onChange={(event) => patch({ day_of_week: Number(event.target.value) })}
              >
                {DAY_NAMES.map((name, index) => (
                  <option key={name} value={index + 1}>
                    {name}
                  </option>
                ))}
              </select>
            </label>

            <label className="field" htmlFor="pair">
              <span className="field__label">Пара</span>
              <select
                id="pair"
                className="select"
                value={form.pair_time_id}
                onChange={(event) => patch({ pair_time_id: Number(event.target.value) })}
              >
                {refs.times.map((time) => (
                  <option key={time.id} value={time.id}>
                    {time.number} · {time.starts_at.slice(0, 5)}–{time.ends_at.slice(0, 5)}
                  </option>
                ))}
              </select>
            </label>

            <label className="field" htmlFor="parity">
              <span className="field__label">Тижні</span>
              <select
                id="parity"
                className="select"
                value={form.week_parity}
                onChange={(event) => patch({ week_parity: event.target.value as Parity })}
              >
                {PARITIES.map((parity) => (
                  <option key={parity.value} value={parity.value}>
                    {parity.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </section>

        <section className="form-section">
          <h3 className="form-section__title">Хто веде і де</h3>
          <div className="form__grid form__grid--two">
            <MultiSelect
              label="Викладачі"
              options={teacherOptions}
              values={form.teacher_ids}
              onChange={(values) => patch({ teacher_ids: values })}
              placeholder="Обрати викладачів"
              searchPlaceholder="Прізвище…"
            />
            <MultiSelect
              label="Аудиторії"
              options={roomOptions}
              values={form.room_ids}
              onChange={(values) => patch({ room_ids: values })}
              placeholder="Обрати аудиторії"
              searchPlaceholder="Номер або корпус…"
            />
          </div>
        </section>

        <section className="form-section">
          <h3 className="form-section__title">Кого навчаємо</h3>
          <div className="form__grid form__grid--three">
            <MultiSelect
              label="Групи"
              options={groupOptions}
              values={form.group_ids}
              onChange={(values) => patch({ group_ids: values })}
              placeholder="Обрати групи"
              searchPlaceholder="Назва групи…"
            />
            <MultiSelect
              label="Підгрупи"
              options={subgroupOptions}
              values={form.subgroup_ids}
              onChange={(values) => patch({ subgroup_ids: values })}
              placeholder="Уся група"
              searchPlaceholder="Підгрупа…"
              hint="Порожньо — пара для всієї групи"
            />
            <MultiSelect
              label="Потоки"
              options={streamOptions}
              values={form.stream_ids}
              onChange={(values) => patch({ stream_ids: values })}
              placeholder="Без потоку"
              searchPlaceholder="Назва потоку…"
            />
          </div>
        </section>

        <label className="field" htmlFor="note">
          <span className="field__label">Примітка</span>
          <input
            id="note"
            className="input"
            value={form.note ?? ''}
            onChange={(event) => patch({ note: event.target.value })}
            placeholder="Напр. «дистанційно» або «спільно з ПЗ-321»"
          />
        </label>

        {conflicts.length > 0 ? (
          <div
            ref={conflictsRef}
            className={blocking.length > 0 ? 'conflict conflict--blocking' : 'conflict'}
            role="alert"
          >
            <div className="conflict__head">
              <Icon name="alert" size={18} />
              <strong>
                {blocking.length > 0
                  ? `Конфлікти, які блокують збереження (${slot})`
                  : `Попередження (${slot})`}
              </strong>
            </div>
            <ul className="conflict__list">
              {conflicts.map((conflict, index) => (
                <li key={`${conflict.other_entry_id}-${index}`}>
                  {conflictText(conflict, {
                    teachers: refs.teachers,
                    rooms: refs.rooms,
                    groups: refs.groups,
                    subgroups: refs.subgroups,
                  })}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {blocking.length > 0 ? (
          canOverride ? (
            <label className="field" htmlFor="override">
              <span className="field__label">Причина збереження попри конфлікт (обовʼязково)</span>
              <input
                id="override"
                className="input"
                value={overrideReason}
                onChange={(event) => setOverrideReason(event.target.value)}
                placeholder="Напр. «погоджено з деканатом, аудиторія ділиться»"
              />
              <span className="field__hint">
                Причина потрапить у журнал аудиту разом з вашим обліковим записом.
              </span>
            </label>
          ) : (
            <p className="field__hint">
              Щоб зберегти попри конфлікт, потрібне право schedule.override_conflict.
            </p>
          )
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
