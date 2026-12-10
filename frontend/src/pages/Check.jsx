import { useState } from 'react'
import { useLocation } from 'react-router-dom'
import api from '../api/client'
import Icon from '../components/icons'
import { EmptyState, LoadingState, ErrorAlert, WarnList, TagGroup, Disclaimer, describeError } from '../components/UI'
import { useMedicineIndex } from '../lib/useMedicines'
import s from './Check.module.css'

const FACET = 'cubic-bezier(.34,1.4,.64,1)'
// Six facets of a gem that fly together into a shield, from the design
const FACETS = [
  { pts: '50,58 50,4 90,18',  dx: '-20px', dy: '-34px', r: '-30deg' },
  { pts: '50,58 90,18 90,58', dx: '30px',  dy: '-18px', r: '40deg' },
  { pts: '50,58 90,58 50,112', dx: '30px', dy: '26px',  r: '-24deg' },
  { pts: '50,58 50,112 10,58', dx: '-28px', dy: '30px', r: '30deg' },
  { pts: '50,58 10,58 10,18', dx: '-34px', dy: '-6px',  r: '-40deg' },
  { pts: '50,58 10,18 50,4',  dx: '-10px', dy: '-36px', r: '24deg' },
]
const OK_COLORS = ['#2FB583', '#1C9A6C', '#168058', '#12704D', '#1C9A6C', '#3FC490']
const BAD_COLORS = ['#E0584A', '#C13B2E', '#A63126', '#8E2920', '#C13B2E', '#EA6E60']

function Gem({ verdict }) {
  if (verdict === 'unknown') {
    return (
      <svg width="84" height="96" viewBox="0 0 100 116" aria-hidden="true">
        <polygon points="50,4 90,18 90,58 50,112 10,58 10,18" fill="var(--grey-tint)" stroke="var(--grey)"
                 strokeWidth="3" strokeDasharray="7 6" strokeLinejoin="round" />
        <path d="M40 46a10 10 0 1 1 14 9c-3 1.5-4 3.5-4 7M50 74h.01" fill="none" stroke="var(--grey)"
              strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    )
  }
  const colors = verdict === 'ok' ? OK_COLORS : BAD_COLORS
  return (
    <svg width="84" height="96" viewBox="0 0 100 116" aria-hidden="true">
      {FACETS.map((f, i) => (
        <polygon key={i} points={f.pts} fill={colors[i]}
                 style={{ '--dx': f.dx, '--dy': f.dy, '--r': f.r, transformBox: 'fill-box', transformOrigin: 'center',
                          animation: `ms-facet 640ms ${FACET} ${i * 70}ms backwards` }} />
      ))}
      {verdict === 'ok' ? (
        <path d="M33 58l12 12 23-25" fill="none" stroke="#fff" strokeWidth="8" strokeLinecap="round"
              strokeLinejoin="round" strokeDasharray="120"
              style={{ animation: 'ms-draw 500ms cubic-bezier(.2,.8,.2,1) 620ms backwards' }} />
      ) : (
        <path d="M54 4 46 26 58 40 44 62 56 80 48 112" fill="none" stroke="#2A0C09" strokeWidth="3.5"
              strokeLinejoin="round" strokeDasharray="120"
              style={{ animation: 'ms-draw 420ms cubic-bezier(.6,0,.4,1) 640ms backwards' }} />
      )}
    </svg>
  )
}

export default function Check() {
  const { state } = useLocation()
  const { brandOptions } = useMedicineIndex()
  const [medicine, setMedicine] = useState(state?.medicine || '')
  const [age, setAge] = useState('')
  const [others, setOthers] = useState([])
  const [otherInput, setOtherInput] = useState('')
  const [view, setView] = useState('empty')    // empty | loading | error | result
  const [res, setRes] = useState(null)
  const [error, setError] = useState(null)

  function addOther() {
    const v = otherInput.trim()
    if (!v) return
    setOthers(prev => (prev.some(o => o.toLowerCase() === v.toLowerCase()) ? prev : [...prev, v]))
    setOtherInput('')
  }

  async function run(e) {
    e?.preventDefault()
    const name = medicine.trim()
    if (!name || view === 'loading') return
    // Anything still typed in the "other medicines" box counts too
    const pending = otherInput.trim()
    const list = pending && !others.includes(pending) ? [...others, pending] : others
    if (pending) { setOthers(list); setOtherInput('') }

    setView('loading'); setError(null)
    try {
      const ageNum = age === '' ? null : parseInt(age, 10)
      const data = await api.check(name, Number.isFinite(ageNum) ? ageNum : null, list)
      setRes(buildResult(data, name, ageNum))
      setView('result')
    } catch (err) {
      setError(describeError(err, "We couldn't run the check. Nothing has been marked safe."))
      setView('error')
    }
  }

  return (
    <div className={s.layout}>
      <form className={`card ${s.panel}`} onSubmit={run}>
        <label className="field-label">Medicine
          <input type="text" list="ms-brands" className="field" placeholder="e.g. Crocin"
                 value={medicine} onChange={e => setMedicine(e.target.value)} autoComplete="off" />
        </label>
        <datalist id="ms-brands">
          {brandOptions.map(b => <option key={b} value={b} />)}
        </datalist>

        <label className="field-label">Age <span className="field-hint">Optional, in years</span>
          <input type="number" min="0" max="120" inputMode="numeric" className={`field ${s.age}`} placeholder="e.g. 34"
                 value={age} onChange={e => setAge(e.target.value)} />
        </label>

        <div className={s.others}>
          <label htmlFor="ms-other" className="field-label">Other medicines you're taking</label>
          <div className={s.addRow}>
            <input id="ms-other" type="text" list="ms-brands" className="field" placeholder="Type a name, press Enter"
                   value={otherInput} onChange={e => setOtherInput(e.target.value)} autoComplete="off"
                   onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addOther() } }} />
            <button type="button" className={s.addBtn} onClick={addOther}>Add</button>
          </div>
          {others.length > 0 && (
            <div className={s.chips}>
              {others.map(o => (
                <span key={o} className={s.chip}>
                  {o}
                  <button type="button" aria-label={`Remove ${o}`} className={s.chipX}
                          onClick={() => setOthers(prev => prev.filter(x => x !== o))}>
                    <Icon name="close" size={12} stroke={2.6} />
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={!medicine.trim() || view === 'loading'}>
          Check safety<Icon name="arrow" size={18} stroke={2.2} />
        </button>
      </form>

      <div className={s.results} aria-live="polite">
        {view === 'empty' && (
          <EmptyState icon="shield" tone="ok" title="Ready to check">
            Add the medicine, your age and anything else you take. We'll flag interactions and duplicate ingredients.
          </EmptyState>
        )}
        {view === 'loading' && <LoadingState>Checking interactions…</LoadingState>}
        {view === 'error' && <ErrorAlert title={error.title} onRetry={run}>{error.text}</ErrorAlert>}

        {view === 'result' && res && (
          <>
            <div className={`${s.banner} ${s['banner_' + res.verdict]}`}>
              <div className={s.gem}><Gem verdict={res.verdict} /></div>
              <div style={{ minWidth: 0 }}>
                <div className={s.bannerTitle}>{res.title}</div>
                <div className={s.bannerSub}>{res.sub}</div>
              </div>
            </div>

            {res.issues.length > 0 && (
              <section className={`card ${s.section} rise`}>
                <h3 className={s.h3}>Interactions and duplicates</h3>
                {res.issues.map((i, k) => (
                  <div key={k} className={s.issue}>
                    <Icon name="alert" size={18} stroke={2.2} color="var(--bad)" />
                    <div>
                      <div className={s.issueType}>{i.type}</div>
                      <div className={s.issueText}>{i.text}</div>
                    </div>
                  </div>
                ))}
              </section>
            )}

            {res.notes.map((n, k) => (
              <div key={k} className={s.note}><Icon name="info" size={16} />{n}</div>
            ))}

            {(res.warnings.length > 0 || res.sideEffects.length > 0) && (
              <section className={`card ${s.section} ${s.details} rise`}>
                {res.warnings.length > 0 && (
                  <div className={s.stack8}>
                    <h3 className={s.h3}>Warnings</h3>
                    <WarnList items={res.warnings} />
                  </div>
                )}
                {res.sideEffects.length > 0 && (
                  <div className={s.stack8}>
                    <h3 className={s.h3}>Side effects</h3>
                    <TagGroup label="" items={res.sideEffects} />
                  </div>
                )}
              </section>
            )}
            <Disclaimer />
          </>
        )}
      </div>
    </div>
  )
}

/** Turns the API answer into what the page shows. */
function buildResult(data, typed, age) {
  const name = typed
  if (!data.recognized) {
    if (data.about) {
      // We know what it is, but not how it mixes with other medicines
      const notes = data.unrecognized.map(o => `We couldn't find “${o}”, so it wasn't checked.`)
      if (data.rxOnly) notes.push(`${name.charAt(0).toUpperCase() + name.slice(1)} needs a prescription. Take it only if a doctor prescribed it for you.`)
      return {
        verdict: 'unknown',
        title: "We can't fully check this one",
        sub: `${data.about.summary} MedScan doesn't have its interaction data, so this isn't a safety all-clear. A pharmacist can check it against everything you take.`,
        issues: [], notes, warnings: data.warnings, sideEffects: [],
      }
    }
    return {
      verdict: 'unknown',
      title: `We don't know “${name}” yet`,
      sub: 'Type the ingredient printed on the strip (for example “flunarizine”) instead of the brand, or ask a pharmacist. Not knowing it is not the same as safe.',
      issues: [], notes: [], warnings: [], sideEffects: [],
    }
  }

  const issues = [...data.issues]
  let warnings = [...data.warnings]
  const tooYoung = age != null && data.minAge != null && age < data.minAge
  if (tooYoung) {
    issues.unshift({ type: 'Age', text: `${name} isn't meant for anyone under ${data.minAge}.` })
    warnings = warnings.filter(w => !/^not recommended under age/i.test(w))
  }
  const notes = data.unrecognized.map(o => `We couldn't find “${o}”, so it wasn't checked.`)
  if (notes.length) warnings = warnings.filter(w => !/^could not check interactions/i.test(w))
  if (data.rxOnly) notes.push(`${name} needs a prescription. Take it only as your doctor advised.`)

  const concern = issues.length > 0 || data.safe === false
  if (concern && issues.length === 0) {
    issues.push({ type: 'Caution', text: 'MedScan flagged a concern with this combination. Please ask a pharmacist.' })
  }
  const n = issues.length
  const resolved = data.resolvedAs?.ingredients?.length > 1
    ? ` (${data.resolvedAs.ingredients.join(' + ')})` : ''
  return {
    verdict: concern ? 'concern' : 'ok',
    title: concern ? 'Concerns found. Talk to a pharmacist.' : 'No major concerns found',
    sub: concern
      ? `${n} issue${n === 1 ? '' : 's'} with ${name}${resolved} and what you take. Don't combine until you've asked.`
      : `Based on what you entered for ${name}${resolved}. Still follow the dose on the label.`,
    issues,
    notes,
    warnings: warnings.slice(0, 6),
    sideEffects: data.sideEffects,
  }
}
