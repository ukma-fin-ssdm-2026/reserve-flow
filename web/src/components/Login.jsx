import { useState } from "react";
import { api } from "../api.js";
import { getMessages, translateError } from "../i18n.js";
import LangSwitch from "./LangSwitch.jsx";

/** Форма входу: email + пароль → JWT (POST /auth/token, ADR-003). */
export default function Login({ onLogin, onShowRegister, lang = "uk", onLangChange }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const t = getMessages(lang);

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
