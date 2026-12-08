import { useEffect, useMemo, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'

import { adminApi, publicApi } from '../api/endpoints'
import type { GroupOption, SemesterOption } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { ErrorAlert, Notice, Skeletons } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'

interface GroupSection {
  title: string
  groups: GroupOption[]
}

export function ExportPage() {
  const { user, loading: authLoading, can } = useAuth()
  const [groups, setGroups] = useState<GroupOption[]>([])
  const [semesters, setSemesters] = useState<SemesterOption[]>([])
  const [semesterId, setSemesterId] = useState<number | null>(null)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [search, setSearch] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!user) return
    let active = true
    Promise.all([publicApi.groups(), adminApi.semesters()])
      .then(([groupList, semesterList]) => {
        if (!active) return
        setGroups(groupList)
        setSemesters(semesterList)
        setSemesterId(semesterList[semesterList.length - 1]?.id ?? null)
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
  }, [user])

  const visible = useMemo(() => {
    const needle = search.trim().toLowerCase()
    return needle ? groups.filter((group) => group.name.toLowerCase().includes(needle)) : groups
  }, [groups, search])

  const sections = useMemo<GroupSection[]>(() => {
    const byCourse = new Map<string, GroupOption[]>()
    for (const group of visible) {
      const key = group.course ? `${group.course} курс` : 'Без курсу'
      const list = byCourse.get(key) ?? []
      list.push(group)
      byCourse.set(key, list)
    }
    return [...byCourse.entries()]
      .sort(([left], [right]) => left.localeCompare(right, 'uk'))
      .map(([title, list]) => ({
        title,
        groups: [...list].sort((left, right) => left.name.localeCompare(right.name, 'uk')),
      }))
  }, [visible])

  const selectedGroups = useMemo(
    () => groups.filter((group) => selected.has(group.id)),
    [groups, selected],
  )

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

  const canExport = can('schedule.export')

  const toggle = (id: number) => {
    setSelected((previous) => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const download = async () => {
    if (semesterId === null || selected.size === 0) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const blob = await adminApi.exportGroups(semesterId, [...selected])
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `rozklad_${semesterId}.xlsx`
      link.rel = 'noopener'
      // Якір має бути в документі, інакше частина браузерів ігнорує клік,
      // а URL не можна відкликати одразу — завантаження ще не почалося.
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 2000)
      setNotice(`Файл сформовано: ${selected.size} ${selected.size === 1 ? 'група' : 'груп'}`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося сформувати файл')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Layout
      headerRight={
        <span className="head-chip head-chip--user">
          <Icon name="download" size={15} /> Excel · друк
        </span>
      }
    >
      <div className="shell page-head">
        <div>
          <p className="eyebrow">Друк і архіви</p>
          <h1 className="page-head__title">Експорт розкладу</h1>
          <p className="page-head__lead">
            Дворядкова сітка «непарний / парний тиждень», обʼєднані клітинки, Landscape і один
            аркуш на групу — файл готовий до друку.
          </p>
        </div>
        <Link className="btn btn--ghost btn--sm" to="/dispatcher">
          <Icon name="chevron-left" size={16} />
          До керування
        </Link>
      </div>

      {!canExport ? (
        <div className="shell">
          <div className="alert alert--warning" role="status">
            <Icon name="lock" size={18} />
            <span className="alert__text">
              Для експорту потрібне право <code>schedule.export</code>. Попросіть адміністратора
              надати його вашій ролі.
            </span>
          </div>
        </div>
      ) : null}

      {error ? (
        <div className="shell">
          <ErrorAlert message={error} />
        </div>
      ) : null}
      {notice ? (
        <div className="shell">
          <Notice message={notice} onClose={() => setNotice(null)} />
        </div>
      ) : null}

      {loading ? (
        <div className="shell">
          <Skeletons count={2} />
        </div>
      ) : (
        <div className="shell export">
          <div className="export__main">
            <section className="panel">
              <div className="export__filters">
                <label className="field" htmlFor="export-semester">
                  <span className="field__label">Семестр</span>
                  <select
                    id="export-semester"
                    className="select"
                    value={semesterId ?? ''}
                    onChange={(event) => setSemesterId(Number(event.target.value))}
                  >
                    {semesters.map((semester) => (
                      <option key={semester.id} value={semester.id}>
                        {semester.name} ({semester.start_date.slice(0, 4)})
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field" htmlFor="export-search">
                  <span className="field__label">Пошук групи</span>
                  <span className="input-wrap">
                    <Icon name="search" size={17} />
                    <input
                      id="export-search"
                      className="input input--icon"
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Напр. КН-3"
                    />
                  </span>
                </label>
              </div>

              <div className="export__tools">
                <button
                  type="button"
                  className="btn btn--soft btn--sm"
                  onClick={() => setSelected(new Set(visible.map((group) => group.id)))}
                  disabled={visible.length === 0}
                >
                  Обрати всі
                </button>
                <button
                  type="button"
                  className="btn btn--ghost btn--sm"
                  onClick={() => setSelected(new Set())}
                  disabled={selected.size === 0}
                >
                  Зняти вибір
                </button>
                <span className="hint">
                  Показано {visible.length} з {groups.length}
                </span>
              </div>

              {sections.length === 0 ? (
                <p className="export__empty">За запитом «{search}» груп не знайдено.</p>
              ) : (
                sections.map((section) => (
                  <div className="group-section" key={section.title}>
                    <p className="group-section__title">{section.title}</p>
                    <ul className="group-list">
                      {section.groups.map((group) => {
                        const checked = selected.has(group.id)
                        return (
                          <li key={group.id}>
                            <label className={checked ? 'group-row group-row--checked' : 'group-row'}>
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => toggle(group.id)}
                              />
                              <span className="group-row__box" aria-hidden="true">
                                {checked ? <Icon name="check" size={15} /> : null}
                              </span>
                              <span className="group-row__text">
                                <span className="group-row__name">{group.name}</span>
                                <span className="group-row__meta">
                                  {[group.department_name, group.faculty_short_name]
                                    .filter(Boolean)
                                    .join(' · ')}
                                </span>
                              </span>
                            </label>
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                ))
              )}
            </section>
          </div>

          <aside className="export__aside">
            <section className="panel panel--sticky">
              <p className="eyebrow">Файл</p>
              <div className="export__count">
                <strong>{selected.size}</strong>
                <span>{selected.size === 1 ? 'групу обрано' : 'груп обрано'}</span>
              </div>

              {selectedGroups.length > 0 ? (
                <ul className="export__chips">
                  {selectedGroups.slice(0, 8).map((group) => (
                    <li key={group.id} className="export__chip">
                      {group.name}
                      <button
                        type="button"
                        aria-label={`Прибрати ${group.name}`}
                        onClick={() => toggle(group.id)}
                      >
                        <Icon name="close" size={13} />
                      </button>
                    </li>
                  ))}
                  {selectedGroups.length > 8 ? (
                    <li className="export__chip export__chip--more">
                      +{selectedGroups.length - 8}
                    </li>
                  ) : null}
                </ul>
              ) : (
                <p className="panel__hint">
                  Позначте групи зі списку — на кожну буде окремий аркуш у книзі Excel.
                </p>
              )}

              <button
                type="button"
                className="btn btn--primary btn--block"
                disabled={busy || selected.size === 0 || semesterId === null || !canExport}
                onClick={download}
              >
                <Icon name={busy ? 'clock' : 'download'} size={18} />
                {busy ? 'Формуємо файл…' : 'Експортувати .xlsx'}
              </button>

              <p className="panel__hint">
                Орієнтація — landscape, по одному аркушу на групу. Файл не зберігається на сервері.
              </p>
            </section>
          </aside>

          <div className="export__bar" aria-hidden={selected.size === 0}>
            <span className="export__bar-text">
              Обрано <strong>{selected.size}</strong>
            </span>
            <button
              type="button"
              className="btn btn--primary"
              disabled={busy || selected.size === 0 || semesterId === null || !canExport}
              onClick={download}
            >
              <Icon name="download" size={18} />
              {busy ? 'Формуємо…' : 'Експорт'}
            </button>
          </div>
        </div>
      )}
    </Layout>
  )
}
