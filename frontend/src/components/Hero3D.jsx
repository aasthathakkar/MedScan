/**
 * Home-page 3D hero: a blister strip of capsules that floats, turns slowly
 * and leans toward the pointer (three.js / WebGL).
 *
 * three.js is loaded on demand, so it never slows the other pages. If WebGL
 * isn't available, or the user prefers reduced motion, a CSS-only tilted
 * strip is shown instead.
 */

import { useEffect, useRef, useState } from 'react'
import { useReducedMotion } from '../lib/theme'
import s from './Hero3D.module.css'

function buildScene(THREE, el) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1))
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.1
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.domElement.className = s.canvas
  el.appendChild(renderer.domElement)

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50)
  camera.position.set(0, 0.9, 8)
  camera.lookAt(0, 0, 0)
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8fb3a8, 1.25))
  const key = new THREE.DirectionalLight(0xffffff, 2.4); key.position.set(3, 4, 6); scene.add(key)
  const rim = new THREE.DirectionalLight(0xC07A2C, 1.6); rim.position.set(-5, 2, -4); scene.add(rim)
  const fill = new THREE.DirectionalLight(0x4cc0ac, 0.9); fill.position.set(-4, -3, 3); scene.add(fill)

  // --- foil strip: rounded rectangle with a printed texture
  const W = 3.4, H = 1.6, R = 0.2
  const sh = new THREE.Shape()
  sh.moveTo(-W / 2 + R, -H / 2); sh.lineTo(W / 2 - R, -H / 2); sh.quadraticCurveTo(W / 2, -H / 2, W / 2, -H / 2 + R)
  sh.lineTo(W / 2, H / 2 - R); sh.quadraticCurveTo(W / 2, H / 2, W / 2 - R, H / 2); sh.lineTo(-W / 2 + R, H / 2)
  sh.quadraticCurveTo(-W / 2, H / 2, -W / 2, H / 2 - R); sh.lineTo(-W / 2, -H / 2 + R); sh.quadraticCurveTo(-W / 2, -H / 2, -W / 2 + R, -H / 2)
  const stripGeo = new THREE.ExtrudeGeometry(sh, { depth: 0.05, bevelEnabled: true, bevelThickness: 0.015, bevelSize: 0.02, bevelSegments: 3, curveSegments: 10 })
  stripGeo.translate(0, 0, -0.025)

  const cv = document.createElement('canvas'); cv.width = 1024; cv.height = 482
  const cx = cv.getContext('2d')
  const gr = cx.createLinearGradient(0, 0, 1024, 482)
  gr.addColorStop(0, '#dfe6e3'); gr.addColorStop(0.4, '#f7f9f8'); gr.addColorStop(0.65, '#cbd5d2'); gr.addColorStop(1, '#eef2f1')
  cx.fillStyle = gr; cx.fillRect(0, 0, 1024, 482)
  cx.strokeStyle = 'rgba(80,100,95,.35)'; cx.setLineDash([6, 8]); cx.lineWidth = 2
  ;[256, 512, 768].forEach(x => { cx.beginPath(); cx.moveTo(x, 0); cx.lineTo(x, 482); cx.stroke() })
  cx.beginPath(); cx.moveTo(0, 241); cx.lineTo(1024, 241); cx.stroke()
  // Same strip as the "Example" card and the Dolo 650 sample on the Scan page
  cx.setLineDash([]); cx.fillStyle = '#116A5E'; cx.textAlign = 'center'
  for (let i = 0; i < 4; i++) {
    cx.font = '700 24px "Hanken Grotesk", sans-serif'; cx.fillText('DOLO 650', 128 + i * 256, 36)
    cx.font = '600 19px "Hanken Grotesk", sans-serif'; cx.fillText('EXP 03/2028', 128 + i * 256, 466)
  }
  const tex = new THREE.CanvasTexture(cv)
  tex.colorSpace = THREE.SRGBColorSpace; tex.repeat.set(1 / W, 1 / H); tex.offset.set(0.5, 0.5)
  const stripMat = new THREE.MeshStandardMaterial({ map: tex, metalness: 0.35, roughness: 0.32 })
  const group = new THREE.Group()
  group.add(new THREE.Mesh(stripGeo, stripMat))

  // --- clear plastic domes and two-tone capsules
  const domeGeo = new THREE.CapsuleGeometry(0.24, 0.34, 8, 24); domeGeo.rotateZ(Math.PI / 2)
  const p = domeGeo.attributes.position
  for (let i = 0; i < p.count; i++) if (p.getZ(i) < 0) p.setZ(i, 0)
  domeGeo.scale(1, 1, 1.4); domeGeo.computeVertexNormals()
  const domeMat = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.05, metalness: 0, transparent: true, opacity: 0.3, clearcoat: 1, clearcoatRoughness: 0.05, depthWrite: false })
  const teal = new THREE.MeshPhysicalMaterial({ color: 0x116A5E, roughness: 0.3, clearcoat: 0.8, clearcoatRoughness: 0.2 })
  const amber = new THREE.MeshPhysicalMaterial({ color: 0xC07A2C, roughness: 0.3, clearcoat: 0.8, clearcoatRoughness: 0.2 })
  const bodyGeo = new THREE.CapsuleGeometry(0.15, 0.2, 8, 20); bodyGeo.rotateZ(Math.PI / 2)
  const capGeo = new THREE.CapsuleGeometry(0.155, 0.17, 8, 20); capGeo.rotateZ(Math.PI / 2)
  const holeGeo = new THREE.CircleGeometry(0.2, 24)
  const holeMat = new THREE.MeshStandardMaterial({ color: 0x8e9c98, roughness: 0.8, metalness: 0.2 })
  const makeCapsule = () => {
    const g = new THREE.Group()
    const a = new THREE.Mesh(bodyGeo, teal); a.position.x = -0.1
    const b = new THREE.Mesh(capGeo, amber); b.position.x = 0.11
    g.add(a, b)
    return g
  }
  const xs = [-1.2, -0.4, 0.4, 1.2], ys = [0.38, -0.38]
  let idx = 0
  ys.forEach(y => xs.forEach(x => {
    if (idx++ === 6) {          // one empty pocket, already taken
      const hole = new THREE.Mesh(holeGeo, holeMat)
      hole.scale.set(1.6, 0.9, 1); hole.position.set(x, y, 0.042); group.add(hole)
      return
    }
    const d = new THREE.Mesh(domeGeo, domeMat); d.position.set(x, y, 0.04); d.renderOrder = 2; group.add(d)
    const c = makeCapsule(); c.position.set(x, y, 0.2); c.rotation.x = (Math.random() - 0.5) * 0.3; group.add(c)
  }))
  group.position.x = -0.35
  scene.add(group)
  const loose1 = makeCapsule(); loose1.scale.setScalar(1.5); loose1.position.set(2.1, 0.95, 0.6); scene.add(loose1)
  const loose2 = makeCapsule(); loose2.scale.setScalar(1.3); loose2.position.set(-2.0, -0.95, 0.9); scene.add(loose2)

  // --- soft contact shadow
  const scv = document.createElement('canvas'); scv.width = scv.height = 128
  const sx = scv.getContext('2d')
  const rg = sx.createRadialGradient(64, 64, 4, 64, 64, 64)
  rg.addColorStop(0, 'rgba(10,40,35,.45)'); rg.addColorStop(1, 'rgba(10,40,35,0)')
  sx.fillStyle = rg; sx.fillRect(0, 0, 128, 128)
  const shadowTex = new THREE.CanvasTexture(scv)
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(4.6, 1.4), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }))
  shadow.rotation.x = -Math.PI / 2; shadow.position.set(-0.35, -1.3, 0); scene.add(shadow)

  // --- pointer parallax, resize, animation
  const m = { x: 0, y: 0, tx: 0, ty: 0 }
  const onMove = e => {
    const r = el.getBoundingClientRect()
    m.tx = Math.max(-1, Math.min(1, ((e.clientX - r.left) / r.width - 0.5) * 2))
    m.ty = Math.max(-1, Math.min(1, ((e.clientY - r.top) / r.height - 0.5) * 2))
  }
  window.addEventListener('pointermove', onMove)
  const resize = () => {
    const w = el.clientWidth, h = el.clientHeight
    if (!w || !h) return
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.position.z = w / h < 1.15 ? 10 : 8
    camera.updateProjectionMatrix()
  }
  const ro = new ResizeObserver(resize); ro.observe(el); resize()

  const t0 = performance.now()
  let raf = 0
  let visible = true
  const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting })
  io.observe(el)
  const tick = () => {
    raf = requestAnimationFrame(tick)
    if (!visible || document.hidden) return   // don't burn battery off-screen
    const t = (performance.now() - t0) / 1000
    m.x += (m.tx - m.x) * 0.05; m.y += (m.ty - m.y) * 0.05
    group.rotation.y = -0.3 + Math.sin(t * 0.32) * 0.55 + m.x * 0.4
    group.rotation.x = -0.22 + Math.sin(t * 0.25) * 0.08 + m.y * 0.22
    group.rotation.z = 0.1 + m.x * 0.05
    // Strip sits up and to the left so the 'Example' card has the bottom-right corner
    group.position.y = 0.22 + Math.sin(t * 0.9) * 0.07
    shadow.material.opacity = 0.85 - (group.position.y - 0.22) * 1.5
    loose1.rotation.set(t * 0.5, t * 0.35, 0.4); loose1.position.y = 0.95 + Math.sin(t * 1.1) * 0.1
    loose2.rotation.set(-t * 0.4, t * 0.3, -0.3); loose2.position.y = -0.95 + Math.sin(t * 0.8 + 1) * 0.1
    renderer.render(scene, camera)
  }
  tick()

  return () => {
    cancelAnimationFrame(raf)
    ro.disconnect(); io.disconnect()
    window.removeEventListener('pointermove', onMove)
    scene.traverse(o => {
      o.geometry?.dispose?.()
      const mats = Array.isArray(o.material) ? o.material : o.material ? [o.material] : []
      mats.forEach(mt => { mt.map?.dispose?.(); mt.dispose?.() })
    })
    renderer.dispose()
    renderer.domElement.remove()
  }
}

function webglAvailable() {
  try {
    const c = document.createElement('canvas')
    return Boolean(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')))
  } catch { return false }
}

/** CSS-only stand-in: a tilted strip with seven capsules and one empty pocket. */
function FallbackStrip() {
  return (
    <div className={s.fallback} role="img" aria-label="A blister strip of capsules">
      <div className={s.fbShadow} />
      <div className={s.fbStrip}>
        {Array.from({ length: 8 }, (_, i) => (
          <div key={i} className={i === 6 ? s.fbEmpty : s.fbDome}>
            {i !== 6 && <span className={s.fbPill} />}
          </div>
        ))}
      </div>
    </div>
  )
}

export default function Hero3D() {
  const reduced = useReducedMotion()
  const [failed, setFailed] = useState(() => !webglAvailable())
  const ref = useRef(null)

  useEffect(() => {
    if (reduced || failed || !ref.current) return
    let cleanup = null
    let cancelled = false
    import('three')
      .then(THREE => {
        if (cancelled || !ref.current) return
        try { cleanup = buildScene(THREE, ref.current) } catch { setFailed(true) }
      })
      .catch(() => { if (!cancelled) setFailed(true) })
    return () => { cancelled = true; cleanup?.() }
  }, [reduced, failed])

  if (reduced || failed) return <FallbackStrip />
  return <div ref={ref} className={s.stage} role="img" aria-label="A blister strip of capsules floating and slowly turning" />
}