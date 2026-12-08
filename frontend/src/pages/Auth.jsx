import { useState, useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import {
  supabase, signInWithGoogle, signInWithEmail, signUpWithEmail,
  sendPasswordReset, updatePassword, friendlyAuthError,
} from '../lib/Supabase'
import Icon, { GoogleIcon } from '../components/icons'
import { Logo } from '../components/UI'
import s from './Auth.module.css'

const COPY = {
  login:  { title: 'Welcome back',          sub: 'Sign in to see your saved scans and checks.', cta: 'Sign in' },
  signup: { title: 'Create your account',   sub: 'Save your scans and checks across devices.',  cta: 'Create account' },
  forgot: { title: 'Reset your password',   sub: "Enter your email and we'll send you a link.", cta: 'Send reset link' },
  reset:  { title: 'Choose a new password', sub: 'You are signed in. Pick a new password to finish.', cta: 'Save new password' },
}

export default function Auth() {
  const navigate = useNavigate()
  const location = useLocation()
  const [mode, setMode] = useState(location.state?.mode === 'reset' ? 'reset' : 'login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  // Where to go after signing in (the page they were trying to open)
  const from = location.state?.from?.pathname || '/'

  // Already signed in? Go straight in (unless they're setting a new password)
  useEffect(() => {
    if (mode === 'reset') return
    supabase.auth.getSession().then(({ data }) => {
      if (data.session) navigate(from, { replace: true })
    })
  }, [navigate, from, mode])

  function switchMode(next) {
    setMode(next); setError(''); setMessage(''); setPassword('')
  }

  async function handleGoogle() {
    setError(''); setLoading(true)
    try {
      await signInWithGoogle()        // redirects to Google; control won't come back here
    } catch (err) {
      setError(friendlyAuthError(err)); setLoading(false)
    }
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setError(''); setMessage(''); setLoading(true)
    try {
      if (mode === 'login') {
        await signInWithEmail(email, password)
        navigate(from, { replace: true })
      } else if (mode === 'signup') {
        const data = await signUpWithEmail(email, password, name)
        if (data?.session) { navigate('/', { replace: true }); return }
        setMessage('Check your email for a confirmation link, then come back to sign in.')
        switchMode('login')
        setMessage('Check your email for a confirmation link, then come back to sign in.')
      } else if (mode === 'forgot') {
        await sendPasswordReset(email)
        setMessage('If that email has an account, a reset link is on its way.')
      } else if (mode === 'reset') {
        await updatePassword(password)
        navigate('/', { replace: true })
      }
    } catch (err) {
      setError(friendlyAuthError(err))
    } finally {
      setLoading(false)
    }
  }

  const copy = COPY[mode]
  const needsPw = mode !== 'forgot'
  const needsEmail = mode !== 'reset'

  return (
    <div className={s.page}>
      <aside className={s.side}>
        <div className={s.brand}><Logo size={36} /><span className={s.brandName}>MedScan</span></div>
        <div className={s.pitch}>
          <h1 className={s.pitchTitle}>Understand the medicines already in your home.</h1>
          <ul className={s.points}>
            <li><Icon name="check" size={18} stroke={2} color="var(--pri)" />Read a strip's name and expiry from a photo</li>
            <li><Icon name="check" size={18} stroke={2} color="var(--pri)" />Check it alongside your other medicines</li>
            <li><Icon name="check" size={18} stroke={2} color="var(--pri)" />Plain language, never a prescription</li>
          </ul>
        </div>
        <div className={s.sideFoot}>Informational only. Not medical advice.</div>
      </aside>

      <main className={s.main}>
        <div className={s.form}>
          <div className={s.mobileBrand}><Logo size={34} /><span className={s.brandName}>MedScan</span></div>

          <div>
            <h2 className={s.title}>{copy.title}</h2>
            <p className={s.sub}>{copy.sub}</p>
          </div>

          {(mode === 'login' || mode === 'signup') && (
            <>
              <button type="button" className={s.google} onClick={handleGoogle} disabled={loading}>
                <GoogleIcon />Continue with Google
              </button>
              <div className={s.divider}><span />or with email<span /></div>
            </>
          )}

          <form className={s.fields} onSubmit={handleSubmit}>
            {mode === 'signup' && (
              <label className="field-label">Your name
                <input type="text" className="field" placeholder="Priya Sharma" autoComplete="name"
                       value={name} onChange={e => setName(e.target.value)} />
              </label>
            )}
            {needsEmail && (
              <label className="field-label">Email
                <input type="email" className="field" placeholder="you@example.com" autoComplete="email" required
                       value={email} onChange={e => setEmail(e.target.value)} />
              </label>
            )}
            {needsPw && (
              <label className="field-label">
                <span className={s.pwLabel}>
                  {mode === 'reset' ? 'New password' : 'Password'}
                  {mode === 'login' && (
                    <button type="button" className={s.linkBtn} onClick={() => switchMode('forgot')}>Forgot password?</button>
                  )}
                </span>
                <span className={s.pwWrap}>
                  <input type={showPw ? 'text' : 'password'} className={`field ${s.pwInput}`} required minLength={6}
                         placeholder={mode === 'login' ? '••••••••' : 'At least 6 characters'}
                         autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                         value={password} onChange={e => setPassword(e.target.value)} />
                  <button type="button" className={s.pwToggle} onClick={() => setShowPw(v => !v)}
                          aria-label={showPw ? 'Hide password' : 'Show password'}>
                    {showPw ? 'Hide' : 'Show'}
                  </button>
                </span>
              </label>
            )}

            {error && <div className={s.error} role="alert">{error}</div>}
            {message && <div className={s.success} role="status">{message}</div>}

            <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={loading}>
              {loading ? 'Please wait…' : copy.cta}
            </button>
          </form>

          {mode === 'login' && (
            <div className={s.toggle}>New to MedScan?{' '}
              <button type="button" className={s.linkBtn} onClick={() => switchMode('signup')}>Create an account</button>
            </div>
          )}
          {mode === 'signup' && (
            <div className={s.toggle}>Already have an account?{' '}
              <button type="button" className={s.linkBtn} onClick={() => switchMode('login')}>Sign in</button>
            </div>
          )}
          {mode === 'forgot' && (
            <div className={s.toggle}>
              <button type="button" className={s.linkBtn} onClick={() => switchMode('login')}>Back to sign in</button>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
