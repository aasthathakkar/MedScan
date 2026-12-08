import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../api/client'
import Icon from '../components/icons'
import { EmptyState, LoadingState, ErrorAlert, StatusBadge, displayName, describeError } from '../components/UI'
import { formatExpiry, statusFor } from '../lib/expiry'
import { AccountRow } from '../components/Nav'
import s from './History.module.css'

const dateFmt = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' })

function when(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  if (isNaN(d)) return ''
  const mins = Math.round((Date.now() - d) / 60000)
  if (mins < 1) return 'Just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.round(mins / 60)
  if (hrs < 24) return `${hrs} hour${hrs === 1 ? '' : 's'} ago`
  return dateFmt.format(d)
}

export default function History({ session }) {
  const navigate = useNavigate()
  const [tab, setTab] = useState('symptoms')
  const [data, setData] = useState({ symptom_checks: [], scans: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  function load() {
    setLoading(true); setError(null)
    api.getHistory()
      .then(d => setData({ symptom_checks: d.symptom_checks || [], scans: d.scans || [] }))
      .catch(err => setError(describeError(err, "Your history will appear when you're back online.")))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const checks = data.symptom_checks
  const scans = data.scans
  const onSym = tab === 'symptoms'
  const list = onSym ? checks : scans
  const tabs = [
    { key: 'symptoms', label: 'Symptom checks', count: checks.length },
    { key: 'scans',    label: 'Scans',          count: scans.length },
  ]

  return (
    <div className={s.page}>
      <div role="tablist" className={s.tabs}>
        {tabs.map(t => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key}
                  className={`${s.tab} ${tab === t.key ? s.tabOn : ''}`} onClick={() => setTab(t.key)}>
            {t.label}<span className={s.count}>{t.count}</span>
          </button>
        ))}
      </div>

      {loading && <LoadingState>Loading your history…</LoadingState>}

      {!loading && error && <ErrorAlert title={error.title} onRetry={load}>{error.text}</ErrorAlert>}

      {!loading && !error && list.length === 0 && (
        <EmptyState icon="history" tone="grey" title={onSym ? 'No symptom checks yet' : 'No scans yet'}
          action={
            <button type="button" className="btn btn-primary" style={{ marginTop: 6 }}
                    onClick={() => navigate(onSym ? '/symptoms' : '/scan')}>
              {onSym ? 'Check symptoms' : 'Scan a strip'}
            </button>
          }>
          {onSym ? 'Your symptom checks will be saved here so you can revisit them.'
                 : 'Scan a strip and its name and expiry will be saved here.'}
        </EmptyState>
      )}

      {!loading && !error && onSym && checks.length > 0 && (
        <div className={s.list}>
          {checks.map((h, i) => (
            <div key={h.id ?? i} className={`card ${s.item} rise`} style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}>
              <span className="icon-tile tone-info" style={{ width: 38, height: 38 }}><Icon name="clipboard" size={19} /></span>
              <div className={s.body}>
                <div className={s.query}>{h.query}</div>
                <div className={s.meta}>
                  {h.top_medicine
                    ? <span className={s.rec}>{displayName(h.top_medicine)}</span>
                    : <span className={s.recNone}>Advised to see a doctor</span>}
                  <span className={s.time}><Icon name="clock" size={13} stroke={2} />{when(h.timestamp)}</span>
                </div>
              </div>
              <button type="button" className="btn btn-ghost-pri" onClick={() => navigate('/symptoms')}>
                Re-check<Icon name="arrow" size={15} stroke={2.2} />
              </button>
            </div>
          ))}
        </div>
      )}

      {!loading && !error && !onSym && scans.length > 0 && (
        <div className={s.list}>
          {scans.map((h, i) => (
            <div key={h.id ?? i} className={`card ${s.item} rise`} style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}>
              <span className="icon-tile tone-acc" style={{ width: 38, height: 38 }}><Icon name="scan" size={19} /></span>
              <div className={s.body}>
                <div className={h.medicine_name ? s.name : `${s.name} ${s.nameMuted}`}>
                  {h.medicine_name ? displayName(h.medicine_name) : 'Unknown'}
                </div>
                <div className={s.sub}>
                  Expiry: {h.expiry ? formatExpiry(h.expiry, true) : 'Not found'} · {when(h.timestamp)}
                </div>
              </div>
              <StatusBadge status={statusFor(h.status, h.expiry)} />
            </div>
          ))}
        </div>
      )}

      {/* On phones there is no sidebar, so sign-out lives here */}
      <div className={s.mobileOnly}><AccountRow session={session} /></div>
    </div>
  )
}
