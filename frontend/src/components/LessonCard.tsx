import { useId } from 'react'
import type { ReactNode } from 'react'

import type { LessonView } from '../api/types'
import { formatDayMonth, formatTime, isHappeningNow, minutesOfDay } from '../lib/dates'
import { useNow } from '../lib/useNow'
import {
  audienceLabel,
  placeLabel,
  roomLabel,
  statusBadge,
  statusNote,
  teacherLabel,
  typeStyle,
} from '../lib/lessons'
import { Icon } from './Icon'

interface LessonCardProps {
  lesson: LessonView
  /** Дата, на яку показано пару: потрібна, щоб визначити «зараз іде». */
  day: string
  now?: Date
  /** Дії диспетчера (редагувати, скасувати) — у публічному перегляді порожньо. */
  actions?: ReactNode
}

function minutesLeft(now: Date, endsAt: string): number {
  return Math.max(0, minutesOfDay(endsAt) - (now.getHours() * 60 + now.getMinutes()))
}

export function LessonCard({ lesson, day, now, actions }: LessonCardProps) {
  const liveNow = useNow()
  const current = now ?? liveNow
  const headingId = useId()

  const live =
    lesson.status !== 'CANCELLED' &&
    lesson.status !== 'MOVED_OUT' &&
    isHappeningNow(day, lesson.starts_at, lesson.ends_at, current)

  const badge = statusBadge(lesson)
  const note = statusNote(lesson, formatDayMonth)
  const audience = audienceLabel(lesson)
  const room = roomLabel(lesson)
  const place = placeLabel(lesson)
  const teachers = teacherLabel(lesson)
  const substitute = lesson.teachers.some((teacher) => teacher.is_substitute)
  const building = lesson.rooms.length > 0 ? lesson.rooms[0].building_name : null
  const left = live ? minutesLeft(current, lesson.ends_at) : 0

  const classes = ['lesson']
  if (live) classes.push('lesson--now')
  if (lesson.status === 'CANCELLED' || lesson.status === 'MOVED_OUT') {
    classes.push('lesson--cancelled')
  }

  return (
    <article
      className={classes.join(' ')}
      style={typeStyle(lesson.lesson_type_code)}
      aria-labelledby={headingId}
      data-status={lesson.status}
    >
      <div className="lesson__rail">
        <span className="lesson__no">{lesson.pair_number}</span>
        <span className="lesson__pair">пара</span>
      </div>

      <div className="lesson__body">
        <div className="lesson__top">
          <span className="lesson__time">
            {formatTime(lesson.starts_at)} – {formatTime(lesson.ends_at)}
          </span>
          <span className="type-chip">
            <span className="type-chip__dot" aria-hidden="true" />
            {lesson.lesson_type_name}
          </span>

          {live ? (
            <>
              <span className="badge badge--live">
                <span className="badge__pulse" aria-hidden="true" />
                Зараз іде
              </span>
              {left > 0 ? <span className="lesson__left">ще {left} хв</span> : null}
            </>
          ) : null}

          {badge ? (
            <span className={`badge badge--${badge.tone}`}>{badge.label}</span>
          ) : null}
        </div>

        <h3 className="lesson__subject" id={headingId}>
          {lesson.subject_name}
        </h3>

        <div className="lesson__facts">
          {teachers ? (
            <span className="fact">
              <Icon name="user" size={16} />
              {substitute ? <span className="lesson__sub">заміна:</span> : null}
              <span>{teachers}</span>
            </span>
          ) : null}

          {room ? (
            <span className="fact fact--room">
              <Icon name="pin" size={16} />
              <span className="fact__text">
                {room}
                {building ? `, ${building}` : ''}
                {place ? <span className="fact__sub">{place}</span> : null}
              </span>
            </span>
          ) : (
            <span className="fact fact--muted">
              <Icon name="pin" size={16} />
              Аудиторію не вказано
            </span>
          )}

          {audience ? (
            <span
              className={
                lesson.subgroups.length > 0
                  ? 'badge badge--warning'
                  : 'badge badge--muted'
              }
            >
              {audience}
            </span>
          ) : null}
        </div>

        {note ? <p className="lesson__note">{note}</p> : null}
        {lesson.note ? <p className="lesson__note">{lesson.note}</p> : null}

        {actions ? <div className="lesson__actions">{actions}</div> : null}
      </div>
    </article>
  )
}
