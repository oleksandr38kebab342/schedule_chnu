import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'

import { useAuth } from '../auth/AuthContext'
import { useDismiss } from '../lib/useDismiss'
import { useTheme } from '../lib/useTheme'
import { Icon } from './Icon'

interface LayoutProps {
  children: ReactNode
  /** Компактний контекст сторінки в шапці: дата, тиждень, користувач. */
  headerRight?: ReactNode
  /** Панель керування, прикріплена під шапкою. */
  toolbar?: ReactNode
}

function initials(fullName: string): string {
  const parts = fullName.trim().split(/\s+/)
  if (parts.length === 0) return '—'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[1][0]}`.toUpperCase()
}

/** Куди вести «Керування», якщо в людини немає прав на редактор розкладу. */
function managementHome(can: (permission: string) => boolean): string {
  if (can('schedule.edit') || can('schedule.create')) return '/dispatcher'
  if (can('teacher.manage') || can('room.manage')) return '/data'
  if (can('group.manage')) return '/groups'
  if (can('department.manage')) return '/departments'
  if (can('users.manage')) return '/users'
  if (can('calendar.manage')) return '/semester'
  return '/'
}

function UserMenu({ fullName, email, onLogout }: { fullName: string; email: string; onLogout: () => void }) {
  const { can } = useAuth()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useDismiss(ref, () => setOpen(false), open)

  const close = () => setOpen(false)
  const canManage =
    can('schedule.edit') ||
    can('schedule.create') ||
    can('teacher.manage') ||
    can('group.manage') ||
    can('department.manage') ||
    can('users.manage') ||
    can('calendar.manage') ||
    can('room.manage')

  return (
    <div className="user" ref={ref}>
      <button
        type="button"
        className="user__trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Обліковий запис: ${fullName}`}
        onClick={() => setOpen((current) => !current)}
      >
        <span className="avatar" aria-hidden="true">
          {initials(fullName)}
        </span>
        <span className="user__name">{fullName}</span>
        <Icon name="chevron-down" size={15} />
      </button>

      {open ? (
        <div className="user__panel" role="menu">
          <div className="user__head">
            <strong>{fullName}</strong>
            <span>{email}</span>
          </div>
          {canManage ? (
            <NavLink to={managementHome(can)} className="user__item" role="menuitem" onClick={close}>
              <Icon name="edit" size={18} />
              Керування
            </NavLink>
          ) : null}
          {can('schedule.export') ? (
            <NavLink to="/export" className="user__item" role="menuitem" onClick={close}>
              <Icon name="download" size={18} />
              Експорт у Excel
            </NavLink>
          ) : null}
          {can('audit.view') ? (
            <NavLink to="/audit" className="user__item" role="menuitem" onClick={close}>
              <Icon name="shield" size={18} />
              Журнал дій
            </NavLink>
          ) : null}
          <button type="button" className="user__item user__item--danger" role="menuitem" onClick={onLogout}>
            <Icon name="logout" size={18} />
            Вийти
          </button>
        </div>
      ) : null}
    </div>
  )
}

export function Layout({ children, headerRight, toolbar }: LayoutProps) {
  const { user, logout, can } = useAuth()
  const { isDark, toggle } = useTheme()
  const [menuOpen, setMenuOpen] = useState(false)
  const location = useLocation()

  useEffect(() => {
    setMenuOpen(false)
  }, [location.pathname])

  const themeLabel = isDark ? 'Увімкнути світлу тему' : 'Увімкнути темну тему'
  const canManage =
    can('schedule.edit') ||
    can('schedule.create') ||
    can('teacher.manage') ||
    can('group.manage') ||
    can('department.manage') ||
    can('users.manage') ||
    can('calendar.manage') ||
    can('room.manage')
  const manageRoutes = ['/dispatcher', '/data', '/groups', '/departments', '/users', '/semester']
  const manageActive = manageRoutes.includes(location.pathname)

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Перейти до вмісту
      </a>

      <header className="site-head" role="banner">
        <div className="shell site-head__inner">
          <NavLink to="/" className="brand" aria-label="Розклад занять ЧНУ — на головну">
            <span className="brand__mark" aria-hidden="true">
              <Icon name="calendar" size={21} />
            </span>
            <span className="brand__text">
              <span className="brand__title">Розклад занять</span>
              <span className="brand__sub">ЧНУ</span>
            </span>
          </NavLink>

          <nav className="site-nav" aria-label="Розділи">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                isActive ? 'site-nav__link site-nav__link--active' : 'site-nav__link'
              }
            >
              Розклад
            </NavLink>
            {user && canManage ? (
              <Link
                to={managementHome(can)}
                className={
                  manageActive ? 'site-nav__link site-nav__link--active' : 'site-nav__link'
                }
                aria-current={manageActive ? 'page' : undefined}
              >
                Керування
              </Link>
            ) : null}
            {user && can('schedule.export') ? (
              <NavLink
                to="/export"
                className={({ isActive }) =>
                  isActive ? 'site-nav__link site-nav__link--active' : 'site-nav__link'
                }
              >
                Експорт
              </NavLink>
            ) : null}
            {user && can('audit.view') ? (
              <NavLink
                to="/audit"
                className={({ isActive }) =>
                  isActive ? 'site-nav__link site-nav__link--active' : 'site-nav__link'
                }
              >
                Журнал дій
              </NavLink>
            ) : null}
          </nav>

          <div className="site-head__context">{headerRight}</div>

          <div className="site-head__actions">
            <button
              type="button"
              className="iconbtn site-head__theme"
              aria-label={themeLabel}
              title={themeLabel}
              onClick={toggle}
            >
              <Icon name={isDark ? 'sun' : 'moon'} size={19} />
            </button>

            {user ? (
              <div className="site-head__user">
                <UserMenu fullName={user.full_name} email={user.email} onLogout={logout} />
              </div>
            ) : null}

            <button
              type="button"
              className="iconbtn site-head__burger"
              aria-label={menuOpen ? 'Закрити меню' : 'Відкрити меню'}
              aria-expanded={menuOpen}
              aria-controls="mobile-menu"
              onClick={() => setMenuOpen((current) => !current)}
            >
              <Icon name={menuOpen ? 'close' : 'menu'} size={20} />
            </button>
          </div>
        </div>

        {menuOpen ? (
          <div className="mobile-menu" id="mobile-menu">
            <nav className="mobile-menu__nav" aria-label="Мобільна навігація">
              <NavLink to="/" end className="mobile-menu__link" onClick={() => setMenuOpen(false)}>
                <Icon name="calendar" size={19} />
                Розклад занять
              </NavLink>
              {user && canManage ? (
                <NavLink
                  to={managementHome(can)}
                  className="mobile-menu__link"
                  onClick={() => setMenuOpen(false)}
                >
                  <Icon name="edit" size={19} />
                  Керування
                </NavLink>
              ) : null}
              {user && can('schedule.export') ? (
                <NavLink
                  to="/export"
                  className="mobile-menu__link"
                  onClick={() => setMenuOpen(false)}
                >
                  <Icon name="download" size={19} />
                  Експорт у Excel
                </NavLink>
              ) : null}
              {user && can('audit.view') ? (
                <NavLink
                  to="/audit"
                  className="mobile-menu__link"
                  onClick={() => setMenuOpen(false)}
                >
                  <Icon name="shield" size={19} />
                  Журнал дій
                </NavLink>
              ) : null}
            </nav>

            <div className="mobile-menu__foot">
              <button type="button" className="mobile-menu__link" onClick={toggle}>
                <Icon name={isDark ? 'sun' : 'moon'} size={19} />
                {themeLabel}
              </button>
              {user ? (
                <button
                  type="button"
                  className="mobile-menu__link mobile-menu__link--danger"
                  onClick={logout}
                >
                  <Icon name="logout" size={19} />
                  Вийти · {user.full_name}
                </button>
              ) : null}
            </div>
          </div>
        ) : null}
      </header>

      {toolbar}

      <main id="main" className="app__main">
        {children}
      </main>

      <footer className="site-foot">
        <div className="shell site-foot__inner">
          <span className="site-foot__brand">
            <Icon name="calendar" size={16} />
            Офіційний розклад занять · ЧНУ
          </span>
          <span className="site-foot__note">Синхронізовано з навчальною базою даних</span>
        </div>
      </footer>
    </div>
  )
}
