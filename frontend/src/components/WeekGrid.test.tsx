import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { DayView, LessonView } from '../api/types'
import { WeekGrid } from './WeekGrid'

function lesson(index: number): LessonView {
  return {
    entry_id: index,
    exception_id: null,
    pair_number: index,
    pair_label: null,
    starts_at: '08:30:00',
    ends_at: '10:05:00',
    day_of_week: 1,
    week_parity: 'BOTH',
    subject_name: `Дисципліна ${index}`,
    subject_short: `Дисц. ${index}`,
    lesson_type_code: 'LEC',
    lesson_type_name: 'Лекція',
    lesson_type_short: 'Лк',
    teachers: [],
    rooms: [],
    groups: ['КН-321'],
    subgroups: [],
    streams: [],
    note: null,
    status: 'NORMAL',
    change_reason: null,
    moved_to: null,
    moved_from: null,
  }
}

const day: DayView = {
  day: '2026-11-09',
  day_of_week: 1,
  semester_id: 1,
  semester_name: 'I семестр',
  week_number: 8,
  parity: 'ODD',
  is_working: true,
  closed_reason: null,
  lessons: [lesson(1), lesson(2), lesson(3)],
}

describe('тижнева сітка', () => {
  it('підписує кількість пар українською і відкриває день', () => {
    render(<WeekGrid days={[day]} today="2026-11-09" />)

    expect(screen.getByText('3 пари')).toBeInTheDocument()
    expect(screen.getByText('Дисц. 1')).toBeInTheDocument()
    expect(screen.getByText('1 · 08:30–10:05')).toBeInTheDocument()
  })
})
