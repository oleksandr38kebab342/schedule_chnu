import type { DayView } from '../api/types'
import { DAY_NAMES, DAY_NAMES_SHORT, formatDayMonth, formatShortDate, formatTime, todayISO } from '../lib/dates'
import { audienceLabel, roomLabel, statusBadge, teacherLabel, typeStyle } from '../lib/lessons'
import { Icon } from './Icon'

interface WeekGridProps {
  days: DayView[]
  today?: string
  onPickDay?: (day: string) => void
}

/** 1 пара, 2 пари, 5 пар — українське відмінювання після числа. */
function pairsLabel(count: number): string {
  const last = count % 10
  const lastTwo = count % 100
  if (last === 1 && lastTwo !== 11) return `${count} пара`
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return `${count} пари`
  return `${count} пар`
}

/** Тиждень колонками по днях: на телефоні колонки стають секціями. */
export function WeekGrid({ days, today = todayISO(), onPickDay }: WeekGridProps) {
  return (
    <div className="week">
      {days.map((day) => {
        const weekday = DAY_NAMES_SHORT[day.day_of_week - 1]
        const count = day.lessons.length

        return (
          <section
            key={day.day}
            className={day.day === today ? 'weekday weekday--today' : 'weekday'}
            aria-label={`${DAY_NAMES[day.day_of_week - 1]}, ${formatDayMonth(day.day)}`}
          >
            <div className="weekday__head">
              {onPickDay ? (
                <button
                  type="button"
                  className="weekday__link"
                  aria-label={`Відкрити ${DAY_NAMES[day.day_of_week - 1]}, ${formatDayMonth(day.day)}`}
                  onClick={() => onPickDay(day.day)}
                >
                  <span className="weekday__name">{weekday}</span>
                  <span className="weekday__date">{formatShortDate(day.day)}</span>
                </button>
              ) : (
                <span className="weekday__name">
                  {weekday} <span className="weekday__date">{formatShortDate(day.day)}</span>
                </span>
              )}
              <span className="weekday__count">
                {count > 0 ? pairsLabel(count) : '—'}
              </span>
            </div>

            <div className="weekday__body">
              {!day.is_working ? (
                <p className="weekday__empty">{day.closed_reason ?? 'Занять немає'}</p>
              ) : count === 0 ? (
                <p className="weekday__empty">
                  <Icon name="clock" size={15} /> Пар немає
                </p>
              ) : (
                day.lessons.map((lesson, index) => {
                  const badge = statusBadge(lesson)
                  const audience = audienceLabel(lesson)
                  const classes = ['slot']
                  if (lesson.status === 'CANCELLED' || lesson.status === 'MOVED_OUT') {
                    classes.push('slot--cancelled')
                  }
                  return (
                    <article
                      key={`${lesson.entry_id}-${lesson.exception_id ?? 'base'}-${index}`}
                      className={classes.join(' ')}
                      style={typeStyle(lesson.lesson_type_code)}
                    >
                      <span className="slot__time">
                        {lesson.pair_number} · {formatTime(lesson.starts_at)}–
                        {formatTime(lesson.ends_at)}
                      </span>
                      <span className="slot__subject">
                        {lesson.subject_short ?? lesson.subject_name}
                      </span>
                      <span className="slot__meta">
                        {[
                          lesson.lesson_type_short ?? lesson.lesson_type_name,
                          roomLabel(lesson),
                          teacherLabel(lesson),
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </span>
                      {audience ? <span className="slot__audience">{audience}</span> : null}
                      {badge ? (
                        <span className={`badge badge--${badge.tone} slot__badge`}>
                          {badge.label}
                        </span>
                      ) : null}
                    </article>
                  )
                })
              )}
            </div>
          </section>
        )
      })}
    </div>
  )
}
