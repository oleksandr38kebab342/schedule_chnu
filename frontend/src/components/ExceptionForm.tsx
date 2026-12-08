import { useState } from 'react'

import { adminApi } from '../api/endpoints'
import type {
  ExceptionAction,
  LessonView,
  PairTimeOption,
  RoomOption,
  ScheduleExceptionPayload,
  TeacherOption,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { formatLongDate } from '../lib/dates'
import { Dialog } from './Dialog'
import { Icon } from './Icon'
import type { IconName } from './Icon'

interface ExceptionFormProps {
  lesson: LessonView
  /** Дата, на якій діє зміна (саме цей день показано в розкладі). */
  date: string
  teachers: TeacherOption[]
  rooms: RoomOption[]
  times: PairTimeOption[]
  onClose: () => void
  onSaved: () => void
}

interface ActionSpec {
  value: ExceptionAction
  label: string
  hint: string
  permission: string
  icon: IconName
}

const ACTIONS: ActionSpec[] = [
  {
    value: 'CANCEL',
    label: 'Скасувати',
    hint: 'Пара не відбудеться лише цього дня, шаблон не зміниться.',
    permission: 'schedule.cancel',
    icon: 'close',
  },
  {
    value: 'REPLACE',
    label: 'Заміна',
    hint: 'Інший викладач, аудиторія або час у цей день.',
    permission: 'schedule.edit',
    icon: 'swap',
  },
  {
    value: 'MOVE',
    label: 'Перенести',
    hint: 'Пара відбудеться іншого дня або в інший час.',
    permission: 'schedule.move',
    icon: 'arrow-right',
  },
]

export function ExceptionForm({
  lesson,
  date,
  teachers,
  rooms,
  times,
  onClose,
  onSaved,
}: ExceptionFormProps) {
  const { can } = useAuth()
  const allowed = ACTIONS.filter((item) => can(item.permission))
  const [action, setAction] = useState<ExceptionAction>(allowed[0]?.value ?? 'CANCEL')
  const [newDate, setNewDate] = useState('')
  const [pairId, setPairId] = useState(0)
  const [roomId, setRoomId] = useState(0)
  const [teacherId, setTeacherId] = useState(0)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    const payload: ScheduleExceptionPayload = {
      action,
      on_date: date,
      new_date: action === 'MOVE' && newDate ? newDate : null,
      new_pair_time_id: action === 'CANCEL' || pairId === 0 ? null : pairId,
      new_room_id: action === 'CANCEL' || roomId === 0 ? null : roomId,
      new_teacher_id: action === 'REPLACE' && teacherId !== 0 ? teacherId : null,
      reason: reason.trim() ? reason.trim() : null,
    }
    try {
      await adminApi.createException(lesson.entry_id, payload)
      onSaved()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося зберегти зміну')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={`Зміна: ${lesson.subject_name}`}
      description={`${formatLongDate(date)} · ${lesson.pair_number} пара · ${lesson.lesson_type_name}`}
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button
            type="submit"
            form="exception-form"
            className="btn btn--primary"
            disabled={busy || allowed.length === 0}
          >
            <Icon name="check" size={17} />
            Зберегти зміну
          </button>
        </>
      }
    >
      <form id="exception-form" className="form" onSubmit={submit}>
        {allowed.length === 0 ? (
          <div className="alert alert--danger" role="alert">
            <Icon name="lock" size={18} />
            <span className="alert__text">
              У вашій ролі немає прав на скасування, заміну чи перенесення.
            </span>
          </div>
        ) : (
          <>
            <div className="field">
              <span className="field__label">Що робимо</span>
              <div className="choice-grid" role="radiogroup" aria-label="Що робимо">
                {ACTIONS.map((item) => {
                  const isAllowed = can(item.permission)
                  return (
                    <button
                      key={item.value}
                      type="button"
                      role="radio"
                      aria-checked={item.value === action}
                      className={
                        item.value === action ? 'choice choice--active' : 'choice'
                      }
                      disabled={!isAllowed}
                      title={isAllowed ? item.hint : 'Немає права для цієї дії'}
                      onClick={() => setAction(item.value)}
                    >
                      <span className="choice__icon">
                        <Icon name={item.icon} size={19} />
                      </span>
                      <span className="choice__body">
                        <span className="choice__label">{item.label}</span>
                        <span className="choice__hint">{item.hint}</span>
                      </span>
                      {!isAllowed ? <Icon name="lock" size={15} /> : null}
                    </button>
                  )
                })}
              </div>
            </div>

            {action === 'MOVE' ? (
              <label className="field" htmlFor="new-date">
                <span className="field__label">Нова дата</span>
                <input
                  id="new-date"
                  className="input"
                  type="date"
                  value={newDate}
                  onChange={(event) => setNewDate(event.target.value)}
                />
                <span className="field__hint">
                  Можна лишити порожньою, якщо змінюється лише пара або аудиторія.
                </span>
              </label>
            ) : null}

            {action !== 'CANCEL' ? (
              <div className="form__grid form__grid--two">
                <label className="field" htmlFor="new-pair">
                  <span className="field__label">Нова пара</span>
                  <select
                    id="new-pair"
                    className="select"
                    value={pairId}
                    onChange={(event) => setPairId(Number(event.target.value))}
                  >
                    <option value={0}>Без змін</option>
                    {times.map((time) => (
                      <option key={time.id} value={time.id}>
                        {time.number} · {time.starts_at.slice(0, 5)}–{time.ends_at.slice(0, 5)}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field" htmlFor="new-room">
                  <span className="field__label">Нова аудиторія</span>
                  <select
                    id="new-room"
                    className="select"
                    value={roomId}
                    onChange={(event) => setRoomId(Number(event.target.value))}
                  >
                    <option value={0}>Без змін</option>
                    {rooms.map((room) => (
                      <option key={room.id} value={room.id}>
                        {room.number} · {room.building_name}
                      </option>
                    ))}
                  </select>
                </label>

                {action === 'REPLACE' ? (
                  <label className="field" htmlFor="new-teacher">
                    <span className="field__label">Викладач на заміні</span>
                    <select
                      id="new-teacher"
                      className="select"
                      value={teacherId}
                      onChange={(event) => setTeacherId(Number(event.target.value))}
                    >
                      <option value={0}>Без змін</option>
                      {teachers.map((teacher) => (
                        <option key={teacher.id} value={teacher.id}>
                          {teacher.short_name}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
              </div>
            ) : null}

            <label className="field" htmlFor="reason">
              <span className="field__label">Причина</span>
              <input
                id="reason"
                className="input"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Напр. «лікарняний», «відрядження», «святковий день»"
              />
              <span className="field__hint">
                Причина зберігається в журналі аудиту й показується студентам.
              </span>
            </label>
          </>
        )}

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
