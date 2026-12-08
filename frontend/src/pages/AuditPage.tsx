import { useEffect, useMemo, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'

import { adminApi } from '../api/endpoints'
import type { AuditRecord } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { EmptyState, ErrorAlert, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import type { IconName } from '../components/Icon'
import { Layout } from '../components/Layout'
import { parseISODate, toISODate } from '../lib/dates'

const ACTION_LABELS: Record<string, string> = {
  'schedule.create': 'Створення заняття',
  'schedule.edit': 'Редагування заняття',
  'schedule.delete': 'Видалення заняття',
  'schedule.export': 'Експорт у Excel',
  'schedule.override_conflict': 'Збереження попри конфлікт',
  'schedule.exception.cancel': 'Скасування на дату',
  'schedule.exception.move': 'Перенесення',
  'schedule.exception.replace': 'Заміна',
  'schedule.exception.add': 'Додаткове заняття',
  'schedule.exception.delete': 'Скасовано точкову зміну',
}

const ENTITY_LABELS: Record<string, string> = {
  schedule_entry: 'Заняття',
  schedule: 'Розклад',
}

type Tone = 'info' | 'warning' | 'danger' | 'muted'

function actionMeta(action: string): { label: string; tone: Tone; icon: IconName } {
  const label = ACTION_LABELS[action] ?? action

  if (action.includes('delete')) return { label, tone: 'danger', icon: 'trash' }
  if (action.includes('override')) return { label, tone: 'danger', icon: 'shield' }
  if (action.includes('export')) return { label, tone: 'muted', icon: 'download' }
  if (action.includes('exception')) return { label, tone: 'warning', icon: 'swap' }
  if (action.includes('create')) return { label, tone: 'info', icon: 'plus' }
  return { label, tone: 'info', icon: 'edit' }
}

function formatMoment(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleTimeString('uk-UA', { hour: '2-digit', minute: '2-digit' })
}

function dayKey(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : toISODate(date)
}

function formatDay(value: string): string {
  const date = value.includes('T') ? new Date(value) : parseISODate(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString('uk-UA', { day: 'numeric', month: 'long', year: 'numeric' })
}

function eventsLabel(count: number): string {
  const last = count % 10
  const lastTwo = count % 100
  if (last === 1 && lastTwo !== 11) return `${count} подія`
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return `${count} події`
  return `${count} подій`
}

const FILTERS = [
  { value: 'all', label: 'Усі події' },
  { value: 'create', label: 'Створення' },
  { value: 'edit', label: 'Редагування' },
  { value: 'delete', label: 'Видалення' },
  { value: 'exception', label: 'Зміни на дату' },
  { value: 'export', label: 'Експорт' },
]

function matchesFilter(record: AuditRecord, filter: string): boolean {
  if (filter === 'all') return true
  if (filter === 'exception') return record.action.includes('exception')
  if (filter === 'edit') {
    return record.action === 'schedule.edit' || record.action === 'schedule.override_conflict'
  }
  return record.action.includes(filter)
}

export function AuditPage() {
  const { user, loading: authLoading, can } = useAuth()
  const [records, setRecords] = useState<AuditRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [reloadToken, setReloadToken] = useState(0)

  const allowed = can('audit.view')

  useEffect(() => {
    if (!user || !allowed) {
      setLoading(false)
      return
    }
    let active = true
    setLoading(true)
    adminApi
      .audit(200)
      .then((loaded) => {
        if (active) setRecords(loaded)
      })
      .catch((cause: Error) => {
        if (active) setError(cause.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [user, allowed, reloadToken])

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase()
    return records.filter((record) => {
      if (!matchesFilter(record, filter)) return false
      if (!needle) return true
      const meta = actionMeta(record.action)
      const haystack = [
        record.user_email ?? '',
        meta.label,
        record.entity_type,
        record.reason ?? '',
      ]
        .join(' ')
        .toLowerCase()
      return haystack.includes(needle)
    })
  }, [records, filter, search])

  const groups = useMemo(() => {
    const byDay = new Map<string, AuditRecord[]>()
    for (const record of filtered) {
      const key = dayKey(record.created_at)
      const list = byDay.get(key) ?? []
      list.push(record)
      byDay.set(key, list)
    }
    return [...byDay.entries()]
  }, [filtered])

  if (authLoading) {
    return (
      <Layout>
        <div className="shell">
          <Skeletons />
        </div>
      </Layout>
    )
  }
  if (!user) return <Navigate to="/login" replace />

  return (
    <Layout
      headerRight={
        <span className="head-chip head-chip--user">
          <Icon name="shield" size={15} /> Журнал дій
        </span>
      }
    >
      <div className="shell page-head">
        <div>
          <p className="eyebrow">Прозорість змін</p>
          <h1 className="page-head__title">Журнал дій</h1>
          <p className="page-head__lead">
            Хто, коли і що змінив у розкладі — разом із причиною та обʼєктом зміни.
          </p>
        </div>
        <div className="page-head__actions">
          <button
            type="button"
            className="btn btn--soft btn--sm"
            onClick={() => setReloadToken((value) => value + 1)}
            disabled={!allowed}
          >
            <Icon name="clock" size={16} />
            Оновити
          </button>
          <Link className="btn btn--ghost btn--sm" to="/dispatcher">
            <Icon name="chevron-left" size={16} />
            До керування
          </Link>
        </div>
      </div>

      {!allowed ? (
        <div className="shell">
          <div className="alert alert--warning" role="status">
            <Icon name="lock" size={18} />
            <span className="alert__text">
              Для перегляду журналу потрібне право <code>audit.view</code>.
            </span>
          </div>
        </div>
      ) : null}

      {error ? (
        <div className="shell">
          <ErrorAlert message={error} onRetry={() => setReloadToken((value) => value + 1)} />
        </div>
      ) : null}

      {allowed ? (
        <div className="shell audit">
          <div className="audit__filters">
            <div className="chipbar" role="group" aria-label="Фільтр подій">
              {FILTERS.map((item) => (
                <button
                  key={item.value}
                  type="button"
                  className={item.value === filter ? 'chipbtn chipbtn--active' : 'chipbtn'}
                  aria-pressed={item.value === filter}
                  onClick={() => setFilter(item.value)}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <label className="input-wrap audit__search" htmlFor="audit-search">
              <Icon name="search" size={17} />
              <input
                id="audit-search"
                className="input input--icon"
                type="search"
                value={search}
                placeholder="Пошук: email, причина, дія…"
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>
          </div>

          {loading ? (
            <Skeletons count={4} />
          ) : filtered.length === 0 ? (
            <EmptyState
              title="Записів немає"
              description={
                records.length === 0
                  ? 'Щойно хтось змінить розклад, подія зʼявиться тут.'
                  : 'За таким фільтром нічого не знайдено — спробуйте змінити запит.'
              }
              icon="shield"
            />
          ) : (
            <div className="audit__timeline">
              {groups.map(([day, items]) => (
                <section className="audit-day" key={day}>
                  <div className="audit-day__head">
                    <span className="audit-day__date">{formatDay(day)}</span>
                    <span className="audit-day__count">{eventsLabel(items.length)}</span>
                  </div>

                  <ol className="event-list">
                    {items.map((record) => {
                      const meta = actionMeta(record.action)
                      return (
                        <li key={record.id} className={`event event--${meta.tone}`}>
                          <span className="event__icon" aria-hidden="true">
                            <Icon name={meta.icon} size={17} />
                          </span>
                          <div className="event__body">
                            <div className="event__top">
                              <span className="event__action">{meta.label}</span>
                              <time className="event__time" dateTime={record.created_at}>
                                {formatMoment(record.created_at)}
                              </time>
                            </div>
                            <p className="event__who">{record.user_email ?? 'Система'}</p>
                            <p className="event__entity">
                              {ENTITY_LABELS[record.entity_type] ?? record.entity_type}
                              {record.entity_id !== null ? ` №${record.entity_id}` : ''}
                            </p>
                            {record.reason ? (
                              <p className="event__reason">
                                <Icon name="info" size={14} />
                                {record.reason}
                              </p>
                            ) : null}
                          </div>
                        </li>
                      )
                    })}
                  </ol>
                </section>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </Layout>
  )
}
