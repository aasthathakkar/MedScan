import { useState, useRef, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import api from '../api/client'
import Icon from '../components/icons'
import { ErrorAlert, WarnList, TagGroup, StatusBadge, Disclaimer, displayName, describeError } from '../components/UI'
import { SAMPLES, renderSample } from '../lib/sampleStrips'
import { formatExpiry, daysUntil, statusFor, daysText } from '../lib/expiry'
import s from './Scan.module.css'

const MAX_BYTES = 10 * 1024 * 1024
const BAR = { valid: 'var(--ok)', expiring_soon: 'var(--warn)', expired: 'var(--bad)', unknown: 'var(--grey)' }

export default function Scan() {
  const navigate = useNavigate()
  const [photo, setPhoto] = useState(null)      // { file, url, sampleId? }
  const [view, setView] = useState('idle')      // idle | scanning | result | error
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [dragOver, setDragOver] = useState(false)
  const inputRef = useRef(null)
  const urlRef = useRef(null)

  // Arriving from the Home page's example strip: load that sample, ready to scan
  const location = useLocation()
  useEffect(() => {
    const sample = SAMPLES.find(sm => sm.id === location.state?.sample)
    if (sample) pickSample(sample)
  }, [])

  // Free the preview image when it changes or the page closes
  useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current) }, [])
  function setPreview(next) {
    if (urlRef.current) URL.revokeObjectURL(urlRef.current)
    urlRef.current = next?.url || null
    setPhoto(next)
  }

  function takeFile(file) {
    if (!file) return
    if (!file.type.startsWith('image/')) {
      setError({ title: 'That file isn’t a photo', text: 'Please choose a JPG or PNG image of the strip.' })
      setView('error'); return
    }
    if (file.size > MAX_BYTES) {
      setError({ title: 'Photo too large', text: 'Please use an image under 10 MB.' })
      setView('error'); return
    }
    setPreview({ file, url: URL.createObjectURL(file) })
    setResult(null); setError(null); setView('idle')
  }

  async function pickSample(sample) {
    if (view === 'scanning') return
    try {
      const { file, url } = await renderSample(sample)
      setPreview({ file, url, sampleId: sample.id })
      setResult(null); setError(null); setView('idle')
    } catch { /* canvas unavailable: ignore */ }
  }

  function clear() {
    setPreview(null)
    setResult(null); setError(null); setView('idle')
    if (inputRef.current) inputRef.current.value = ''
  }

  async function runScan() {
    if (!photo || view === 'scanning') return
    setView('scanning'); setError(null); setResult(null)
    const started = Date.now()
    try {
      const form = new FormData()
      form.append('file', photo.file)
      const data = await api.scan(form)
      // Let the scan animation play for at least a moment, even on a fast server
      const wait = 900 - (Date.now() - started)
      if (wait > 0) await new Promise(r => setTimeout(r, wait))
      setResult(data); setView('result')
    } catch (err) {
      setError(describeError(err, "Your photo wasn't uploaded. Check your connection and try again."))
      setView('error')
    }
  }

  const scanning = view === 'scanning'
  const r = result
  const days = r ? (r.days ?? daysUntil(r.expiry)) : null
  const status = r ? statusFor(r.status, r.expiry, days) : 'unknown'
  const ingredients = r?.ingredients?.length ? r.ingredients.map(displayName).join(' + ') : ''

  return (
    <div className={s.page}>
      {!photo ? (
        <div
          role="button" tabIndex={0} aria-label="Upload a medicine photo"
          className={`${s.drop} ${dragOver ? s.dropOver : ''}`}
          onClick={() => inputRef.current?.click()}
          onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); inputRef.current?.click() } }}
          onDragOver={e => { e.preventDefault(); setDragOver(true) }}
          onDragLeave={() => setDragOver(false)}
          onDrop={e => { e.preventDefault(); setDragOver(false); takeFile(e.dataTransfer.files?.[0]) }}
        >
          <span className={`icon-tile tone-acc ${s.dropIcon}`}><Icon name="camera" size={30} /></span>
          <div className={s.dropTitle}>Drop a photo of the strip here</div>
          <div className={s.dropSub}>or <span className={s.dropLink}>choose a file</span> · JPG or PNG</div>
          <div className={s.dropTip}>Tip: photograph the edge where the expiry is printed.</div>
        </div>
      ) : (
        <div className={s.stage}>
          <div className={`${s.photoCard} ${scanning ? s.photoScanning : ''}`}>
            <img src={photo.url} alt="Your medicine photo" className={s.photo} />
            {scanning && (
              <>
                <div className={s.tint} />
                <div className={s.laser} />
                <span className={s.reading}><span className={s.readingDot} />Reading label…</span>
              </>
            )}
            {!scanning && (
              <button type="button" className={s.clear} aria-label="Remove photo" onClick={clear}>
                <Icon name="close" size={14} stroke={2.4} />Clear
              </button>
            )}
          </div>
        </div>
      )}
      <input ref={inputRef} type="file" accept="image/*" capture="environment" hidden
             onChange={e => takeFile(e.target.files?.[0])} />

      <div className={s.samples}>
        <span className={s.samplesLabel}>Try a sample:</span>
        {SAMPLES.map(sm => (
          <button key={sm.id} type="button" disabled={scanning}
                  className={`${s.sample} ${photo?.sampleId === sm.id ? s.sampleOn : ''}`}
                  onClick={() => pickSample(sm)}>
            {sm.label}
          </button>
        ))}
      </div>

      <button type="button" className="btn btn-primary btn-lg btn-block" disabled={!photo || scanning} onClick={runScan}>
        <Icon name="scan" size={18} stroke={2} />{scanning ? 'Scanning…' : 'Scan medicine'}
      </button>

      <div aria-live="polite" className={s.out}>
        {view === 'error' && error && (
          <ErrorAlert title={error.title} onRetry={photo ? runScan : undefined}>{error.text}</ErrorAlert>
        )}

        {view === 'result' && r && (
          <article className={`${s.result} rise`}>
            <div className={s.resultBar} style={{ background: BAR[status] }} />
            <div className={s.resultBody}>
              <div className={s.resultTop}>
                <div>
                  <div className="caps" style={{ marginBottom: 4 }}>Detected medicine</div>
                  <div className={r.name ? s.name : s.nameMuted}>{r.name ? displayName(r.name) : "Couldn't read the name"}</div>
                  {ingredients && <div className={s.ing}>{ingredients}</div>}
                  {r.guessed && <div className={s.guess}>Best guess from the label. It isn't in our medicine database.</div>}
                </div>
                <StatusBadge status={status} />
              </div>

              <div className={s.expiryBox}>
                <span className={s.expiryIcon}><Icon name="calendar" size={20} /></span>
                <div>
                  <div className={s.expiryLabel}>Expiry date</div>
                  <div className={r.expiry ? s.expiry : `${s.expiry} ${s.expiryMuted}`}>
                    {r.expiry ? formatExpiry(r.expiry) : 'Not found'}
                  </div>
                  <div className={s.days}>{daysText(status, days)}</div>
                </div>
                {r.minAge != null && <span className={`badge badge-age ${s.ageBadge}`}>Not for under {r.minAge}s</span>}
              </div>

              {status === 'expired' && (
                <WarnList items={['Expired medicine may not work and should be disposed of at a pharmacy.']} />
              )}
              <TagGroup label="Used for" items={r.treats} variant="tag-pri" />
              {r.warnings?.length > 0 && (
                <div className={s.stack6}>
                  <span className="caps">Warnings</span>
                  <WarnList items={r.warnings} />
                </div>
              )}

              {r.ocr_text && (
                <details className={s.ocr}>
                  <summary>Text we read from the photo</summary>
                  <pre>{r.ocr_text}</pre>
                </details>
              )}

              <div className={s.actions}>
                <button type="button" className="btn btn-ghost" onClick={clear}>Scan another</button>
                {r.name && (
                  <button type="button" className="btn btn-outline"
                          onClick={() => navigate('/check', { state: { medicine: displayName(r.name) } })}>
                    Safety check<Icon name="arrow" size={15} stroke={2.2} />
                  </button>
                )}
              </div>
            </div>
          </article>
        )}
        {view === 'result' && <Disclaimer />}
      </div>
    </div>
  )
}