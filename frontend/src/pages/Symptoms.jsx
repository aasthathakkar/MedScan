import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../api/client'
import Icon from '../components/icons'
import { EmptyState, LoadingState, ErrorAlert, WarnList, TagGroup, Disclaimer, displayName, describeError } from '../components/UI'
import { useMedicineIndex } from '../lib/useMedicines'
import s from './Symptoms.module.css'

const MAX_CHARS = 300
const QUICK = ['Fever', 'Headache', 'Body ache', 'Sneezing', 'Acidity', 'Nausea', 'Loose motions', 'Cough', 'Sore throat']
const KIT_KEY = 'medscan-my-medicines'   // remembered in this browser only

/** Model condition ids -> everyday words */
const CONDITION_LABELS = { diarrhea: 'loose motions', hypertension: 'high blood pressure' }
const label = c => CONDITION_LABELS[c] || String(c).replace(/_/g, ' ')
const cap = t => t.charAt(0).toUpperCase() + t.slice(1)

const VERDICTS = {
  good_fit:     { text: 'Good fit',              tone: 'ok' },
  partial:      { text: 'Partly helps',          tone: 'warn' },
  not_for_this: { text: 'Not for these symptoms', tone: 'grey' },
  avoid:        { text: 'Better not now',        tone: 'bad' },
  unknown:      { text: 'Ask a pharmacist',      tone: 'grey' },
}

function loadKit() {
  try { return JSON.parse(localStorage.getItem(KIT_KEY)) || [] } catch { return [] }
}

export default function Symptoms() {
  const navigate = useNavigate()
  const { byName, brandOptions } = useMedicineIndex()
  const [query, setQuery] = useState('')
  const [kit, setKit] = useState(loadKit)
  const [kitInput, setKitInput] = useState('')
  const [age, setAge] = useState('')
  const [view, setView] = useState('empty')       // empty | loading | error | results | note | urgent
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const textareaRef = useRef(null)

  useEffect(() => {
    try { localStorage.setItem(KIT_KEY, JSON.stringify(kit)) } catch { /* private mode */ }
  }, [kit])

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

  function addToKit() {
    const v = kitInput.trim()
    if (!v) return
    setKit(prev => (prev.some(k => k.toLowerCase() === v.toLowerCase()) || prev.length >= 10 ? prev : [...prev, v]))
    setKitInput('')
  }

  async function run(e) {
    e?.preventDefault()
    if (!query.trim() || view === 'loading') return
    // Anything still typed in the "medicines you have" box counts too
    let have = kit
    const pending = kitInput.trim()
    if (pending && !kit.some(k => k.toLowerCase() === pending.toLowerCase())) {
      have = [...kit, pending]; setKit(have); setKitInput('')
    }
    setView('loading'); setError(null)
    try {
      const ageNum = age === '' ? null : parseInt(age, 10)
      const res = await api.getSymptoms(query.trim(), { have, age: Number.isFinite(ageNum) ? ageNum : null })
      let list = res.results || []
      if (res.legacy) {
        // Older backend: drop near-zero filler (<8%) but keep the top match.
        const confident = list.filter(m => (m.confidence ?? 0) >= 0.08)
        list = confident.length ? confident : list.slice(0, 1)
      }
      const nothing = !list.length && !res.yourMedicines.length
      setData({
        ...res,
        results: list,
        // The backend suggests nothing when it isn't sure or the symptoms need
        // a doctor; `note` explains why, shown instead of an empty panel.
        note: res.note || (nothing
          ? "MedScan couldn't match these symptoms to a medicine. Please speak to a doctor or pharmacist." : null),
      })
      setView(res.urgent ? 'urgent' : nothing ? 'note' : 'results')
    } catch (err) {
      setError(describeError(err, 'Check your connection and try again. What you typed is still here.'))
      setView('error')
    }
  }

  const results = data?.results || []
  const yours = data?.yourMedicines || []
  const unsure = results.some(m => m.lowSignal) || (data?.legacy && results.length > 0 && (results[0].confidence ?? 0) < 0.4)
  // Generic names the person already has, to mark "You have this" on suggestions
  const inKit = new Set(yours.filter(y => y.fit > 0).flatMap(y => y.ingredients.map(i => i.toLowerCase())))

  return (
    <div className={s.layout}>
      <form className={`card ${s.panel}`} onSubmit={run}>
        <label htmlFor="ms-sym" className={s.label}>How are you feeling?</label>
        <div className={s.textWrap}>
          <textarea
            id="ms-sym"
            ref={textareaRef}
            rows={4}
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

        <div className={s.kit}>
          <label htmlFor="ms-kit" className={s.kitLabel}>
            Medicines you have <span className={s.optional}>optional</span>
          </label>
          <p className={s.kitHint}>Add what's in your bag or cupboard and we'll tell you if any of it fits.</p>
          <div className={s.kitRow}>
            <input id="ms-kit" type="text" list="ms-kit-brands" className="field" placeholder="e.g. Crocin, Combiflam"
                   value={kitInput} onChange={e => setKitInput(e.target.value)} autoComplete="off"
                   onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addToKit() } }} />
            <button type="button" className={s.kitAdd} onClick={addToKit}>Add</button>
          </div>
          <datalist id="ms-kit-brands">
            {brandOptions.map(b => <option key={b} value={b} />)}
          </datalist>
          {kit.length > 0 && (
            <div className={s.kitChips}>
              {kit.map(k => (
                <span key={k} className={s.kitChip}>
                  {k}
                  <button type="button" aria-label={`Remove ${k}`} className={s.kitX}
                          onClick={() => setKit(prev => prev.filter(x => x !== k))}>
                    <Icon name="close" size={12} stroke={2.6} />
                  </button>
                </span>
              ))}
            </div>
          )}
          <label className={s.ageRow}>
            <span>Age <span className={s.optional}>optional</span></span>
            <input type="number" min="0" max="120" inputMode="numeric" className={`field ${s.ageInput}`}
                   placeholder="e.g. 24" value={age} onChange={e => setAge(e.target.value)} />
          </label>
        </div>

        <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={!query.trim() || view === 'loading'}>
          Find medicines<Icon name="arrow" size={18} stroke={2.2} />
        </button>
        <p className={s.hint}>Shows medicines commonly used for these symptoms. It isn't a diagnosis.</p>
      </form>

      <div className={s.results} aria-live="polite">
        {view === 'empty' && (
          <EmptyState icon="symptoms" tone="info" title="Describe how you feel">
            Type your symptoms or tap the quick-add chips. Add the medicines you have, and we'll tell you
            which of them fit.
          </EmptyState>
        )}

        {view === 'loading' && <LoadingState>Matching your symptoms…</LoadingState>}

        {view === 'error' && <ErrorAlert title={error.title} onRetry={run}>{error.text}</ErrorAlert>}

        {view === 'note' && (
          <div className={`${s.advice} rise`} role="status">
            <span className={s.adviceIcon}><Icon name="doctor" size={24} /></span>
            <div>
              <div className={s.adviceTitle}>Please see a doctor or pharmacist</div>
              <p className={s.adviceText}>{data.note}</p>
              {data.excluded?.length > 0 && <Excluded items={data.excluded} />}
            </div>
          </div>
        )}

        {view === 'urgent' && data?.urgent && <UrgentCard urgent={data.urgent} />}

        {view === 'results' && (
          <>
            {data.conditions.length > 0 && (
              <div className={s.conditions}>
                <span className={s.condLabel}>Sounds like</span>
                {data.conditions.map(c => (
                  <span key={c.name} className={s.condPill}>{cap(label(c.name))}</span>
                ))}
              </div>
            )}

            {unsure && (
              <div className={s.weak}>
                <Icon name="info" size={16} />
                We're not fully sure what you meant, so the fit is lower. Add a little more detail for better suggestions.
              </div>
            )}

            <WarnList items={data.notes} />

            {(() => {
              // No single medicine of theirs covers everything, but together they do
              const helping = yours.filter(y => y.fit > 0)
              const all = data.conditions.map(c => c.name)
              const together = new Set(helping.flatMap(y => y.covers))
              const anyAlone = helping.some(y => all.every(c => y.covers.includes(c)))
              if (helping.length < 2 || anyAlone || data.unmatched.length || !all.every(c => together.has(c))) return null
              return (
                <div className={s.together}>
                  <Icon name="check" size={16} stroke={2.4} />
                  Between them, {helping.map(y => y.name).join(' and ')} cover all your symptoms.
                </div>
              )
            })()}

            {yours.length > 0 && (
              <section className={s.section}>
                <div className={s.resultsHead}>
                  <h2 className={s.resultsTitle}>Your medicines</h2>
                  <span className={s.resultsCount}>
                    {yours.filter(y => y.fit > 0).length} of {yours.length} can help
                  </span>
                </div>
                {yours.map((y, i) => <YourMedicine key={y.name} y={y} i={i} navigate={navigate} />)}
              </section>
            )}

            {results.length > 0 && (
              <section className={s.section}>
                <div className={s.resultsHead}>
                  <h2 className={s.resultsTitle}>
                    {yours.length ? 'Other medicines commonly used' : 'Commonly used for your symptoms'}
                  </h2>
                  <span className={s.resultsCount}>
                    {results.length === 1 ? '1 option' : `${results.length} options`}
                  </span>
                </div>

                {results.map((med, i) => {
                  const fit = Math.round((med.confidence ?? 0) * 100)
                  const info = byName.get(med.name.toLowerCase())
                  const brands = info?.brands?.filter(b => !b.includes('(')).slice(0, 4).map(displayName) || []
                  const owned = inKit.has(med.name.toLowerCase())
                  return (
                    <article key={med.name + i} className={`card ${s.result} rise`} style={{ animationDelay: `${i * 70}ms` }}>
                      <div className={s.resultHead}>
                        <span className={s.rank}>{i + 1}</span>
                        <div className={s.resultName}>
                          <div className={s.nameRow}>
                            <span className={s.medName}>{displayName(med.name)}</span>
                            {owned && <span className={s.ownBadge}><Icon name="check" size={12} stroke={2.8} />You have this</span>}
                            {med.rxOnly && <span className="badge badge-rx">Rx only</span>}
                          </div>
                          {brands.length > 0 && <div className={s.brands}>{brands.join(', ')}</div>}
                        </div>
                      </div>

                      <FitBar fit={fit} delay={120 + i * 70} legacy={data.legacy} />
                      <Covers covers={med.covers} misses={med.misses} />

                      <TagGroup label="Used for" items={med.treats} variant="tag-pri" />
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
              </section>
            )}

            {data.excluded?.length > 0 && <Excluded items={data.excluded} />}
            <Disclaimer />
          </>
        )}
      </div>
    </div>
  )
}

/** The percentage bar. New backend: fit for these symptoms. Old backend: model match. */
function FitBar({ fit, delay, legacy }) {
  const tone = fit >= 75 ? s.fitHigh : fit >= 50 ? s.fitMid : s.fitLow
  return (
    <div>
      <div className={s.matchRow}>
        <span>{legacy ? 'Match' : 'Fit for your symptoms'}</span>
        <strong>{fit}%</strong>
      </div>
      <div className={s.bar} role="progressbar" aria-valuenow={fit} aria-valuemin={0} aria-valuemax={100}
           aria-label={legacy ? 'Match' : 'Fit for your symptoms'}>
        <div className={`${s.barFill} ${tone}`} style={{ '--w': `${fit}%`, animationDelay: `${delay}ms` }} />
      </div>
    </div>
  )
}

/** "Helps with ✓ Fever ✓ Headache · Won't help with cough" */
function Covers({ covers, misses }) {
  if (!covers?.length && !misses?.length) return null
  return (
    <div className={s.covers}>
      {covers?.length > 0 && (
        <>
          <span className={s.coversLabel}>Helps with</span>
          {covers.map(c => (
            <span key={c} className={s.coverChip}><Icon name="check" size={13} stroke={2.6} />{cap(label(c))}</span>
          ))}
        </>
      )}
      {misses?.length > 0 && (
        <span className={s.missText}>Won't help with {misses.map(label).join(', ')}</span>
      )}
    </div>
  )
}

function YourMedicine({ y, i, navigate }) {
  const v = VERDICTS[y.verdict] || VERDICTS.unknown
  const fit = Math.round((y.fit ?? 0) * 100)
  return (
    <article className={`card ${s.result} ${s.yours} rise`} style={{ animationDelay: `${i * 60}ms` }}>
      <div className={s.resultHead}>
        <span className={`${s.kitIcon} ${s['kit_' + v.tone]}`}>
          <Icon name={v.tone === 'ok' ? 'check' : v.tone === 'bad' ? 'alert' : v.tone === 'warn' ? 'info' : 'close'}
                size={16} stroke={2.4} />
        </span>
        <div className={s.resultName}>
          <div className={s.nameRow}>
            <span className={s.medName}>{y.name}</span>
            <span className="status" data-tone={v.tone === 'grey' ? undefined : v.tone}>{v.text}</span>
            {y.rxOnly && <span className="badge badge-rx">Rx only</span>}
          </div>
          {y.ingredients.length > 0 && (
            <div className={s.brands}>Contains {y.ingredients.map(displayName).join(' + ')}</div>
          )}
        </div>
      </div>
      {fit > 0 && <FitBar fit={fit} delay={100 + i * 60} />}
      {fit > 0 && <Covers covers={y.covers} misses={y.misses} />}
      <p className={s.verdictText}>{y.message}</p>
      <div className={s.actions}>
        <button type="button" className="btn btn-ghost" onClick={() => navigate('/scan')}>
          <Icon name="calendar" size={16} />Check expiry
        </button>
        {y.verdict !== 'unknown' && (
          <button type="button" className="btn btn-outline"
                  onClick={() => navigate('/check', { state: { medicine: y.name } })}>
            Safety check<Icon name="arrow" size={15} stroke={2.2} />
          </button>
        )}
      </div>
    </article>
  )
}

function Excluded({ items }) {
  return (
    <div className={s.excluded}>
      <span className="caps">Left out for you</span>
      {items.map(x => (
        <div key={x.medicine} className={s.excludedRow}>
          <strong>{displayName(x.medicine)}:</strong> {x.reason}
        </div>
      ))}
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