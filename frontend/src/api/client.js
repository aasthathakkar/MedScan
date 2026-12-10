/**
 * API client for Medicine Advisor.
 *
 * Attaches the Supabase access token to every request that needs auth
 * (/symptoms, /scan, /history). Public routes (/check, /medicines) work
 * without a token.
 */

import { getAccessToken } from '../lib/Supabase'
import {
  MEDICINES,
  HISTORY_DATA,
  mockSymptomSearch,
  mockScan,
  mockCheck,
} from './mock.js'

// ---------------------------------------------------------------------------
// Mock layer (local dev without backend)
// ---------------------------------------------------------------------------

function mockRoute(method, endpoint, body) {
  return new Promise(resolve => {
    setTimeout(() => {
      if (method === 'GET'  && endpoint === '/medicines') return resolve(MEDICINES)
      if (method === 'GET'  && endpoint === '/history')   return resolve(HISTORY_DATA)
      if (method === 'POST' && endpoint === '/symptoms')  return resolve({ results: mockSymptomSearch(body?.text || '') })
      if (method === 'POST' && endpoint === '/scan')      return resolve(mockScan())
      if (method === 'POST' && endpoint === '/check')     return resolve(mockCheck(body?.medicine || '', body?.other_medicines || []))
      resolve({})
    }, 200 + Math.random() * 300)
  })
}

// ---------------------------------------------------------------------------
// Real API layer
// ---------------------------------------------------------------------------

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const USE_MOCK  = !import.meta.env.VITE_API_URL && import.meta.env.DEV

// Routes that require a logged-in user
const AUTH_REQUIRED = ['/symptoms', '/scan', '/history']

async function request(method, endpoint, body) {
  if (USE_MOCK) return mockRoute(method, endpoint, body)

  const url = `${API_BASE}${endpoint}`
  const headers = {}

  // Attach Bearer token for protected endpoints
  const needsAuth = AUTH_REQUIRED.some(r => endpoint.startsWith(r))
  if (needsAuth) {
    const token = await getAccessToken()
    if (token) headers['Authorization'] = `Bearer ${token}`
  }

  let fetchBody
  if (body instanceof FormData) {
    fetchBody = body
  } else if (body) {
    headers['Content-Type'] = 'application/json'
    fetchBody = JSON.stringify(body)
  }

  const res = await fetch(url, { method, headers, body: fetchBody })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || err.message || `Request failed (${res.status})`)
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Normalization helpers (shapes unchanged from before)
// ---------------------------------------------------------------------------

function normalizeSymptoms(data) {
  const raw = data?.matches || data?.results || []
  return {
    results: raw.map(m => ({
      name:         m.name       || m.medicine || '',
      confidence:   m.confidence ?? 0,
      forCondition: (m.for_conditions || (m.for_condition ? [m.for_condition] : [])).join(' and ') || null,
      // Which of the person's symptoms it helps with / doesn't (new backend only)
      covers:       m.covers || [],
      misses:       m.misses || [],
      lowSignal:    Boolean(m.low_signal),
      rxOnly:       Boolean(m.requires_prescription),
      treats:       m.treats      || [],
      sideEffects:  m.sideEffects || m.side_effects || [],
      warnings:     m.warnings    || [],
    })),
    // Conditions the backend recognised, e.g. [{name: 'fever', probability: 0.82}]
    conditions: (data?.conditions || [])
      .filter(c => c.condition && c.condition !== 'other')
      .map(c => ({ name: c.condition, probability: c.probability })),
    // Set when the backend deliberately suggests nothing ("see a doctor")
    note: data?.note || null,
    // Set for emergency symptoms (chest pain, trouble breathing, ...):
    // { flag: 'chest_pain', message: 'Please get medical help now: call 112 ...' }
    urgent: data?.urgent || null,
    // Medicines the person said they have, each with a verdict:
    // good_fit | partial | not_for_this | avoid | unknown
    yourMedicines: (data?.your_medicines || []).map(y => ({
      name:        y.name,
      verdict:     y.verdict,
      fit:         y.fit ?? 0,
      ingredients: y.ingredients || [],
      covers:      y.covers || [],
      misses:      y.misses || [],
      rxOnly:      Boolean(y.requires_prescription),
      message:     y.message || '',
    })),
    notes:      data?.notes || [],       // e.g. two of your medicines share an ingredient
    excluded:   data?.excluded || [],    // [{medicine, reason}] left out for age / stomach
    unmatched:  data?.unmatched || [],   // symptom phrases MedScan couldn't match
    // Older backends (before symptom model v2) send no `conditions` and always
    // return their top 3, including near-zero filler. Symptoms.jsx filters those.
    legacy: !Array.isArray(data?.conditions),
  }
}

function normalizeScan(data) {
  const sideEffects = data.side_effects || data.sideEffects || []
  return {
    // Show the brand printed on the strip ("Combiflam") when that is what
    // matched; the ingredients line underneath says what's in it.
    name:         (data.match_method === 'brand_name' && data.matched_text)
                    || data.name || data.medicine_name || null,
    // Biggest text on the strip, usually the brand ("Sibelium 10 mg")
    labelName:    data.label_name    || null,
    // database = full safety data; label = identified from the ingredients
    // printed on the strip; none = couldn't tell what it is
    foundBy:      data.identified_from || (data.recognized ? 'database' : 'none'),
    recognized:   data.recognized !== false && Boolean(data.name || data.medicine_name),
    ingredients:  data.ingredients   || [],
    ingredientDetails: (data.ingredient_details || []).map(d => ({
      name: d.name, strength: d.strength || null, drugClass: d.class || null,
    })),
    likelyUses:   data.likely_uses   || [],
    summary:      data.summary       || null,
    schedule:     data.schedule      || null,
    advice:       (data.advice || []).map(a => (typeof a === 'string' ? { kind: 'check', text: a } : a)),
    expiry:       data.expiry        || null,
    days:         typeof data.days_until_expiry === 'number' ? data.days_until_expiry : null,
    manufactured: data.manufactured  || null,
    status:       data.status        || data.expiry_status || 'unknown',
    treats:       data.treats        || [],
    sideEffects,
    warnings:     data.warnings      || [],
    minAge:       data.min_age       ?? null,
    rxOnly:       Boolean(data.requires_prescription),
    ocr_text:     data.ocr_text      || data.raw_text      || null,
  }
}

function normalizeCheck(data) {
  const details = Array.isArray(data?.interaction_details) ? data.interaction_details : null
  // New backend: structured rows. Old backend: plain strings in `interactions`.
  const issues = details
    ? details.map(d => ({
        type: d.type === 'duplicate_ingredient' ? 'Duplicate ingredient' : 'Interaction',
        text: d.type === 'duplicate_ingredient' || !d.with ? (d.reason || '') : `With ${d.with}: ${d.reason || ''}`,
      }))
    : (data?.interactions || []).map(t => ({ type: 'Interaction', text: String(t) }))
  return {
    medicine:     data?.medicine || '',
    recognized:   data?.recognized !== false,
    resolvedAs:   data?.resolved_as || null,
    safe:         data?.safe ?? null,
    issues,
    warnings:     data?.warnings || [],
    sideEffects:  data?.side_effects || [],
    unrecognized: data?.unrecognized_other_medicines || [],
    minAge:       data?.min_age ?? null,
    rxOnly:       Boolean(data?.requires_prescription),
    // Not in the full database but a known ingredient: what it is and what it's for
    about:        data?.about ? { summary: data.about.summary || '', uses: data.about.uses || [] } : null,
    advice:       data?.advice || '',
  }
}

function asList(v) {
  if (Array.isArray(v)) return v
  if (typeof v === 'string' && v.trim()) return v.split(',').map(x => x.trim()).filter(Boolean)
  return []
}

function normalizeMedicine(m) {
  const brands = asList(m.brands)
  return {
    name:         m.name || '',
    brands:       brands.length ? brands : asList(m.aka),
    treats:       asList(m.treats),
    sideEffects:  asList(m.side_effects || m.sideEffects),
    warnings:     asList(m.warnings),
    interactions: asList(m.interactions),
    minAge:       m.min_age ?? m.minAge ?? null,
    rxOnly:       Boolean(m.requires_prescription),
  }
}

function normalizeMedicines(data) {
  const list = Array.isArray(data) ? data : Array.isArray(data?.medicines) ? data.medicines : []
  return list.map(normalizeMedicine).filter(m => m.name)
}

function normalizeHistory(data) {
  const symptom_checks = (data?.symptom_checks || []).map(h => ({
    id:           h.id,
    query:        h.query        || '',
    top_medicine: h.top_medicine || null,
    timestamp:    h.timestamp    || h.created_at || '',
  }))
  const scans = (data?.scans || []).map(s => ({
    id:            s.id,
    medicine_name: s.medicine_name || null,
    expiry:        s.expiry        || null,
    status:        s.status        || s.expiry_status || 'unknown',
    timestamp:     s.timestamp     || s.created_at    || '',
  }))
  return { symptom_checks, scans }
}

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

let medicinesPromise = null

const api = {
  /**
   * @param text  symptoms in plain words
   * @param opts  { have: ['Crocin', ...] medicines the person already has, age: number|null }
   */
  async getSymptoms(text, { have = [], age = null } = {}) {
    const body = { text }
    if (have.length) body.have = have
    if (age != null) body.age = age
    const data = await request('POST', '/symptoms', body)
    return normalizeSymptoms(data)
  },

  async scan(formData) {
    const data = await request('POST', '/scan', formData)
    return normalizeScan(data)
  },

  async check(medicine, age, otherMedicines = []) {
    const data = await request('POST', '/check', { medicine, age, other_medicines: otherMedicines })
    return normalizeCheck(data)
  },

  async getMedicines() {
    const data = await request('GET', '/medicines')
    return normalizeMedicines(data)
  },

  /** Same list, fetched once per page load (used for brand names and autocomplete). */
  getMedicinesCached() {
    if (!medicinesPromise) {
      medicinesPromise = api.getMedicines().catch(err => { medicinesPromise = null; throw err })
    }
    return medicinesPromise
  },

  async getHistory() {
    const data = await request('GET', '/history')
    return normalizeHistory(data)
  },

  get:    endpoint         => request('GET',    endpoint),
  post:   (endpoint, body) => request('POST',   endpoint, body),
  delete: endpoint         => request('DELETE',  endpoint),
}

export default api