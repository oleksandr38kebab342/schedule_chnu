import { Icon } from './Icon'
import type { IconName } from './Icon'

export interface SegmentedOption<T extends string | number> {
  value: T
  label: string
  title?: string
  icon?: IconName
  /** Повна назва для скрінрідера, якщо на кнопці лише скорочення. */
  ariaLabel?: string
}

interface SegmentedProps<T extends string | number> {
  options: SegmentedOption<T>[]
  value: T
  onChange: (value: T) => void
  ariaLabel: string
  /** Компактний варіант для панелей на телефоні. */
  small?: boolean
  /** Розтягнути на всю ширину контейнера. */
  block?: boolean
  /** Темний акцент активної кнопки — для перемикача тижня. */
  dark?: boolean
}

export function Segmented<T extends string | number>({
  options,
  value,
  onChange,
  ariaLabel,
  small = false,
  block = false,
  dark = false,
}: SegmentedProps<T>) {
  const classes = ['seg']
  if (small) classes.push('seg--sm')
  if (block) classes.push('seg--block')
  if (dark) classes.push('seg--dark')

  return (
    <div className={classes.join(' ')} role="group" aria-label={ariaLabel}>
      {options.map((option) => {
        const active = option.value === value
        return (
          <button
            key={String(option.value)}
            type="button"
            title={option.title}
            aria-label={option.ariaLabel}
            aria-pressed={active}
            className={active ? 'seg__btn seg__btn--active' : 'seg__btn'}
            onClick={() => onChange(option.value)}
          >
            {option.icon ? <Icon name={option.icon} size={16} /> : null}
            <span>{option.label}</span>
          </button>
        )
      })}
    </div>
  )
}
