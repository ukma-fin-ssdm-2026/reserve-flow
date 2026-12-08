import { useState } from "react";
import { api } from "../api.js";
import { getMessages, translateErrorWithDetails } from "../i18n.js";
import LangSwitch from "./LangSwitch.jsx";

/** Ті самі правила, що й security.validate_password_strength на сервері. */
export function passwordProblems(password) {
  const problems = [];
  if (password.length < 8) problems.push("tooShort");
  if (!/\p{L}/u.test(password)) problems.push("noLetter");
  if (!/\p{Nd}/u.test(password)) problems.push("noDigit");
  if (new TextEncoder().encode(password).length > 72) problems.push("tooLong");
  return problems;
}

/** Форма самостійної реєстрації (FR-001): POST /auth/register → одразу JWT. */
export default function Register({ onLogin, onShowLogin, lang = "uk", onLangChange }) {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("Client");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const t = getMessages(lang);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!email.trim().toLowerCase().endsWith("@ukma.edu.ua")) {
      setError(t.register.ukmaEmailRequired);
      return;
    }
    const problems = passwordProblems(password);
    if (problems.length) {
      setError(problems.map((code) => t.register[code]).join(" "));
      return;
    }
    setError("");
    setLoading(true);
    try {
      const session = await api.register({
        email: email.trim(),
        fullName: fullName.trim(),
        password,
        role,
      });
      onLogin(session);
    } catch (err) {
      setError(translateErrorWithDetails(err, lang));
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
            <h1>{t.register.title}</h1>
            <p className="muted">{t.subtitle}</p>
          </div>
        </div>
        {onLangChange && <LangSwitch lang={lang} onChange={onLangChange} />}
      </div>
      <label>
        {t.register.fullName}
        <input
          type="text"
          autoComplete="name"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          minLength={2}
          maxLength={100}
          required
        />
      </label>
      <label>
        {t.email}
        <input
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-describedby="email-hint"
          required
        />
      </label>
      <p id="email-hint" className="hint">
        {t.register.ukmaEmailHint}
      </p>
      <label>
        {t.authFieldLabel}
        <input
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-describedby="password-hint"
          required
        />
      </label>
      <p id="password-hint" className="hint">
        {t.register.passwordHint}
      </p>
      <label>
        {t.register.role}
        <select value={role} onChange={(e) => setRole(e.target.value)}>
          <option value="Client">{t.register.roleClient}</option>
          <option value="Provider">{t.register.roleProvider}</option>
        </select>
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" disabled={loading}>
        {loading ? t.register.submitting : t.register.submit}
      </button>
      {onShowLogin && (
        <p className="hint">
          {t.register.haveAccount}{" "}
          <button type="button" className="link" onClick={onShowLogin}>
            {t.register.toLogin}
          </button>
        </p>
      )}
    </form>
  );
}
