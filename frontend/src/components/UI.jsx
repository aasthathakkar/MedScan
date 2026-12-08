/**
 * Small building blocks shared by every page. Styles live in src/index.css
 * (global design-system classes) and UI.module.css.
 */

import Icon from './icons'
import s from './UI.module.css'

export function Logo({ size = 36 }) {
  return (
    <span className={s.logo} style={{ width: size, height: size }}>
      <Icon name="logo" size={Math.round(size * 0.56)} stroke={2} />
    </span>
  )
}

export function Spinner({ small = false }) {
  return <span className={`spinner ${small ? 'spinner-sm' : ''}`} role="status" aria-label="Loading" />
}

export function EmptyState({ icon, tone = 'pri', title, children, action }) {
  return (
    <div className="state-box">
      <span className={`icon-tile tone-${tone}`}><Icon name={icon} size={28} /></span>
      <div className="state-title">{title}</div>
      {children && <div className="state-sub">{children}</div>}
      {action}
    </div>
  )
}

export function LoadingState({ children }) {
  return (
    <div className="state-box state-loading">
      <Spinner />
      <div className="display" style={{ fontWeight: 600 }}>{children}</div>
    </div>
  )
}

export function ErrorAlert({ title = "Couldn't reach the server", children, onRetry }) {
  return (
    <div role="alert" className="alert-error">
      <span className="alert-error-icon"><Icon name="offline" size={20} stroke={2.2} /></span>
      <div style={{ flex: 1 }}>
        <div className="alert-error-title">{title}</div>
        <div className="alert-error-text">{children}</div>
        {onRetry && <button type="button" className="btn btn-danger" onClick={onRetry}>Try again</button>}
      </div>
    </div>
  )
}

export function WarnList({ items }) {
  if (!items?.length) return null
  return (
    <div className={s.stack6}>
      {items.map((w, i) => (
        <div key={i} className="warn-row"><Icon name="warning" size={15} stroke={2.2} />{w}</div>
      ))}
    </div>
  )
}

export function TagGroup({ label, items, variant = '', large = false }) {
  if (!items?.length) return null
  return (
    <div className={s.stack6}>
      {label && <span className="caps">{label}</span>}
      <div className="tags">
        {items.map(t => <span key={t} className={`tag ${variant} ${large ? 'tag-lg' : ''}`}>{t}</span>)}
      </div>
    </div>
  )
}

const TONES = { valid: 'ok', expiring_soon: 'warn', expired: 'bad', unknown: 'grey' }
const LABELS = { valid: 'Valid', expiring_soon: 'Expiring soon', expired: 'Expired', unknown: 'Unknown' }

/** Expiry status pill: valid / expiring_soon / expired / unknown. */
export function StatusBadge({ status }) {
  const key = LABELS[status] ? status : 'unknown'
  return <span className="status" data-tone={TONES[key]}>{LABELS[key]}</span>
}

export function Disclaimer() {
  return (
    <div className={s.disclaimer}>
      <Icon name="warning" size={20} stroke={2} />
      <div>
        <strong>MedScan is for information only.</strong> It doesn't diagnose or prescribe. Check with a
        doctor or pharmacist before starting, stopping or combining medicines.
      </div>
    </div>
  )
}

/** "paracetamol" -> "Paracetamol", "ors" -> "ORS", "vitamin c" -> "Vitamin C" */
export function displayName(name) {
  if (!name) return ''
  if (name.toLowerCase() === 'ors') return 'ORS'
  return name.replace(/\b\w/g, c => c.toUpperCase())
}

/** Turns a failed request into a title + sentence for <ErrorAlert>. */
export function describeError(err, fallback) {
  const offline = err instanceof TypeError || /failed to fetch|network/i.test(err?.message || '')
  if (offline) return { title: "Couldn't reach the server", text: fallback }
  return { title: 'Something went wrong', text: err?.message || fallback }
}
