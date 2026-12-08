import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { DeleteImpact } from '../api/types'
import { DeleteImpactDialog } from './DeleteImpactDialog'

const impact: DeleteImpact = { departments: 2, groups: 5, subgroups: 3, teachers: 4, lessons: 0, role_assignments: 0 }

function renderDialog(overrides: Partial<Parameters<typeof DeleteImpactDialog>[0]> = {}) {
  const props = {
    title: 'Видалити факультет?',
    impact,
    loadError: null,
    busy: false,
    onConfirm: vi.fn(),
    onClose: vi.fn(),
    ...overrides,
  }
  render(<DeleteImpactDialog {...props} />)
  return props
}

describe('підтвердження видалення з наслідками', () => {
  it('перелічує, що буде видалено і відʼєднано', () => {
    renderDialog()

    expect(
      screen.getByText(
        'Буде видалено: 2 кафедр, 5 груп, 3 підгруп; відʼєднано викладачів: 4.',
      ),
    ).toBeInTheDocument()
  })

  it('дозволяє підтвердити, коли занять немає', () => {
    const props = renderDialog()

    const confirm = screen.getByRole('button', { name: 'Видалити' })
    expect(confirm).toBeEnabled()
    fireEvent.click(confirm)
    expect(props.onConfirm).toHaveBeenCalledTimes(1)
  })

  it('блокує видалення, якщо є заняття', () => {
    const props = renderDialog({ impact: { ...impact, lessons: 3 } })

    expect(
      screen.getByText('Видалити неможливо: спершу видаліть або перенесіть 3 занять.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Видалити' })).toBeDisabled()
    expect(props.onConfirm).not.toHaveBeenCalled()
  })

  it('показує помилку завантаження й не дає підтвердити', () => {
    renderDialog({ impact: null, loadError: 'Недостатньо прав' })

    expect(screen.getByRole('alert')).toHaveTextContent('Недостатньо прав')
    expect(screen.getByRole('button', { name: 'Видалити' })).toBeDisabled()
  })

  it('поки наслідки вантажаться, підтвердження недоступне', () => {
    renderDialog({ impact: null })

    expect(screen.getByRole('button', { name: 'Видалити' })).toBeDisabled()
  })

  it('під час видалення показує статус і блокує кнопку', () => {
    renderDialog({ busy: true })

    expect(screen.getByRole('button', { name: 'Видаляємо…' })).toBeDisabled()
  })
})
