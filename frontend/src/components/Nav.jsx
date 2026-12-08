/**
 * App shell navigation: a sidebar on wide screens and a bottom tab bar on
 * phones (under 760px). NAV is also used by App.jsx for the page header.
 */

import { NavLink, useNavigate } from 'react-router-dom'
import { signOut } from '../lib/Supabase'
import Icon from './icons'
import { Logo } from './UI'
import s from './Nav.module.css'

export const NAV = [
  { to: '/',          label: 'Home',            short: 'Home',      icon: 'home',     sub: 'Your medicine companion' },
  { to: '/symptoms',  label: 'Symptom Checker', short: 'Symptoms',  icon: 'symptoms', sub: 'Describe how you feel' },
  { to: '/scan',      label: 'Scan',            short: 'Scan',      icon: 'scan',     sub: 'Read name and expiry from a photo' },
  { to: '/check',     label: 'Safety Check',    short: 'Safety',    icon: 'safety',   sub: 'Age, interactions and duplicates' },
  { to: '/medicines', label: 'Medicines',       short: 'Medicines', icon: 'book',     sub: 'Encyclopedia of common medicines' },
  { to: '/history',   label: 'History',         short: 'History',   icon: 'history',  sub: 'Past checks and scans' },
]

function userInfo(session) {
  const meta = session?.user?.user_metadata || {}
  const email = session?.user?.email || ''
  const name = meta.full_name || meta.name || email.split('@')[0] || 'You'
  const parts = name.trim().split(/[\s._-]+/).filter(Boolean)
  const initials = ((parts[0]?.[0] || '?') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
  return { name, email, initials }
}

export function Sidebar({ session }) {
  const navigate = useNavigate()
  const { name, email, initials } = userInfo(session)

  async function handleSignOut() {
    await signOut()
    navigate('/auth', { replace: true })
  }

  return (
    <aside className={s.sidebar}>
      <div className={s.brand}>
        <Logo size={36} />
        <div>
          <div className={s.brandName}>MedScan</div>
          <div className={s.brandSub}>Medicine advisor</div>
        </div>
      </div>

      <nav aria-label="Main" className={s.nav}>
        {NAV.map(n => (
          <NavLink key={n.to} to={n.to} end={n.to === '/'}
                   className={({ isActive }) => `${s.link} ${isActive ? s.active : ''}`}>
            <Icon name={n.icon} size={20} />
            {n.label}
          </NavLink>
        ))}
      </nav>

      <div className={s.foot}>
        <div className={s.footNote}>Informational only. MedScan doesn't diagnose or prescribe.</div>
        <div className={s.user}>
          <span className={s.avatar}>{initials}</span>
          <div className={s.userText}>
            <div className={s.userName}>{name}</div>
            <div className={s.userEmail} title={email}>{email || 'Signed in'}</div>
          </div>
          <button type="button" className={s.signOut} aria-label="Sign out" title="Sign out" onClick={handleSignOut}>
            <Icon name="signout" size={18} />
          </button>
        </div>
      </div>
    </aside>
  )
}

export function TabBar() {
  return (
    <nav aria-label="Main" className={s.tabbar}>
      {NAV.map(n => (
        <NavLink key={n.to} to={n.to} end={n.to === '/'}
                 className={({ isActive }) => `${s.tab} ${isActive ? s.tabActive : ''}`}>
          <span className={s.tabIcon}><Icon name={n.icon} size={20} /></span>
          {n.short}
        </NavLink>
      ))}
    </nav>
  )
}

/** Signed-in user + sign out, for phones (where the sidebar isn't shown). */
export function AccountRow({ session }) {
  const navigate = useNavigate()
  const { name, email, initials } = userInfo(session)
  return (
    <div className={`card ${s.account}`}>
      <span className={s.avatar}>{initials}</span>
      <div className={s.userText}>
        <div className={s.userName}>{name}</div>
        <div className={s.userEmail}>{email || 'Signed in'}</div>
      </div>
      <button type="button" className="btn btn-ghost"
              onClick={async () => { await signOut(); navigate('/auth', { replace: true }) }}>
        <Icon name="signout" size={18} />Sign out
      </button>
    </div>
  )
}

export default Sidebar
