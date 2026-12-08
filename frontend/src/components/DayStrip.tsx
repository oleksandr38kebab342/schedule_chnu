import { useEffect, useRef } from 'react'

import { DAY_NAMES_SHORT, isoWeekday, parseISODate, todayISO } from '../lib/dates'

interface DayStripProps {
  dates: string[]
  value: string
  onChange: (day: string) => void
  /** Дати без жодної пари показуються приглушено. */
  emptyDates?: ReadonlySet<string>
  /** Кількість пар на день — для тижневого огляду. */
  counts?: Record<string, number>
  today?: string
}

/** Стрічка днів тижня: головна навігація, на телефоні гортається пальцем. */
export function DayStrip({
  dates,
  value,
  onChange,
  emptyDates,
  counts,
  today = todayISO(),
}: DayStripProps) {
  const trackRef = useRef<HTMLDivElement>(null)
  const activeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const track = trackRef.current
    const active = activeRef.current
    if (!track || !active) return
    const target = active.offsetLeft - track.clientWidth / 2 + active.clientWidth / 2
    const smooth = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (typeof track.scrollTo === 'function') {
      track.scrollTo({ left: Math.max(0, target), behavior: smooth ? 'smooth' : 'auto' })
    } else {
      // jsdom у тестах не має scrollTo
      track.scrollLeft = Math.max(0, target)
    }
  }, [value, dates.length])

  return (
    <nav className="dayrail" aria-label="Дні тижня">
      <div className="dayrail__track" ref={trackRef}>
        {dates.map((day) => {
          const classes = ['day']
          if (day === value) classes.push('day--active')
          if (day === today) classes.push('day--today')
          if (emptyDates?.has(day)) classes.push('day--empty')

          const count = counts?.[day]
          const isActive = day === value

          return (
            <button
              key={day}
              ref={isActive ? activeRef : undefined}
              type="button"
              className={classes.join(' ')}
              aria-current={isActive ? 'date' : undefined}
              aria-label={`${DAY_NAMES_SHORT[isoWeekday(day) - 1]} ${parseISODate(day).getDate()}${
                counts && count ? `, пар: ${count}` : ''
              }`}
              onClick={() => onChange(day)}
            >
              <span className="day__name">{DAY_NAMES_SHORT[isoWeekday(day) - 1]}</span>
              <span className="day__num">{parseISODate(day).getDate()}</span>
              {counts ? (
                typeof count === 'number' && count > 0 ? (
                  <span className="day__count" aria-hidden="true">
                    {count}
                  </span>
                ) : (
                  <span className="day__count day__count--none" aria-hidden="true" />
                )
              ) : null}
            </button>
          )
        })}
      </div>
    </nav>
  )
}
