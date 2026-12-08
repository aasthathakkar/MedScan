/**
 * Sample medicine strips for the Scan page.
 *
 * Each sample is drawn on a canvas and sent to the real /scan endpoint as a
 * PNG, so trying a sample exercises the actual OCR — nothing is faked.
 */

export const SAMPLES = [
  { id: 'dolo',      label: 'Dolo 650',       brand: 'DOLO 650',       line: 'Paracetamol Tablets IP 650 mg',            exp: 'EXP 03/2028', mfg: 'MFG 04/2025' },
  { id: 'crocin',    label: 'Crocin Advance', brand: 'CROCIN ADVANCE', line: 'Paracetamol Tablets IP 500 mg',            exp: 'EXP 01/2027', mfg: 'MFG 02/2024' },
  { id: 'combiflam', label: 'Combiflam',      brand: 'COMBIFLAM',      line: 'Ibuprofen 400 mg + Paracetamol 325 mg',    exp: 'EXP 08/2025', mfg: 'MFG 09/2023' },
  { id: 'blurry',    label: 'Blurry photo',   brand: 'DOLO 650',       line: 'Paracetamol Tablets IP 650 mg',            exp: 'EXP 03/2028', mfg: 'MFG 04/2025', blur: 7 },
]

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

/** Draws the sample and resolves to { file, url } (a PNG File and an object URL). */
export function renderSample(sample) {
  const W = 1200, H = 750
  const cv = document.createElement('canvas')
  cv.width = W; cv.height = H
  const ctx = cv.getContext('2d')

  // table surface
  const bg = ctx.createRadialGradient(W * 0.3, H * 0.2, 40, W * 0.5, H * 0.5, W * 0.8)
  bg.addColorStop(0, '#E9E1D3'); bg.addColorStop(1, '#B9AE9C')
  ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H)

  if (sample.blur) ctx.filter = `blur(${sample.blur}px)`

  // foil strip
  const sx = 110, sy = 120, sw = 980, sh = 510
  ctx.save()
  ctx.shadowColor = 'rgba(40,30,10,.45)'; ctx.shadowBlur = 40; ctx.shadowOffsetY = 18
  const foil = ctx.createLinearGradient(sx, sy, sx + sw, sy + sh)
  foil.addColorStop(0, '#E1E7E5'); foil.addColorStop(0.36, '#F8FAF9'); foil.addColorStop(0.64, '#C7D1CE'); foil.addColorStop(1, '#EDF1F0')
  ctx.fillStyle = foil; roundRect(ctx, sx, sy, sw, sh, 28); ctx.fill()
  ctx.restore()

  // top print line
  ctx.fillStyle = '#0E5A50'
  ctx.font = '700 46px "Hanken Grotesk", Arial, sans-serif'
  ctx.textBaseline = 'middle'
  ctx.fillText(sample.brand, sx + 40, sy + 52)
  ctx.font = '600 30px "Public Sans", Arial, sans-serif'
  ctx.fillStyle = '#17302B'
  ctx.textAlign = 'right'
  ctx.fillText(sample.line, sx + sw - 40, sy + 54)
  ctx.textAlign = 'left'

  // blister pockets: 4 x 2, one already used
  const cols = 4, rows = 2, px0 = sx + 70, py0 = sy + 120, pw = 180, ph = 110, gx = 50, gy = 40
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const x = px0 + c * (pw + gx), y = py0 + r * (ph + gy)
      const empty = r === 1 && c === 2
      const dome = ctx.createRadialGradient(x + pw * 0.35, y + ph * 0.3, 4, x + pw / 2, y + ph / 2, pw * 0.6)
      if (empty) { dome.addColorStop(0, '#9AA7A3'); dome.addColorStop(1, '#B9C3C0') }
      else { dome.addColorStop(0, 'rgba(255,255,255,.95)'); dome.addColorStop(0.6, 'rgba(255,255,255,.35)'); dome.addColorStop(1, 'rgba(200,210,207,.55)') }
      ctx.fillStyle = dome; roundRect(ctx, x, y, pw, ph, ph / 2); ctx.fill()
      if (!empty) {
        const cx = x + pw * 0.12, cy = y + ph * 0.23, cw = pw * 0.76, ch = ph * 0.54
        ctx.save(); roundRect(ctx, cx, cy, cw, ch, ch / 2); ctx.clip()
        ctx.fillStyle = '#116A5E'; ctx.fillRect(cx, cy, cw * 0.48, ch)
        ctx.fillStyle = '#C07A2C'; ctx.fillRect(cx + cw * 0.48, cy, cw * 0.52, ch)
        ctx.fillStyle = 'rgba(255,255,255,.3)'; ctx.fillRect(cx, cy + 4, cw, ch * 0.18)
        ctx.restore()
      }
    }
  }

  // batch / expiry print on the edge, where it is on real strips
  ctx.fillStyle = '#0E5A50'
  ctx.font = '700 42px "Hanken Grotesk", Arial, sans-serif'
  ctx.fillText(sample.mfg, sx + 40, sy + sh - 48)
  ctx.textAlign = 'right'
  ctx.fillText(sample.exp, sx + sw - 40, sy + sh - 48)
  ctx.textAlign = 'left'
  ctx.filter = 'none'

  return new Promise((resolve, reject) => {
    cv.toBlob(blob => {
      if (!blob) { reject(new Error('Could not draw the sample.')); return }
      const file = new File([blob], `sample-${sample.id}.png`, { type: 'image/png' })
      resolve({ file, url: URL.createObjectURL(blob) })
    }, 'image/png')
  })
}
