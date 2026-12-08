import { useRef, useState } from 'react'

import { useDismiss } from '../lib/useDismiss'
import { Icon } from './Icon'
import type { IconName } from './Icon'

export interface MenuItem {
  label: string
  icon?: IconName
  onSelect: () => void
  tone?: 'danger'
  disabled?: boolean
  description?: string
}

interface MenuProps {
  label: string
  items: MenuItem[]
  icon?: IconName
  align?: 'start' | 'end'
  ariaLabel?: string
}

/** Невелике випадаюче меню для другорядних дій над карткою. */
export function Menu({ label, items, icon = 'more', align = 'end', ariaLabel }: MenuProps) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useDismiss(ref, () => setOpen(false), open)

  return (
    <div className="menu" ref={ref}>
      <button
        type="button"
        className="btn btn--ghost btn--sm menu__trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={ariaLabel ?? label}
        onClick={() => setOpen((current) => !current)}
      >
        <Icon name={icon} size={18} />
        <span className="menu__label">{label}</span>
      </button>

      {open ? (
        <div
          className="menu__backdrop"
          aria-hidden="true"
          onClick={() => setOpen(false)}
        />
      ) : null}

      {open ? (
        <div className={align === 'end' ? 'menu__panel menu__panel--end' : 'menu__panel'} role="menu">
          {items.map((item) => (
            <button
              key={item.label}
              type="button"
              role="menuitem"
              className={
                item.tone === 'danger' ? 'menu__item menu__item--danger' : 'menu__item'
              }
              disabled={item.disabled}
              onClick={() => {
                setOpen(false)
                item.onSelect()
              }}
            >
              {item.icon ? <Icon name={item.icon} size={18} /> : null}
              <span className="menu__item-text">
                <span>{item.label}</span>
                {item.description ? (
                  <span className="menu__item-desc">{item.description}</span>
                ) : null}
              </span>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  )
}
