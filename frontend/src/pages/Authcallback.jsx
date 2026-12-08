/**
 * Landing page for Supabase redirects: Google sign-in, email confirmation,
 * and password-reset links (?next=reset).
 *
 * The Supabase client finishes the token exchange by itself; this page waits
 * for the session, then moves on. Errors in the URL, or no session after
 * 15 seconds, show a message instead of a spinner forever.
 */
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { supabase } from '../lib/Supabase'
import { Logo, Spinner } from '../components/UI'

const TIMEOUT_MS = 15000

const box = {
  minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center',
  justifyContent: 'center', gap: 14, padding: 24, textAlign: 'center', color: 'var(--ink-2)',
}
const heading = { fontFamily: 'var(--font-display)', fontWeight: 700, fontSize: 18, color: 'var(--ink)' }

export default function AuthCallback() {
  const navigate = useNavigate()
  const [error, setError] = useState('')

  useEffect(() => {
    // Google/Supabase report failures in the URL (?error=...&error_description=...).
    const params = new URLSearchParams(window.location.search + '&' + window.location.hash.slice(1))
    if (params.get('error')) {
      setError(params.get('error_description') || params.get('error'))
      return
    }
    const resetting = params.get('next') === 'reset' || params.get('type') === 'recovery'
    let finished = false
    const done = () => {
      if (finished) return
      finished = true
      if (resetting) navigate('/auth', { replace: true, state: { mode: 'reset' } })
      else navigate('/', { replace: true })
    }

    // The client may finish the token exchange before this page subscribes,
    // in which case the first event is INITIAL_SESSION, not SIGNED_IN.
    // Handle both, and check the current session directly too.
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      if (session && ['SIGNED_IN', 'INITIAL_SESSION', 'PASSWORD_RECOVERY'].includes(event)) done()
    })
    supabase.auth.getSession().then(({ data }) => { if (data.session) done() })

    const timer = setTimeout(() => {
      if (!finished) setError("Sign-in didn't complete. The sign-in server may be unreachable.")
    }, TIMEOUT_MS)

    return () => { subscription.unsubscribe(); clearTimeout(timer) }
  }, [navigate])

  if (error) {
    return (
      <div style={box}>
        <Logo size={44} />
        <p style={heading}>Couldn't sign you in</p>
        <p style={{ maxWidth: 420 }}>{error}</p>
        <Link to="/auth" replace>Back to sign in</Link>
      </div>
    )
  }

  return (
    <div style={box}>
      <Logo size={44} />
      <p style={heading}>Signing you in…</p>
      <Spinner small />
    </div>
  )
}
