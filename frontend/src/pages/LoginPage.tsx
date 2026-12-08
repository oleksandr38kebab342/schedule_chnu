import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/AuthContext'
import { ErrorAlert } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { Layout } from '../components/Layout'

export function LoginPage() {
  const { login, user } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [reveal, setReveal] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/dispatcher" replace />

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(email.trim(), password)
      navigate('/dispatcher')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не вдалося увійти')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Layout>
      <div className="shell auth">
        <section className="auth__card">
          <span className="auth__badge">
            <Icon name="shield" size={15} />
            Лише для адміністраторів
          </span>
          <h1 className="auth__title">Вхід до системи</h1>
          <p className="auth__lead">
            Керування розкладом, експорт у Excel і журнал аудиту. Публічний розклад доступний
            без входу.
          </p>

          <form className="form" onSubmit={submit}>
            <label className="field" htmlFor="email">
              <span className="field__label">Email</span>
              <span className="input-wrap">
                <Icon name="mail" size={18} />
                <input
                  id="email"
                  className="input input--icon"
                  type="email"
                  autoComplete="username"
                  inputMode="email"
                  placeholder="name@chnu.edu.ua"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </span>
            </label>

            <label className="field" htmlFor="password">
              <span className="field__label">Пароль</span>
              <span className="input-wrap">
                <Icon name="lock" size={18} />
                <input
                  id="password"
                  className="input input--icon input--with-action"
                  type={reveal ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="Ваш пароль"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <button
                  type="button"
                  className="input-wrap__action"
                  aria-label={reveal ? 'Сховати пароль' : 'Показати пароль'}
                  onClick={() => setReveal((current) => !current)}
                >
                  <Icon name={reveal ? 'eye-off' : 'eye'} size={18} />
                </button>
              </span>
            </label>

            {error ? <ErrorAlert message={error} /> : null}

            <button type="submit" className="btn btn--primary btn--block btn--lg" disabled={busy}>
              {busy ? 'Вхід…' : 'Увійти'}
              {!busy ? <Icon name="arrow-right" size={18} /> : null}
            </button>
          </form>

          <div className="auth__foot">
            <Link className="auth__back" to="/">
              <Icon name="chevron-left" size={16} />
              Переглянути розклад без входу
            </Link>
          </div>
        </section>
      </div>
    </Layout>
  )
}
