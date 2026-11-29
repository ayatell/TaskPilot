import { useEffect, useState } from 'react'
import { getToken } from './api'
import ForgotPassword from './pages/ForgotPassword'
import Login from './pages/Login'
import ResetPassword from './pages/ResetPassword'
import Signup from './pages/Signup'
import Workspace from './pages/Workspace'

type View = 'login' | 'signup' | 'forgot'

function readResetToken(): string | null {
  if (window.location.pathname !== '/reset-password') return null
  return new URLSearchParams(window.location.search).get('token')
}

export default function App() {
  const [authed, setAuthed] = useState(() => !!getToken())
  const [view, setView] = useState<View>('login')
  const [resetToken, setResetToken] = useState<string | null>(readResetToken)

  useEffect(() => {
    if (resetToken) window.history.replaceState(null, '', '/')   // keep the token out of the address bar
  }, [resetToken])

  useEffect(() => {
    const onLogout = () => setAuthed(false)
    window.addEventListener('auth:logout', onLogout)
    return () => window.removeEventListener('auth:logout', onLogout)
  }, [])

  if (resetToken) {
    return (
      <ResetPassword
        token={resetToken}
        onDone={() => { setResetToken(null); setView('login') }}
        onRequestNew={() => { setResetToken(null); setView('forgot') }}
      />
    )
  }

  if (authed) return <Workspace onLogout={() => { setAuthed(false); setView('login') }} />

  if (view === 'signup') return <Signup onSuccess={() => setAuthed(true)} onSwitch={() => setView('login')} />
  if (view === 'forgot') return <ForgotPassword onBack={() => setView('login')} />
  return <Login onSuccess={() => setAuthed(true)} onSwitch={() => setView('signup')} onForgot={() => setView('forgot')} />
}