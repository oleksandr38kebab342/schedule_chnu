import { useId } from 'react'

import { parseISODate, toISODate } from '../lib/dates'

const MONTHS = [
  'Січень',
  'Лютий',
  'Березень',
  'Квітень',
  'Травень',
  'Червень',
  'Липень',
  'Серпень',
  'Вересень',
  'Жовтень',
  'Листопад',
  'Грудень',
]

interface DateSelectProps {
  value: string
  onChange: (value: string) => void
  idPrefix?: string
}

/**
 * Дата трьома зрозумілими списками (день / місяць / рік) замість
 * маленького нативного календаря, який випадає поверх діалогу й частини
 * полів. Працює мишкою, клавіатурою й на телефоні.
 */
export function DateSelect({ value, onChange, idPrefix }: DateSelectProps) {
  const generatedId = useId()
  const prefix = idPrefix ?? generatedId
  const date = parseISODate(value)
  const year = date.getFullYear()
  const month = date.getMonth() + 1
  const day = date.getDate()
  const daysInMonth = new Date(year, month, 0).getDate()
  const currentYear = new Date().getFullYear()
  const yearOptions = Array.from({ length: 12 }, (_, index) => currentYear - 3 + index)
  if (!yearOptions.includes(year)) yearOptions.push(year)
  yearOptions.sort((left, right) => left - right)

  const emit = (nextDay: number, nextMonth: number, nextYear: number) => {
    const maxDay = new Date(nextYear, nextMonth, 0).getDate()
    const safeDay = Math.min(nextDay, maxDay)
    onChange(toISODate(new Date(nextYear, nextMonth - 1, safeDay)))
  }

  return (
    <div className="date-select">
      <select
        id={`${prefix}-day`}
        className="select date-select__part"
        aria-label="День"
        value={Math.min(day, daysInMonth)}
        onChange={(event) => emit(Number(event.target.value), month, year)}
      >
        {Array.from({ length: daysInMonth }, (_, index) => index + 1).map((item) => (
          <option key={item} value={item}>
            {item}
          </option>
        ))}
      </select>
      <select
        id={`${prefix}-month`}
        className="select date-select__part"
        aria-label="Місяць"
        value={month}
        onChange={(event) => emit(day, Number(event.target.value), year)}
      >
        {MONTHS.map((name, index) => (
          <option key={name} value={index + 1}>
            {name}
          </option>
        ))}
      </select>
      <select
        id={`${prefix}-year`}
        className="select date-select__part"
        aria-label="Рік"
        value={year}
        onChange={(event) => emit(day, month, Number(event.target.value))}
      >
        {yearOptions.map((item) => (
          <option key={item} value={item}>
            {item}
          </option>
        ))}
      </select>
    </div>
  )
}
