/** Expiry helpers shared by Scan and History. */

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
  'August', 'September', 'October', 'November', 'December']

/** "03/2028" | "3-28" | "2028-03" -> { month: 3, year: 2028 } or null */
export function parseExpiry(str) {
  if (!str) return null
  const t = String(str).trim()
  let m = t.match(/^(\d{4})[-/.](\d{1,2})/)            // 2028-03 or 2028-03-31
  if (m) return valid(+m[2], +m[1])
  m = t.match(/^(\d{1,2})[-/.](\d{2,4})$/)              // 03/2028 or 03/28
  if (m) return valid(+m[1], m[2].length === 2 ? 2000 + +m[2] : +m[2])
  return null
}
function valid(month, year) {
  return month >= 1 && month <= 12 && year > 1990 && year < 2100 ? { month, year } : null
}

/** "03/2028" -> "March 2028" (falls back to the raw text) */
export function formatExpiry(str, short = false) {
  const p = parseExpiry(str)
  if (!p) return str || ''
  const name = MONTHS[p.month - 1]
  return `${short ? name.slice(0, 3) : name} ${p.year}`
}

/** Days until the end of the expiry month (negative = expired). */
export function daysUntil(str) {
  const p = parseExpiry(str)
  if (!p) return null
  const end = new Date(p.year, p.month, 0, 23, 59, 59)
  return Math.ceil((end - new Date()) / 86400000)
}

/** Backend status, or worked out locally if the backend couldn't tell. */
export function statusFor(status, expiry, days) {
  if (status && status !== 'unknown') return status
  const d = days ?? daysUntil(expiry)
  if (d == null) return 'unknown'
  if (d < 0) return 'expired'
  if (d <= 90) return 'expiring_soon'
  return 'valid'
}

/** Plain-language line under the expiry date. */
export function daysText(status, days) {
  if (status === 'unknown' || days == null) {
    return "Retake the photo in good light, focused on the strip's edge."
  }
  const months = Math.round(Math.abs(days) / 30.4)
  if (status === 'expired') {
    const ago = Math.abs(days) < 60 ? `${Math.abs(days)} days` : `${months} months`
    return `Expired ${ago} ago. Don't use it.`
  }
  if (status === 'expiring_soon') return `${days} days left. Use it up or replace soon.`
  return days > 90 ? `About ${months} months left` : `${days} days left`
}
