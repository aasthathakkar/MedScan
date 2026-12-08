import { useState, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../api/client'
import Icon from '../components/icons'
import { EmptyState, LoadingState, ErrorAlert, WarnList, TagGroup, Disclaimer, displayName, describeError } from '../components/UI'
import { useMedicineIndex } from '../lib/useMedicines'
import s from './Symptoms.module.css'

const MAX_CHARS = 300
const QUICK = ['Fever', 'Headache', 'Body ache', 'Sneezing', 'Acidity', 'Nausea', 'Loose motions', 'Cough', 'Sore throat']

export default function Symptoms() {
  const navigate = useNavigate()
  const { byName } = useMedicineIndex()
  const [query, setQuery] = useState('')
  const [view, setView] = useState('empty')       // empty | loading | error | results | note
  const [results, setResults] = useState([])
  const [conditions, setConditions] = useState([])
  const [note, setNote] = useState(null)
  const [urgent, setUrgent] = useState(null)
  const [error, setError] = useState(null)
  const textareaRef = useRef(null)

  const has = sym => new RegExp(`\\b${sym}\\b`, 'i').test(query)

  function toggleChip(sym) {
    if (has(sym)) {
      setQuery(prev => prev.replace(new RegExp(`${sym},?\\s*`, 'gi'), '').replace(/,\s*$/, '').trim())
    } else {
      setQuery(prev => {
        const t = prev.trim()
        const next = !t ? sym : t + (t.endsWith(',') ? ' ' : ', ') + sym.toLowerCase()
        return next.slice(0, MAX_CHARS)
      })
    }
    textareaRef.current?.focus()
  }

  async function run(e) {
    e?.preventDefault()
    if (!query.trim() || view === 'loading') return
    setView('loading')
    setError(null)
    try {
      // The backend only returns medicines it is confident about. When it
      // returns none, `note` explains why (e.g. "see a doctor" for chest pain),
      // and that message is shown instead of an empty panel.
      const data = await api.getSymptoms(query.trim())
      let list = data.results || []
      if (data.legacy) {
        // Older backend: drop near-zero filler (<8%) but keep the top match.
        const confident = list.filter(m => (m.confidence ?? 0) >= 0.08)
        list = confident.length ? confident : list.slice(0, 1)
      }
      setResults(list)
      setConditions(data.conditions || [])
      setNote(data.note || (list.length ? null
        : "MedScan couldn't match these symptoms to a medicine. Please speak to a doctor or pharmacist."))
      setUrgent(data.urgent)
      setView(data.urgent ? 'urgent' : list.length ? 'results' : 'note')
    } catch (err) {
      setError(describeError(err, 'Check your connection and try again. What you typed is still here.'))
      setView('error')
    }
  }

  return (
    <div className={s.layout}>
      <form className={`card ${s.panel}`} onSubmit={run}>
        <label htmlFor="ms-sym" className={s.label}>How are you feeling?</label>
        <div className={s.textWrap}>
          <textarea
            id="ms-sym"
            ref={textareaRef}
            rows={5}
            maxLength={MAX_CHARS}
            className={s.textarea}
            placeholder="e.g. Fever and headache since yesterday (English or Hinglish)"
            value={query}
            onChange={e => setQuery(e.target.value.slice(0, MAX_CHARS))}
            onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) run(e) }}
          />
          <span className={s.counter}>{query.length}/{MAX_CHARS}</span>
        </div>
        <div className={s.quick}>
          <span className="caps">Quick add</span>
          <div className={s.chips}>
            {QUICK.map(sym => (
              <button key={sym} type="button" aria-pressed={has(sym)}
                      className={`${s.chip} ${has(sym) ? s.chipOn : ''}`} onClick={() => toggleChip(sym)}>
                {sym}
              </button>
            ))}
          </div>
        </div>
        <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={!query.trim() || view === 'loading'}>
          Find medicines<Icon name="arrow" size={18} stroke={2.2} />
        </button>
        <p className={s.hint}>Shows medicines commonly used for these symptoms. It isn't a diagnosis.</p>
      </form>

      <div className={s.results} aria-live="polite">
        {view === 'empty' && (
          <EmptyState icon="symptoms" tone="info" title="Describe how you feel">
            Type your symptoms or tap the quick-add chips. We'll show medicines commonly used for them.
          </EmptyState>
        )}

        {view === 'loading' && <LoadingState>Matching your symptoms…</LoadingState>}

        {view === 'error' && <ErrorAlert title={error.title} onRetry={run}>{error.text}</ErrorAlert>}

        {view === 'note' && (
          <div className={`${s.advice} rise`} role="status">
            <span className={s.adviceIcon}><Icon name="doctor" size={24} /></span>
            <div>
              <div className={s.adviceTitle}>Please see a doctor or pharmacist</div>
              <p className={s.adviceText}>{note}</p>
            </div>
          </div>
        )}

        {view === 'urgent' && urgent && <UrgentCard urgent={urgent} />}

        {view === 'results' && (
          <>
            <div className={s.resultsHead}>
              <h2 className={s.resultsTitle}>Commonly used for your symptoms</h2>
              <span className={s.resultsCount}>
                {results.length === 1 ? 'Top match' : `Top ${results.length} matches`}
              </span>
            </div>

            {conditions.length > 0 && (
              <div className={s.conditions}>
                <span className={s.condLabel}>Looks like</span>
                {conditions.map(c => (
                  <span key={c.name} className={s.condPill}>
                    {displayName(c.name)}<span className={s.condPct}>{Math.round(c.probability * 100)}%</span>
                  </span>
                ))}
              </div>
            )}

            {results.some(m => m.lowSignal) && (
              <div className={s.weak}>
                <Icon name="info" size={16} />Weak match. Try describing your symptoms in a bit more detail.
              </div>
            )}

            {results.map((med, i) => {
              const conf = Math.round((med.confidence ?? 0) * 100)
              const info = byName.get(med.name.toLowerCase())
              const brands = info?.brands?.filter(b => !b.includes('(')).slice(0, 4).map(displayName) || []
              return (
                <article key={med.name + i} className={`card ${s.result} rise`} style={{ animationDelay: `${i * 70}ms` }}>
                  <div className={s.resultHead}>
                    <span className={s.rank}>{i + 1}</span>
                    <div className={s.resultName}>
                      <div className={s.nameRow}>
                        <span className={s.medName}>{displayName(med.name)}</span>
                        {med.rxOnly && <span className="badge badge-rx">Rx only</span>}
                      </div>
                      {(brands.length > 0 || med.forCondition) && (
                        <div className={s.brands}>
                          {brands.join(', ')}
                          {med.forCondition && <>{brands.length ? ' · ' : ''}for {med.forCondition}</>}
                        </div>
                      )}
                    </div>
                  </div>

                  <div>
                    <div className={s.matchRow}><span>Match</span><strong>{conf}%</strong></div>
                    <div className={s.bar} role="progressbar" aria-valuenow={conf} aria-valuemin={0} aria-valuemax={100} aria-label="Match">
                      <div className={s.barFill} style={{ '--w': `${conf}%`, animationDelay: `${120 + i * 70}ms` }} />
                    </div>
                  </div>

                  <TagGroup label="Treats" items={med.treats} variant="tag-pri" />
                  <TagGroup label="Side effects" items={med.sideEffects} />
                  <WarnList items={med.warnings} />

                  <div className={s.actions}>
                    <button type="button" className="btn btn-ghost"
                            onClick={() => navigate('/medicines', { state: { medicine: med.name } })}>
                      Details
                    </button>
                    <button type="button" className="btn btn-outline"
                            onClick={() => navigate('/check', { state: { medicine: displayName(med.name) } })}>
                      Safety check<Icon name="arrow" size={15} stroke={2.2} />
                    </button>
                  </div>
                </article>
              )
            })}
            <Disclaimer />
          </>
        )}
      </div>
    </div>
  )
}

const SEE_DOCTOR_FLAGS = ['infant_fever', 'very_high_fever', 'breathless']

/** Emergency answer: red card, plain message, numbers you can tap to call. */
function UrgentCard({ urgent }) {
  const selfHarm = urgent.flag === 'self_harm'
  const today = SEE_DOCTOR_FLAGS.includes(urgent.flag)
  const title = selfHarm ? 'Please talk to someone now'
    : today ? 'Please see a doctor today'
    : 'Get medical help now'
  const calls = selfHarm
    ? [['14416', 'Call Tele-MANAS 14416'], ['112', 'Call 112']]
    : today ? [] : [['112', 'Call 112'], ['108', 'Ambulance 108']]
  return (
    <div className={`${today ? s.advice : s.urgent} rise`} role="alert">
      <span className={today ? s.adviceIcon : s.urgentIcon}><Icon name={today ? 'doctor' : 'alert'} size={24} stroke={2} /></span>
      <div>
        <div className={today ? s.adviceTitle : s.urgentTitle}>{title}</div>
        <p className={s.adviceText}>{urgent.message}</p>
        {calls.length > 0 && (
          <div className={s.calls}>
            {calls.map(([num, label]) => (
              <a key={num} href={`tel:${num}`} className={`btn ${num === calls[0][0] ? s.callMain : s.callAlt}`}>{label}</a>
            ))}
          </div>
        )}
        <p className={s.urgentFoot}>MedScan doesn't suggest medicines for these symptoms.</p>
      </div>
    </div>
  )
}
