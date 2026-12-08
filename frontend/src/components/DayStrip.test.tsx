import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { DayStrip } from './DayStrip'

describe('стрічка днів', () => {
  it('показує кількість пар і повну назву для скрінрідера', () => {
    render(
      <DayStrip
        dates={['2026-11-09', '2026-11-10']}
        value="2026-11-09"
        counts={{ '2026-11-09': 3 }}
        onChange={() => {}}
        today="2026-11-10"
      />,
    )

    const monday = screen.getByRole('button', { name: 'Пн 9, пар: 3' })
    expect(monday).toHaveAttribute('aria-current', 'date')
    expect(within(monday).getByText('3')).toBeInTheDocument()

    const tuesday = screen.getByRole('button', { name: 'Вт 10' })
    expect(tuesday).not.toHaveAttribute('aria-current')
    expect(within(tuesday).queryByText('0')).toBeNull()
  })
})
