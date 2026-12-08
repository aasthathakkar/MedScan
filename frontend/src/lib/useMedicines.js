import { useEffect, useState } from 'react'
import api from '../api/client'

/**
 * The medicine list from GET /medicines, loaded once and shared.
 * Returns { list, byName, brandOptions } — all empty until it arrives, and
 * empty (not an error) if it fails, because callers only use it as extra info.
 */
export function useMedicineIndex() {
  const [list, setList] = useState([])
  useEffect(() => {
    let alive = true
    api.getMedicinesCached().then(l => { if (alive) setList(l) }).catch(() => {})
    return () => { alive = false }
  }, [])
  const byName = new Map(list.map(m => [m.name.toLowerCase(), m]))
  const brandOptions = [...new Set(list.flatMap(m => [m.name, ...m.brands]))].sort((a, b) => a.localeCompare(b))
  return { list, byName, brandOptions }
}
