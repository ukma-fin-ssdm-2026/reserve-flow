import { useState } from "react";
import { api } from "../api.js";

/** Форма входу: email + пароль → JWT (POST /auth/token, ADR-003). */
export default function Login({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const session = await api.login(email.trim(), password);
      onLogin(session);
    } catch (err) {
      setError(err.status === 401 ? "Неправильний email або пароль" : err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="card login" onSubmit={handleSubmit}>
      <div className="brand">
        <span className="logo" aria-hidden="true">RF</span>
        <div>
          <h1>Reserve Flow</h1>
          <p className="muted">Бронювання приміщень НаУКМА</p>
        </div>
      </div>
      <label>
        Email
        <input
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
      </label>
      <label>
        Пароль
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
        {loading ? "Вхід… (сервер може прокидатися до хвилини)" : "Увійти"}
      </button>
      <p className="hint">
        Тестові акаунти: <code>client@ukma.edu.ua</code>, <code>provider@ukma.edu.ua</code>,{" "}
        <code>admin@ukma.edu.ua</code>
      </p>
    </form>
  );
}
