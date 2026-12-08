import { useEffect, useId, useMemo, useRef, useState } from 'react'

import { Icon } from './Icon'

export interface ComboOption {
  value: string
  label: string
  /** Додатковий текст під назвою; по ньому теж шукаємо. */
  hint?: string
}

interface ComboBoxProps {
  id?: string
  value: string
  options: ComboOption[]
  onChange: (value: string) => void
  /** Підпис порожнього значення («Усі групи»); його можна обрати, щоб скинути фільтр. */
  emptyLabel: string
  searchPlaceholder?: string
  ariaLabel?: string
}

/**
 * Випадаючий список із пошуком під полем: виглядає як select, але при відкритті
 * дає друкувати й одразу звужує варіанти. Для довгих довідників (групи,
 * викладачі, аудиторії), де гортати нативний select незручно.
 */
export function ComboBox({
  id,
  value,
  options,
  onChange,
  emptyLabel,
  searchPlaceholder = 'Пошук…',
  ariaLabel,
}: ComboBoxProps) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const rootRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const listId = useId()

  const all = useMemo<ComboOption[]>(
    () => [{ value: '', label: emptyLabel }, ...options],
    [emptyLabel, options],
  )

  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase('uk')
    if (!needle) return all
    return options.filter(
      (option) =>
        option.label.toLocaleLowerCase('uk').includes(needle) ||
        option.hint?.toLocaleLowerCase('uk').includes(needle),
    )
  }, [all, options, query])

  const current = all.find((option) => option.value === value)

  const openList = () => {
    setQuery('')
    const index = all.findIndex((option) => option.value === value)
    setActive(index >= 0 ? index : 0)
    setOpen(true)
  }

  const close = (refocus = true) => {
    setOpen(false)
    if (refocus) triggerRef.current?.focus()
  }

  const choose = (next: string) => {
    onChange(next)
    close()
  }

  useEffect(() => {
    if (!open) return
    inputRef.current?.focus()
    const onPointerDown = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    return () => document.removeEventListener('mousedown', onPointerDown)
  }, [open])

  useEffect(() => {
    if (!open) return
    listRef.current
      ?.querySelector<HTMLElement>('[data-active="true"]')
      ?.scrollIntoView?.({ block: 'nearest' })
  }, [active, open, filtered.length])

  const onInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive((index) => Math.min(index + 1, filtered.length - 1))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((index) => Math.max(index - 1, 0))
    } else if (event.key === 'Enter') {
      event.preventDefault()
      const option = filtered[active]
      if (option) choose(option.value)
    } else if (event.key === 'Escape') {
      event.preventDefault()
      close()
    } else if (event.key === 'Tab') {
      close(false)
    }
  }

  return (
    <div className="combo" ref={rootRef}>
      <button
        ref={triggerRef}
        id={id}
        type="button"
        className={value ? 'combo__trigger combo__trigger--set' : 'combo__trigger'}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={ariaLabel ? `${ariaLabel}: ${current?.label ?? emptyLabel}` : undefined}
        onClick={() => (open ? close() : openList())}
        onKeyDown={(event) => {
          if (!open && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
            event.preventDefault()
            openList()
          }
        }}
      >
        <span className="combo__value">{current?.label ?? emptyLabel}</span>
        <Icon name="chevron-down" size={16} className="combo__chevron" />
      </button>

      {open ? (
        <div className="combo__pop">
          <div className="combo__search">
            <Icon name="search" size={16} />
            <input
              ref={inputRef}
              type="text"
              className="combo__input"
              value={query}
              placeholder={searchPlaceholder}
              aria-label={searchPlaceholder}
              aria-controls={listId}
              aria-autocomplete="list"
              onChange={(event) => {
                setQuery(event.target.value)
                setActive(0)
              }}
              onKeyDown={onInputKeyDown}
            />
          </div>
          <ul className="combo__list" role="listbox" id={listId} ref={listRef}>
            {filtered.length === 0 ? (
              <li className="combo__empty">Нічого не знайдено</li>
            ) : (
              filtered.map((option, index) => {
                const selected = option.value === value
                return (
                  <li
                    key={option.value || '__all'}
                    role="option"
                    aria-selected={selected}
                    data-active={index === active}
                    className={selected ? 'combo__item combo__item--selected' : 'combo__item'}
                    onMouseEnter={() => setActive(index)}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => choose(option.value)}
                  >
                    <span className="combo__text">
                      <span className="combo__label">{option.label}</span>
                      {option.hint ? <span className="combo__hint">{option.hint}</span> : null}
                    </span>
                    {selected ? <Icon name="check" size={16} /> : null}
                  </li>
                )
              })
            )}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
