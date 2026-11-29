import { useState, type FormEvent } from 'react'
import { api, errorMessage } from '../api'
import { useI18n } from '../i18n'
import { isValidEmail } from '../utils'

export default function ForgotPassword({ onBack }: { onBack: () => void }) {
  const { t } = useI18n()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!isValidEmail(email)) {
      setError(t('auth.invalidEmail'))
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.forgotPassword(email.trim())
      setSent(true)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card stack" onSubmit={submit}>
        <div>
          <h1 className="text-gradient">{t('forgot.title')}</h1>
          {!sent && <p className="stat-label">{t('forgot.sub')}</p>}
        </div>

        {sent ? (
          <div className="alert alert-success" role="status">
            {t('forgot.sent', { email: email.trim() })}
          </div>
        ) : (
          <>
            <div className="field">
              <label className="label" htmlFor="fp-email">{t('auth.email')}</label>
              <input id="fp-email" className="input" type="email" required autoFocus autoComplete="email"
                value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            {error && <div className="alert alert-error" role="alert">{error}</div>}
            <button className="btn btn-gradient btn-block" disabled={busy}>
              {busy && <span className="spinner" />} {t('forgot.send')}
            </button>
          </>
        )}

        <button type="button" className="btn btn-ghost btn-block" onClick={onBack}>
          {t('verify.back')}
        </button>
      </form>
    </div>
  )
}