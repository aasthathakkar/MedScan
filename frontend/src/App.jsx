import { useState, useEffect, useRef } from 'react'
import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { supabase, supabaseConfigured } from './lib/Supabase'
import { Sidebar, TabBar, NAV } from './components/Nav'
import ThemeCord from './components/ThemeCord'
import Icon from './components/icons'
import { Logo } from './components/UI'
import Home from './pages/Home'
import Symptoms from './pages/Symptoms'
import Scan from './pages/Scan'
import Check from './pages/Check'
import Medicines from './pages/Medicines'
import History from './pages/History'
import Auth from './pages/Auth'
import AuthCallback from './pages/Authcallback'
import s from './App.module.css'

/** True on phone-sized screens (the design switches layout under 760px). */
function useIsMobile() {
  const query = '(max-width: 759px)'
  const [mobile, set] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const mq = window.matchMedia(query)
    const on = () => set(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  return mobile
}

/**
 * Wraps routes that need a logged-in user.
 * If there's no session, redirects to /auth and remembers where they
 * were going so we can send them back after login.
 */
function Protected({ session, children }) {
  const location = useLocation()
  if (session === null) {
    // null = definitely logged out. undefined = still loading.
    return <Navigate to="/auth" state={{ from: location }} replace />
  }
  // undefined = still resolving — render nothing briefly rather than flash /auth
  if (session === undefined) return null
  return children
}

function SetupNotice() {
  return (
    <div className={s.setup}>
      <div className={`card ${s.setupCard}`}>
        <Logo size={44} />
        <h1>MedScan needs its Supabase settings</h1>
        <p>Create <code>frontend/.env</code> (copy <code>frontend/.env.example</code>) with:</p>
        <pre>{`VITE_SUPABASE_URL=https://<project-ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<publishable / anon key>
VITE_API_URL=http://localhost:8000`}</pre>
        <p>Then restart <code>npm run dev</code>. The values are in Supabase → Project Settings → API Keys.</p>
      </div>
      <ThemeCord />
    </div>
  )
}

export default function App() {
  if (!supabaseConfigured) return <SetupNotice />
  return <AuthedApp />
}

function AuthedApp() {
  const [session, setSession] = useState(undefined) // undefined=loading, null=out, obj=in

  useEffect(() => {
    // Get initial session
    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session ?? null)
    })
    // Keep in sync with sign-in / sign-out events
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setSession(session ?? null)
    })
    return () => subscription.unsubscribe()
  }, [])

  return (
    <>
      <Routes>
        {/* Public routes */}
        <Route path="/auth"          element={<Auth />} />
        <Route path="/auth/callback" element={<AuthCallback />} />

        {/* Everything else needs a signed-in user and lives inside the app shell */}
        <Route path="*" element={
          <Protected session={session}><Shell session={session} /></Protected>
        } />
      </Routes>
      <ThemeCord />
    </>
  )
}

function Shell({ session }) {
  const location = useLocation()
  const isMobile = useIsMobile()
  const scrollRef = useRef(null)
  const page = NAV.find(n => n.to === location.pathname) || NAV[0]

  // New page = start at the top
  useEffect(() => { scrollRef.current?.scrollTo(0, 0) }, [location.pathname])

  return (
    <div className={s.app}>
      {!isMobile && <Sidebar session={session} />}
      <div className={s.column}>
        <header className={s.header}>
          <div className={s.headLeft}>
            {isMobile && <Logo size={30} />}
            <div style={{ minWidth: 0 }}>
              <h1 className={s.title}>{page.label}</h1>
              {!isMobile && <div className={s.sub}>{page.sub}</div>}
            </div>
          </div>
          <div className={s.headRight}>
            <span className={s.advice}><Icon name="info" size={14} stroke={2.2} />Not medical advice</span>
          </div>
        </header>
        <div ref={scrollRef} className={s.scroller}>
          <main className={s.content}>
            <Routes>
              <Route path="/"          element={<Home />} />
              <Route path="/symptoms"  element={<Symptoms />} />
              <Route path="/scan"      element={<Scan />} />
              <Route path="/check"     element={<Check />} />
              <Route path="/medicines" element={<Medicines />} />
              <Route path="/history"   element={<History session={session} />} />
              <Route path="*"          element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </div>
        {isMobile && <TabBar />}
      </div>
    </div>
  )
}
