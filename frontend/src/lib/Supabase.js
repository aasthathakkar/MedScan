import { createClient } from '@supabase/supabase-js'

const supabaseUrl  = import.meta.env.VITE_SUPABASE_URL
const supabaseAnon = import.meta.env.VITE_SUPABASE_ANON_KEY

/** False when frontend/.env is missing the Supabase values. App.jsx then shows
 *  setup instructions instead of crashing to a blank page (createClient throws
 *  on an undefined URL). */
export const supabaseConfigured = Boolean(supabaseUrl && supabaseAnon)

export const supabase = supabaseConfigured ? createClient(supabaseUrl, supabaseAnon) : null

/**
 * Turns Supabase/network errors into something a person can act on.
 * A paused or unreachable Supabase project shows up as "Failed to fetch".
 */
export function friendlyAuthError(err) {
  const msg = err?.message || String(err || '')
  if (err?.name === 'AuthRetryableFetchError' || /failed to fetch|networkerror|load failed/i.test(msg)) {
    if (import.meta.env.DEV) {
      console.warn('Supabase unreachable. If the project is paused, restore it at https://supabase.com/dashboard')
    }
    return "Can't reach the sign-in server right now. Please try again in a minute."
  }
  return msg || 'Something went wrong. Please try again.'
}

// ---------------------------------------------------------------------------
// Auth helpers used across the app
// ---------------------------------------------------------------------------

/** Returns the current session's access token, or null if logged out. */
export async function getAccessToken() {
  if (!supabase) return null
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

/** Returns the current user object, or null. */
export async function getCurrentUser() {
  if (!supabase) return null
  const { data } = await supabase.auth.getUser()
  return data.user ?? null
}

/** Sign in with Google — redirects to Google and back. */
export async function signInWithGoogle() {
  const { error } = await supabase.auth.signInWithOAuth({
    provider: 'google',
    options: {
      redirectTo: `${window.location.origin}/auth/callback`,
    },
  })
  if (error) throw error
}

/** Sign in with email + password. */
export async function signInWithEmail(email, password) {
  const { data, error } = await supabase.auth.signInWithPassword({ email, password })
  if (error) throw error
  return data
}

/** Sign up with email + password (name is optional, shown in the sidebar). */
export async function signUpWithEmail(email, password, name = '') {
  const { data, error } = await supabase.auth.signUp({
    email,
    password,
    options: {
      data: name.trim() ? { full_name: name.trim() } : undefined,
      emailRedirectTo: `${window.location.origin}/auth/callback`,
    },
  })
  if (error) throw error
  return data
}

/** Email a password-reset link. The link comes back to /auth/callback?next=reset. */
export async function sendPasswordReset(email) {
  const { error } = await supabase.auth.resetPasswordForEmail(email, {
    redirectTo: `${window.location.origin}/auth/callback?next=reset`,
  })
  if (error) throw error
}

/** Set a new password for the signed-in user (after a reset link). */
export async function updatePassword(password) {
  const { error } = await supabase.auth.updateUser({ password })
  if (error) throw error
}

/** Sign out. */
export async function signOut() {
  const { error } = await supabase.auth.signOut()
  if (error) throw error
}