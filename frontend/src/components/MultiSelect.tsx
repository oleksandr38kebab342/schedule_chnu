import { useMemo, useRef, useState } from 'react'

import { useDismiss } from '../lib/useDismiss'
import { Icon } from './Icon'

export interface MultiOption {
  value: number
  label: string
  hint?: string
}

interface MultiSelectProps {
  label: string
  options: MultiOption[]
  values: number[]
  onChange: (values: number[]) => void
  placeholder?: string
  hint?: string
  searchPlaceholder?: string
}

/**
 * Множинний вибір із пошуком і чипами. Замінює нативний <select multiple>,
 * у якому на телефоні неможливо зрозуміти, що вже обрано.
 */
export function MultiSelect({
  label,
  options,
  values,
  onChange,
  placeholder = 'Обрати…',
  hint,
  searchPlaceholder = 'Пошук…',
}: MultiSelectProps) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const ref = useRef<HTMLDivElement>(null)
  useDismiss(ref, () => setOpen(false), open)

  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase('uk')
    if (!needle) return options
    return options.filter(
      (option) =>
        option.label.toLocaleLowerCase('uk').includes(needle) ||
        option.hint?.toLocaleLowerCase('uk').includes(needle),
    )
  }, [options, query])

  const chosen = options.filter((option) => values.includes(option.value))

  const toggle = (value: number) => {
    onChange(
      values.includes(value) ? values.filter((item) => item !== value) : [...values, value],
    )
  }

  return (
    <div className={open ? 'ms ms--open' : 'ms'} ref={ref}>
      <span className="field__label">{label}</span>

      <button
        type="button"
        className="ms__control"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      >
        {chosen.length === 0 ? (
          <span className="ms__placeholder">{placeholder}</span>
        ) : (
          <span className="ms__chips">
            {chosen.slice(0, 2).map((option) => (
              <span key={option.value} className="ms__chip" title={option.label}>
                {option.label}
              </span>
            ))}
            {chosen.length > 2 ? (
              <span className="ms__chip ms__chip--more">+{chosen.length - 2}</span>
            ) : null}
          </span>
        )}
        <Icon name="chevron-down" size={16} className="ms__chevron" />
      </button>

      {hint ? <span className="field__hint">{hint}</span> : null}

      {open ? (
        <div className="ms__panel">
          <div className="ms__search">
            <Icon name="search" size={16} />
            <input
              type="search"
              className="ms__input"
              value={query}
              placeholder={searchPlaceholder}
              aria-label={`${label}: ${searchPlaceholder}`}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Escape') setOpen(false)
              }}
            />
          </div>

          <div className="ms__list" role="group" aria-label={label}>
            {filtered.length === 0 ? (
              <p className="ms__empty">Нічого не знайдено</p>
            ) : (
              filtered.map((option) => (
                <label key={option.value} className="ms__option">
                  <input
                    type="checkbox"
                    checked={values.includes(option.value)}
                    onChange={() => toggle(option.value)}
                  />
                  <span className="ms__option-text">
                    <span>{option.label}</span>
                    {option.hint ? <span className="ms__hint">{option.hint}</span> : null}
                  </span>
                </label>
              ))
            )}
          </div>

          <div className="ms__foot">
            <span className="ms__count">Обрано: {values.length}</span>
            <button
              type="button"
              className="btn btn--soft btn--sm"
              onClick={() => setOpen(false)}
            >
              Готово
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
