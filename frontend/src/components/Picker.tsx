import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { Icon } from './Icon'
import type { IconName } from './Icon'

export interface PickerOption {
  value: string
  label: string
  hint?: string
}

export interface PickerTab {
  value: string
  label: string
}

interface PickerProps {
  caption: string
  valueLabel: string
  options: PickerOption[]
  value: string
  onChange: (value: string) => void
  icon?: IconName
  tabs?: PickerTab[]
  tab?: string
  onTabChange?: (tab: string) => void
  footer?: ReactNode
  searchPlaceholder?: string
  emptyText?: string
  ariaLabel?: string
}

/**
 * Вибір одного значення з пошуком: командний список на десктопі й нижня
 * панель на телефоні. Замінює довгий нативний select, у якому неможливо
 * знайти групу, якщо їх сотні.
 */
export function Picker({
  caption,
  valueLabel,
  options,
  value,
  onChange,
  icon = 'layers',
  tabs,
  tab,
  onTabChange,
  footer,
  searchPlaceholder = 'Почніть вводити назву…',
  emptyText = 'Нічого не знайдено',
  ariaLabel,
}: PickerProps) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLUListElement>(null)

  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase('uk')
    if (!needle) return options
    return options.filter(
      (option) =>
        option.label.toLocaleLowerCase('uk').includes(needle) ||
        option.hint?.toLocaleLowerCase('uk').includes(needle),
    )
  }, [options, query])

  const openPicker = () => {
    setQuery('')
    const index = options.findIndex((option) => option.value === value)
    setActive(index >= 0 ? index : 0)
    setOpen(true)
  }

  const close = () => {
    setOpen(false)
    triggerRef.current?.focus()
  }

  const choose = (next: string) => {
    onChange(next)
    close()
  }

  useEffect(() => {
    if (!open) return
    inputRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
    // close замикає лише setOpen: перезапускати ефект на кожен рендер не потрібно
  }, [open])

  useEffect(() => {
    if (!open) return
    const node = listRef.current?.querySelector<HTMLElement>('[data-active="true"]')
    node?.scrollIntoView({ block: 'nearest' })
  }, [active, open, filtered.length])

  const onInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive((current) => Math.min(current + 1, filtered.length - 1))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((current) => Math.max(current - 1, 0))
    } else if (event.key === 'Enter') {
      event.preventDefault()
      const option = filtered[active]
      if (option) choose(option.value)
    }
  }

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="target"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={ariaLabel ?? `${caption}: ${valueLabel}`}
        onClick={openPicker}
      >
        <span className="target__icon" aria-hidden="true">
          <Icon name={icon} size={19} />
        </span>
        <span className="target__text">
          <span className="target__caption">{caption}</span>
          <span className="target__value">{valueLabel}</span>
        </span>
        <Icon name="chevron-down" size={17} className="target__chevron" />
      </button>

      {open
        ? createPortal(
            <div
              className="palette"
              role="presentation"
              onMouseDown={(event) => {
                if (event.target === event.currentTarget) close()
              }}
            >
              <div className="palette__box" role="dialog" aria-modal="true" aria-label={caption}>
                <div className="palette__top">
                  <span className="palette__caption">{caption}</span>
                  <button
                    type="button"
                    className="iconbtn"
                    aria-label="Закрити вибір"
                    onClick={close}
                  >
                    <Icon name="close" />
                  </button>
                </div>

                {tabs && tab !== undefined ? (
                  <div className="seg seg--block" role="group" aria-label="Що шукаємо">
                    {tabs.map((item) => (
                      <button
                        key={item.value}
                        type="button"
                        aria-pressed={item.value === tab}
                        className={
                          item.value === tab ? 'seg__btn seg__btn--active' : 'seg__btn'
                        }
                        onClick={() => {
                          onTabChange?.(item.value)
                          setQuery('')
                          setActive(0)
                          inputRef.current?.focus()
                        }}
                      >
                        {item.label}
                      </button>
                    ))}
                  </div>
                ) : null}

                <div className="palette__search">
                  <Icon name="search" size={18} />
                  <input
                    ref={inputRef}
                    type="search"
                    className="palette__input"
                    value={query}
                    placeholder={searchPlaceholder}
                    aria-label={searchPlaceholder}
                    onChange={(event) => {
                      setQuery(event.target.value)
                      setActive(0)
                    }}
                    onKeyDown={onInputKeyDown}
                  />
                  <kbd className="palette__hint">Esc</kbd>
                </div>

                <ul className="optionlist" role="listbox" aria-label={caption} ref={listRef}>
                  {filtered.length === 0 ? (
                    <li className="optionlist__empty">{emptyText}</li>
                  ) : (
                    filtered.map((option, index) => {
                      const selected = option.value === value
                      return (
                        <li key={option.value}>
                          <button
                            type="button"
                            role="option"
                            aria-selected={selected}
                            data-active={index === active}
                            className={
                              selected
                                ? 'optionlist__item optionlist__item--selected'
                                : 'optionlist__item'
                            }
                            onMouseEnter={() => setActive(index)}
                            onClick={() => choose(option.value)}
                          >
                            <span className="optionlist__text">
                              <span className="optionlist__label">{option.label}</span>
                              {option.hint ? (
                                <span className="optionlist__hint">{option.hint}</span>
                              ) : null}
                            </span>
                            {selected ? <Icon name="check" size={18} /> : null}
                          </button>
                        </li>
                      )
                    })
                  )}
                </ul>

                {footer ? <div className="palette__footer">{footer}</div> : null}
              </div>
            </div>,
            document.body,
          )
        : null}
    </>
  )
}
