import { useEffect, useState } from "react";
import { api } from "../api.js";
import { consumeMicrosoftRedirect, startMicrosoftLogin } from "../microsoft.js";
import { getMessages, translateError } from "../i18n.js";
import LangSwitch from "./LangSwitch.jsx";

/**
 * Форма входу: email + пароль → JWT (POST /auth/token, ADR-003).
 * Якщо на сервері ввімкнено вхід через Microsoft (FR-001), додається кнопка входу
 * корпоративним акаунтом НаУКМА; після повернення з Microsoft токен обмінюється на JWT.
 */
export default function Login({ onLogin, onShowRegister, lang = "uk", onLangChange }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [microsoft, setMicrosoft] = useState(null);
  const t = getMessages(lang);

  useEffect(() => {
    // Повернення зі сторінки входу Microsoft: #id_token=... у фрагменті URL
    const result = consumeMicrosoftRedirect();
    if (result?.idToken) {
      setLoading(true);
      api
        .microsoftLogin(result.idToken, result.nonce)
        .then(onLogin)
        .catch((err) => setError(err.status === 403 ? err.message : t.microsoftFailed))
        .finally(() => setLoading(false));
    } else if (result?.error) {
      setError(t.microsoftFailed);
    }
    // Кнопку показуємо лише коли сервер має ENTRA_CLIENT_ID
    api
      .microsoftConfig()
      .then((config) => setMicrosoft(config?.enabled ? config : null))
      .catch(() => setMicrosoft(null));
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const session = await api.login(email.trim(), password);
      onLogin(session);
    } catch (err) {
      setError(translateError(err, lang, { isLogin: true }));
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="card login" onSubmit={handleSubmit}>
      <div className="login-header">
        <div className="brand">
          <span className="logo" aria-hidden="true">RF</span>
          <div>
            <h1>Reserve Flow</h1>
            <p className="muted">{t.subtitle}</p>
          </div>
        </div>
        {onLangChange && <LangSwitch lang={lang} onChange={onLangChange} />}
      </div>
      <label>
        {t.email}
        <input
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
      </label>
      <label>
        {t.authFieldLabel}
        <input
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" disabled={loading}>
        {loading ? t.signingIn : t.signIn}
      </button>
      {microsoft && (
        <>
          <p className="divider muted">{t.or}</p>
          <button
            type="button"
            className="secondary microsoft"
            disabled={loading}
            onClick={() => startMicrosoftLogin(microsoft)}
          >
            {t.microsoftSignIn}
          </button>
        </>
      )}
      <p className="hint">
        {t.testAccounts} <code>client@ukma.edu.ua</code>, <code>provider@ukma.edu.ua</code>,{" "}
        <code>admin@ukma.edu.ua</code>
      </p>
      {onShowRegister && (
        <p className="hint">
          {t.noAccount}{" "}
          <button type="button" className="link" onClick={onShowRegister}>
            {t.toRegister}
          </button>
        </p>
      )}
    </form>
  );
}
