import { useState, useEffect, useMemo } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import api from '../api/client'
import Icon from '../components/icons'
import { EmptyState, Spinner, WarnList, TagGroup, displayName, describeError } from '../components/UI'
import s from './Medicines.module.css'

function useIsMobile() {
  const q = '(max-width: 759px)'
  const [m, set] = useState(() => window.matchMedia(q).matches)
  useEffect(() => {
    const mq = window.matchMedia(q)
    const on = () => set(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  return m
}

export default function Medicines() {
  const navigate = useNavigate()
  const { state } = useLocation()
  const isMobile = useIsMobile()
  const [meds, setMeds] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(null)

  function load() {
    setLoading(true); setError(null)
    api.getMedicines()
      .then(list => {
        const sorted = [...list].sort((a, b) => a.name.localeCompare(b.name))
        setMeds(sorted)
        // Arriving from "Details" on another page: open that medicine
        const want = state?.medicine?.toLowerCase()
        if (want) setSelected(sorted.find(m => m.name.toLowerCase() === want) || null)
      })
      .catch(err => setError(describeError(err, "The medicine list didn't load.")))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return meds
    return meds.filter(m =>
      m.name.toLowerCase().includes(q) ||
      m.brands.some(b => b.toLowerCase().includes(q)) ||
      m.treats.some(u => u.toLowerCase().includes(q)))
  }, [meds, query])

  const showList = !isMobile || !selected
  const showDetail = !isMobile || selected

  return (
    <div className={s.layout}>
      {showList && (
        <div className={s.list}>
          <div className={s.searchBox}>
            <div className={s.searchWrap}>
              <Icon name="search" size={18} stroke={2} className={s.searchIcon} />
              <input type="search" aria-label="Search medicines" className={`field ${s.search}`}
                     placeholder="Search by name, brand or use" value={query} onChange={e => setQuery(e.target.value)} />
            </div>
            {!loading && !error && <div className={s.count}>Showing {filtered.length} of {meds.length}</div>}
          </div>

          {loading && <div className={s.loading}><Spinner small />Loading medicines…</div>}

          {error && (
            <div role="alert" className={s.listError}>
              <div className="alert-error-title">{error.title}</div>
              <div className={s.listErrorText}>{error.text}</div>
              <button type="button" className="btn btn-danger" onClick={load}>Try again</button>
            </div>
          )}

          {!loading && !error && filtered.length === 0 && (
            <div className={s.none}>
              <div className={s.noneTitle}>{query ? `No medicines match “${query}”` : 'No medicines yet'}</div>
              <div className={s.noneSub}>Try a brand name like Crocin, or a use like fever.</div>
            </div>
          )}

          {!loading && !error && filtered.length > 0 && (
            <div role="listbox" aria-label="Medicines" className={s.rows}>
              {filtered.map(m => {
                const on = selected?.name === m.name
                return (
                  <button key={m.name} type="button" role="option" aria-selected={on}
                          className={`${s.row} ${on && !isMobile ? s.rowOn : ''}`} onClick={() => setSelected(m)}>
                    <span className={s.rowText}>
                      <span className={s.rowName}>{displayName(m.name)}</span>
                      <span className={s.rowSub}>{m.brands.filter(b => !b.includes('(')).map(displayName).join(', ') || m.treats.slice(0, 3).join(', ')}</span>
                    </span>
                    {m.rxOnly && <span className="badge badge-rx">Rx</span>}
                  </button>
                )
              })}
            </div>
          )}
        </div>
      )}

      {showDetail && (
        <div className={s.detailCol}>
          {!selected ? (
            <EmptyState icon="book" tone="pri" title="Select a medicine to see details" />
          ) : (
            <article key={selected.name} className={`card ${s.detail} rise`}>
              {isMobile && (
                <button type="button" className={s.back} onClick={() => setSelected(null)}>
                  <Icon name="back" size={18} stroke={2.2} />All medicines
                </button>
              )}
              <div>
                <div className={s.titleRow}>
                  <h2 className={s.title}>{displayName(selected.name)}</h2>
                  {selected.rxOnly && <span className="badge badge-rx">Rx only</span>}
                  {selected.minAge != null && <span className="badge badge-age">Not for children under {selected.minAge}</span>}
                </div>
              </div>
              <TagGroup label="Brand names" items={selected.brands.map(displayName)} variant="tag-outline" large />
              <TagGroup label="Used for" items={selected.treats} variant="tag-pri" large />
              <TagGroup label="Side effects" items={selected.sideEffects} large />
              {selected.warnings.length > 0 && (
                <div className={s.stack6}>
                  <span className="caps">Warnings</span>
                  <WarnList items={selected.warnings} />
                </div>
              )}
              <div className={s.stack6}>
                <span className="caps">Minimum age</span>
                <div className={s.plain}>
                  {selected.minAge != null ? `Not for children under ${selected.minAge}.` : 'No age limit listed. Follow the dose on the label.'}
                </div>
              </div>
              {selected.interactions.length > 0 && (
                <div className={s.stack6}>
                  <span className="caps">Interactions</span>
                  {selected.interactions.map(x => (
                    <div key={x} className={s.inter}><strong>Interacts with </strong>{x}</div>
                  ))}
                </div>
              )}
              <div className={s.foot}>
                <button type="button" className="btn btn-primary"
                        onClick={() => navigate('/check', { state: { medicine: displayName(selected.name) } })}>
                  Check safety with my medicines<Icon name="arrow" size={15} stroke={2.2} />
                </button>
              </div>
            </article>
          )}
        </div>
      )}
    </div>
  )
}
