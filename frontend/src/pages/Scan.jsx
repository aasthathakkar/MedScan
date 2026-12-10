import { useState, useRef, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import api from '../api/client'
import Icon from '../components/icons'
import { ErrorAlert, WarnList, TagGroup, StatusBadge, Disclaimer, displayName, describeError } from '../components/UI'
import { SAMPLES, renderSample } from '../lib/sampleStrips'
import { formatExpiry, daysUntil, statusFor, daysText } from '../lib/expiry'
import s from './Scan.module.css'

const MAX_BYTES = 25 * 1024 * 1024      // what we accept from the person
const UPLOAD_MAX_SIDE = 1800              // what we send: plenty for reading a label
const UPLOAD_SHRINK_ABOVE = 1.5 * 1024 * 1024

/**
 * Phone photos are often 3 to 10 MB; the server (AWS Lambda) takes at most
 * 6 MB per request, and OCR doesn't need 12 megapixels. Shrink big photos to
 * a JPEG of at most 1800 px on the long side (usually 300 to 600 KB), keeping
 * the phone's rotation. Small images and failures fall back to the original.
 */
async function prepareForUpload(file) {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, UPLOAD_MAX_SIDE / Math.max(bitmap.width, bitmap.height))
    if (scale === 1 && file.size <= UPLOAD_SHRINK_ABOVE) { bitmap.close?.(); return file }
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    bitmap.close?.()
    const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', 0.88))
    if (!blob || blob.size >= file.size) return file
    return new File([blob], (file.name || 'photo').replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' })
  } catch {
    return file
  }
}
const BAR = { valid: 'var(--ok)', expiring_soon: 'var(--warn)', expired: 'var(--bad)', unknown: 'var(--grey)' }

// Google Maps search works in every country, so it helps people abroad too
const PHARMACY_URL = 'https://www.google.com/maps/search/?api=1&query=pharmacy%20near%20me'

// Icon and colour for each kind of advice the backend sends
const ADVICE = {
  stop:         { icon: 'alert',   tone: 'bad' },
  prescription: { icon: 'doctor',  tone: 'info' },
  caution:      { icon: 'warning', tone: 'warn' },
  photo:        { icon: 'camera',  tone: 'grey' },
  pharmacist:   { icon: 'info',    tone: 'pri' },
  check:        { icon: 'safety',  tone: 'pri' },
}

/** Title and the line under it, depending on how sure we are. */
function heading(r) {
  const contains = r.ingredientDetails.length
    ? r.ingredientDetails.map(d => displayName(d.name) + (d.strength ? ` ${d.strength}` : '')).join(' + ')
    : r.ingredients.map(displayName).join(' + ')
  if (r.foundBy === 'label') {
    // Show the brand printed on the strip when we have it, and what's in it
    const brand = r.labelName && !r.ingredients.some(i => r.labelName.toLowerCase().includes(i))
      ? r.labelName : null
    return { title: brand || displayName(r.name), sub: contains ? `Contains ${contains}` : '' }
  }
  if (r.foundBy === 'none') {
    return { title: r.labelName || r.name || null,
             sub: "We couldn't tell what this medicine is from the photo." }
  }
  const title = r.name ? displayName(r.name) : null
  const only = r.ingredientDetails.length === 1 ? r.ingredientDetails[0] : null
  if (only && displayName(only.name) === title) {
    // "Paracetamol" over "Paracetamol 650 mg" says the same thing twice
    return { title, sub: only.strength ? `Strength: ${only.strength}` : '' }
  }
  return { title, sub: contains }
}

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
      setError({ title: 'Photo too large', text: 'Please use an image under 25 MB.' })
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
      form.append('file', await prepareForUpload(photo.file))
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
  const head = r ? heading(r) : null
  // For the safety check, the ingredient is more useful than an unknown brand
  const checkName = !r || r.foundBy === 'none' ? null
    : r.foundBy === 'label' ? displayName(r.ingredients[0]) : (r.name && displayName(r.name))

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
                  <div className="caps" style={{ marginBottom: 4 }}>
                    {r.foundBy === 'label' ? 'Identified from the label' : 'Detected medicine'}
                  </div>
                  <div className={head.title ? s.name : s.nameMuted}>{head.title || "Couldn't read the name"}</div>
                  {head.sub && <div className={s.ing}>{head.sub}</div>}
                  {r.rxOnly && <span className={`badge badge-rx ${s.rxBadge}`}>Prescription only</span>}
                </div>
                <StatusBadge status={status} />
              </div>

              {r.summary && <p className={s.summary}>{r.summary}</p>}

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

              <TagGroup label={{ label: 'Usually used for', none: 'The label mentions' }[r.foundBy] || 'Used for'}
                        items={r.foundBy === 'database' ? r.treats : r.likelyUses} variant="tag-pri" />

              {r.advice.length > 0 && (
                <div className={s.stack6}>
                  <span className="caps">What to do</span>
                  <ul className={s.advice}>
                    {r.advice.map((a, i) => {
                      const look = ADVICE[a.kind] || ADVICE.check
                      return (
                        <li key={i} className={s.adviceRow} data-tone={look.tone}>
                          <Icon name={look.icon} size={17} stroke={2} />
                          <span>{a.text}</span>
                        </li>
                      )
                    })}
                  </ul>
                  <a className={`btn btn-outline ${s.pharmacy}`} href={PHARMACY_URL} target="_blank" rel="noreferrer">
                    <Icon name="search" size={16} stroke={2} />Find a pharmacy near me
                  </a>
                </div>
              )}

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
                {checkName && (
                  <button type="button" className="btn btn-outline"
                          onClick={() => navigate('/check', { state: { medicine: checkName } })}>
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