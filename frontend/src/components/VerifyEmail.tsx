import { useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage } from '../api'
import { useI18n } from '../i18n'

type Props = { email: string; onSuccess: () => void; onBack: () => void }

export default function VerifyEmail({ email, onSuccess, onBack }: Props) {
  const { t } = useI18n()
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [busy, setBusy] = useState(false)
  const [cooldown, setCooldown] = useState(60)

  useEffect(() => {
    if (cooldown <= 0) return
    const id = setTimeout(() => setCooldown((c) => c - 1), 1000)
    return () => clearTimeout(id)
  }, [cooldown])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.verifyEmail(email, code)
      onSuccess()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const resend = async () => {
    setError('')
    try {
      await api.resendCode(email)
      setCooldown(60)
      setInfo(t('verify.resent'))
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card stack" onSubmit={submit}>
        <div>
          <h1 className="text-gradient">{t('verify.title')}</h1>
          <p className="stat-label">{t('verify.sent', { email })}</p>
        </div>

        <div className="field">
          <label className="label" htmlFor="vc">{t('verify.code')}</label>
          <input id="vc" className="input text-center text-2xl tracking-[0.5em]" inputMode="numeric"
            autoComplete="one-time-code" maxLength={6} pattern="\d{6}" required autoFocus
            value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
        </div>

        {error && <div className="alert alert-error" role="alert">{error}</div>}
        {info && <div className="alert alert-success" role="status">{info}</div>}

        <button className="btn btn-gradient btn-block" disabled={busy || code.length !== 6}>
          {busy && <span className="spinner" />} {t('verify.submit')}
        </button>
        <button type="button" className="btn btn-outline btn-block" disabled={cooldown > 0} onClick={() => void resend()}>
          {cooldown > 0 ? t('verify.resendIn', { n: cooldown }) : t('verify.resend')}
        </button>
        <button type="button" className="btn btn-ghost btn-block" onClick={onBack}>{t('verify.back')}</button>
      </form>
    </div>
  )
}