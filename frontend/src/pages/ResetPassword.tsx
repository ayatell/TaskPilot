import { useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage } from '../api'
import { useI18n } from '../i18n'

type Props = { token: string; onDone: () => void; onRequestNew: () => void }

export default function ResetPassword({ token, onDone, onRequestNew }: Props) {
  const { t } = useI18n()
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)

  const mismatch = confirm.length > 0 && password !== confirm

  useEffect(() => {
    if (!done) return
    const id = setTimeout(onDone, 1800)       // then redirect to the login page
    return () => clearTimeout(id)
  }, [done, onDone])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (password !== confirm) {
      setError(t('auth.mismatch'))
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.resetPassword(token, password)
      setDone(true)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card stack" onSubmit={submit}>
        <h1 className="text-gradient">{t('reset.title')}</h1>

        {done ? (
          <div className="alert alert-success" role="status">{t('reset.done')}</div>
        ) : (
          <>
            <div className="field">
              <label className="label" htmlFor="rp-pass">{t('reset.new')}</label>
              <input id="rp-pass" className="input" type="password" required minLength={8} maxLength={72}
                autoComplete="new-password" autoFocus value={password}
                onChange={(e) => setPassword(e.target.value)} />
              <span className="stat-label text-xs">{t('auth.hint')}</span>
            </div>
            <div className="field">
              <label className="label" htmlFor="rp-confirm">{t('auth.confirm')}</label>
              <input id="rp-confirm" className="input" type="password" required maxLength={72}
                autoComplete="new-password" aria-invalid={mismatch} value={confirm}
                onChange={(e) => setConfirm(e.target.value)} />
              {mismatch && <span className="field-error" role="alert">{t('auth.mismatch')}</span>}
            </div>

            {error && <div className="alert alert-error" role="alert">{error}</div>}

            <button className="btn btn-gradient btn-block" disabled={busy || mismatch}>
              {busy && <span className="spinner" />} {t('reset.submit')}
            </button>
            {error && (
              <button type="button" className="btn btn-outline btn-block" onClick={onRequestNew}>
                {t('reset.newLink')}
              </button>
            )}
          </>
        )}
      </form>
    </div>
  )
}