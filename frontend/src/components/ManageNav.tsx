import { useEffect, useRef } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

import { useAuth } from '../auth/AuthContext'
import { Icon } from './Icon'

interface ManageTab {
  to: string
  label: string
  icon: 'edit' | 'swap' | 'book' | 'layers' | 'grid' | 'shield' | 'calendar'
  allowed: (can: (permission: string) => boolean) => boolean
}

const TABS: ManageTab[] = [
  {
    to: '/dispatcher',
    label: 'Розклад',
    icon: 'edit',
    allowed: (can) => can('schedule.edit') || can('schedule.create'),
  },
  {
    to: '/changes',
    label: 'Зміни на дату',
    icon: 'swap',
    allowed: (can) => can('schedule.cancel') || can('schedule.move') || can('schedule.edit'),
  },
  {
    to: '/data',
    label: 'Дані',
    icon: 'book',
    allowed: (can) => can('teacher.manage') || can('room.manage'),
  },
  { to: '/groups', label: 'Групи', icon: 'layers', allowed: (can) => can('group.manage') },
  {
    to: '/departments',
    label: 'Кафедри',
    icon: 'grid',
    allowed: (can) => can('department.manage'),
  },
  { to: '/users', label: 'Користувачі', icon: 'shield', allowed: (can) => can('users.manage') },
  { to: '/semester', label: 'Семестр', icon: 'calendar', allowed: (can) => can('calendar.manage') },
]

export function ManageNav() {
  const { can } = useAuth()
  const { pathname } = useLocation()
  const tabsRef = useRef<HTMLDivElement>(null)
  const tabs = TABS.filter((tab) => tab.allowed(can))
  const activeIndex = tabs.findIndex((tab) => tab.to === pathname)

  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      const container = tabsRef.current
      if (!container || activeIndex < 0) return
      const target = container.children[activeIndex] as HTMLElement | undefined
      if (!target) return
      // На телефоні п’ять вкладок не вміщаються — підкручуємо до активної,
      // інакше «Користувачі» чи «Семестр» лишаються за правим краєм.
      const left = target.offsetLeft - (container.clientWidth - target.clientWidth) / 2
      container.scrollLeft = Math.max(0, left)
    })
    return () => cancelAnimationFrame(frame)
  }, [pathname, activeIndex])

  if (tabs.length === 0) return null

  return (
    <div className="manage-nav">
      <div className="shell manage-nav__inner">
        <nav className="manage-nav__tabs" aria-label="Розділи керування" ref={tabsRef}>
          {tabs.map((tab) => (
            <NavLink
              key={tab.to}
              to={tab.to}
              className={({ isActive }) =>
                isActive ? 'manage-nav__tab manage-nav__tab--active' : 'manage-nav__tab'
              }
            >
              <Icon name={tab.icon} size={17} />
              <span>{tab.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  )
}
