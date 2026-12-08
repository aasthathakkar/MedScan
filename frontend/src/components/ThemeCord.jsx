/**
 * The pull-cord light/dark switch from the MedScan design.
 *
 * Drag the bead down past halfway (or tap it, or press Space/Enter while it
 * has focus) and the theme flips with a circle reveal that grows from the
 * bead. The cord sways gently and springs back. With "reduce motion" on,
 * it just switches.
 */

import { useEffect, useRef } from 'react'
import { getTheme, setTheme, useTheme } from '../lib/theme'
import s from './ThemeCord.module.css'

const reducedMotion = () =>
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

let audioCtx = null
function playClick() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext
    if (!AC) return
    const ctx = audioCtx || (audioCtx = new AC())
    const t = ctx.currentTime
    // short filtered noise burst = the "click" of a light switch
    const buf = ctx.createBuffer(1, ctx.sampleRate * 0.03, ctx.sampleRate)
    const ch = buf.getChannelData(0)
    for (let i = 0; i < ch.length; i++) ch[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / ch.length, 4)
    const src = ctx.createBufferSource(); src.buffer = buf
    const bp = ctx.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = 2400; bp.Q.value = 1.2
    const g = ctx.createGain(); g.gain.value = 0.22
    src.connect(bp).connect(g).connect(ctx.destination); src.start(t)
    // plus a low "thunk"
    const o = ctx.createOscillator()
    o.frequency.setValueAtTime(180, t); o.frequency.exponentialRampToValueAtTime(70, t + 0.06)
    const og = ctx.createGain()
    og.gain.setValueAtTime(0.12, t); og.gain.exponentialRampToValueAtTime(0.001, t + 0.08)
    o.connect(og).connect(ctx.destination); o.start(t); o.stop(t + 0.09)
  } catch { /* sound is optional */ }
}

function toggleTheme(bead) {
  const next = getTheme() === 'dark' ? 'light' : 'dark'
  playClick()
  const apply = () => setTheme(next)
  if (!document.startViewTransition || reducedMotion()) { apply(); return }

  const b = bead?.getBoundingClientRect() ?? { left: innerWidth - 40, top: 80, width: 16, height: 28 }
  const x = b.left + b.width / 2
  const y = b.top + b.height / 2
  const vt = document.startViewTransition(apply)
  vt.ready.then(() => {
    const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))
    document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
      { duration: 700, easing: 'cubic-bezier(.2,.8,.2,1)', pseudoElement: '::view-transition-new(root)' },
    )
  }).catch(() => {})
}

export default function ThemeCord() {
  const theme = useTheme()
  const wrapRef = useRef(null)
  const pathRef = useRef(null)
  const beadRef = useRef(null)
  const cord = useRef({ y: 0, v: 0, ang: 0, av: 0, drag: false, dragAng: 0, last: 0, maxD: 0, sx: 0, sy: 0, busy: false })

  // Spring + sway animation loop
  useEffect(() => {
    let raf
    const loop = () => {
      const c = cord.current
      const now = performance.now()
      const dt = Math.min(0.032, (now - (c.last || now)) / 1000)
      c.last = now
      const red = reducedMotion()
      if (!c.drag) {
        if (red) { c.y = 0; c.v = 0 }
        else {
          const a = -460 * c.y - 15 * c.v
          c.v += a * dt; c.y += c.v * dt
          if (c.y < -16) { c.y = -16; c.v = 0 }
        }
      }
      const t = now / 1000
      const target = c.drag ? c.dragAng : (red ? 0 : Math.sin(t * 1.25) * 1.6 + Math.sin(t * 0.47) * 0.9)
      if (red && !c.drag) { c.ang = 0; c.av = 0 }
      else {
        const aa = -70 * (c.ang - target) - 6 * c.av
        c.av += aa * dt; c.ang += c.av * dt
      }
      if (wrapRef.current) wrapRef.current.style.transform = `rotate(${c.ang.toFixed(2)}deg)`
      if (pathRef.current) pathRef.current.setAttribute('d', `M14 0 L14 ${(74 + c.y).toFixed(1)}`)
      if (beadRef.current) beadRef.current.style.transform = `translateY(${c.y.toFixed(1)}px)`
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [])

  function tapPull() {
    const c = cord.current
    if (reducedMotion()) { toggleTheme(beadRef.current); return }
    if (c.busy) return
    c.busy = true; c.drag = true; c.dragAng = 0
    const start = performance.now()
    const from = c.y
    const step = () => {
      const p = Math.min(1, (performance.now() - start) / 160)
      c.y = from + (54 - from) * (1 - Math.pow(1 - p, 3))
      if (p < 1) requestAnimationFrame(step)
      else { c.drag = false; c.busy = false; c.v = 0; c.av += 20; toggleTheme(beadRef.current) }
    }
    requestAnimationFrame(step)
  }

  function onDown(e) {
    const c = cord.current
    if (c.busy) return
    e.preventDefault()
    try { e.currentTarget.setPointerCapture(e.pointerId) } catch { /* old browsers */ }
    Object.assign(c, { drag: true, sx: e.clientX, sy: e.clientY, maxD: 0, v: 0 })
    e.currentTarget.style.cursor = 'grabbing'
  }
  function onMove(e) {
    const c = cord.current
    if (!c.drag || c.busy) return
    const d = Math.max(0, e.clientY - c.sy)
    c.maxD = Math.max(c.maxD, Math.hypot(e.clientX - c.sx, e.clientY - c.sy))
    c.y = 82 * (1 - Math.exp(-d / 95))   // gets harder to pull the further you go
    c.dragAng = Math.max(-12, Math.min(12, -(e.clientX - c.sx) * 0.15))
  }
  function onUp(e) {
    const c = cord.current
    if (!c.drag || c.busy) return
    c.drag = false; c.dragAng = 0
    e.currentTarget.style.cursor = 'grab'
    if (c.maxD < 5) { tapPull(); return }
    if (c.y > 40) { toggleTheme(beadRef.current); c.av += (Math.random() > 0.5 ? 1 : -1) * 26 }
  }
  function onKey(e) {
    if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); tapPull() }
  }

  const dark = theme === 'dark'
  return (
    <div ref={wrapRef} className={s.wrap}>
      <svg width="28" height="200" className={s.svg} aria-hidden="true">
        <path ref={pathRef} d="M14 0 L14 74" stroke="var(--cord)" strokeWidth="1.5" fill="none" strokeLinecap="round" />
      </svg>
      <button
        ref={beadRef}
        type="button"
        role="switch"
        aria-checked={dark}
        aria-label="Dark mode"
        title={dark ? 'Pull for light mode' : 'Pull for dark mode'}
        className={s.bead}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
        onKeyDown={onKey}
      >
        <span className={s.shine} />
      </button>
    </div>
  )
}
