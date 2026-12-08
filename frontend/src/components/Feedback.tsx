import { useEffect } from 'react'
import type { ReactNode } from 'react'

import { Icon } from './Icon'
import type { IconName } from './Icon'

export function Skeletons({ count = 3 }: { count?: number }) {
  return (
    <div className="stack" aria-busy="true" aria-live="polite">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="skeleton" />
      ))}
    </div>
  )
}

interface EmptyStateProps {
  title: string
  description?: ReactNode
  icon?: IconName
  action?: ReactNode
}

export function EmptyState({ title, description, icon = 'calendar', action }: EmptyStateProps) {
  return (
    <div className="empty">
      <span className="empty__icon" aria-hidden="true">
        <Icon name={icon} size={26} />
      </span>
      <p className="empty__title">{title}</p>
      {description ? <p className="empty__text">{description}</p> : null}
      {action ? <div className="empty__action">{action}</div> : null}
    </div>
  )
}

interface ErrorAlertProps {
  message: string
  onRetry?: () => void
}

export function ErrorAlert({ message, onRetry }: ErrorAlertProps) {
  return (
    <div className="alert alert--danger" role="alert">
      <Icon name="alert" size={18} />
      <span className="alert__text">{message}</span>
      {onRetry ? (
        <button type="button" className="btn btn--sm btn--quiet" onClick={onRetry}>
          Спробувати ще раз
        </button>
      ) : null}
    </div>
  )
}

interface NoticeProps {
  message: string
  tone?: 'success' | 'info'
  onClose: () => void
  /** Час до автоматичного зникнення; 0 — не ховати. */
  timeout?: number
}

export function Notice({ message, tone = 'success', onClose, timeout = 5000 }: NoticeProps) {
  useEffect(() => {
    if (timeout === 0) return
    const timer = window.setTimeout(onClose, timeout)
    return () => window.clearTimeout(timer)
  }, [message, onClose, timeout])

  return (
    <div
      className={tone === 'success' ? 'notice notice--success' : 'notice notice--info'}
      role="status"
      aria-live="polite"
    >
      <Icon name={tone === 'success' ? 'check' : 'info'} size={18} />
      <span className="notice__text">{message}</span>
      <button type="button" className="iconbtn iconbtn--sm" aria-label="Закрити" onClick={onClose}>
        <Icon name="close" size={16} />
      </button>
    </div>
  )
}
