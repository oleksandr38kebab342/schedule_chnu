import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { ComboBox } from './ComboBox'

const options = [
  { value: '1', label: 'КН-321', hint: '3 курс' },
  { value: '2', label: 'ФЗ-121', hint: 'Загальної фізики' },
  { value: '3', label: '121', hint: '1 курс' },
]

function setup(value = '') {
  const onChange = vi.fn()
  render(
    <ComboBox value={value} options={options} onChange={onChange} emptyLabel="Усі групи" ariaLabel="Група" />,
  )
  return onChange
}

describe('ComboBox', () => {
  it('звужує список під час введення й обирає клацанням', () => {
    const onChange = setup()
    fireEvent.click(screen.getByRole('button', { name: /Група/ }))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'фіз' } })

    const items = screen.getAllByRole('option')
    expect(items).toHaveLength(1)
    fireEvent.click(items[0])
    expect(onChange).toHaveBeenCalledWith('2')
    expect(screen.queryByRole('listbox')).toBeNull()
  })

  it('обирає з клавіатури й дозволяє скинути на «усі»', () => {
    const onChange = setup('1')
    expect(screen.getByRole('button', { name: /КН-321/ })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Група/ }))
    const input = screen.getByRole('textbox')
    // Активний — поточне значення (КН-321); вгору — «Усі групи».
    fireEvent.keyDown(input, { key: 'ArrowUp' })
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(onChange).toHaveBeenCalledWith('')
  })

  it('показує повідомлення, коли нічого не знайдено', () => {
    setup()
    fireEvent.click(screen.getByRole('button', { name: /Група/ }))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'zzz' } })
    expect(screen.getByText('Нічого не знайдено')).toBeTruthy()
  })
})
