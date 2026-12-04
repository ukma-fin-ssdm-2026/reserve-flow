import { useState } from "react";
import Login from "./components/Login.jsx";
import SlotSearch from "./components/SlotSearch.jsx";
import BookingList from "./components/BookingList.jsx";
import { ROLE_LABELS } from "./format.js";

const STORAGE_KEY = "reserve-flow-session";

function loadSession() {
  try {
    const session = JSON.parse(sessionStorage.getItem(STORAGE_KEY));
    // Не відновлюємо прострочений токен
    return session && session.expires_at > Date.now() ? session : null;
  } catch {
    return null;
  }
}

const TABS = {
  Client: [
    ["slots", "Пошук і бронювання"],
    ["bookings", "Мої бронювання"],
  ],
  Provider: [
    ["bookings", "Заявки на мої приміщення"],
    ["slots", "Слоти"],
  ],
  Admin: [
    ["bookings", "Усі бронювання"],
    ["slots", "Слоти"],
  ],
};

export default function App() {
  const [session, setSession] = useState(loadSession);
  const [tab, setTab] = useState(null);

  function handleLogin(tokenOut) {
    const next = { ...tokenOut, expires_at: Date.now() + tokenOut.expires_in * 1000 };
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // приватний режим — працюємо без збереження
    }
    setSession(next);
    setTab(null);
  }

  function handleLogout() {
    try {
      sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // ігноруємо
    }
    setSession(null);
  }

  if (!session) {
    return (
      <main className="container">
        <Login onLogin={handleLogin} />
      </main>
    );
  }

  const tabs = TABS[session.user.role];
  const current = tab || tabs[0][0];

  return (
    <>
      <header className="topbar">
        <span className="brand">
          <span className="logo" aria-hidden="true">RF</span>
          <strong>Reserve Flow</strong>
        </span>
        <nav>
          {tabs.map(([key, label]) => (
            <button
              key={key}
              className={key === current ? "tab active" : "tab"}
              onClick={() => setTab(key)}
            >
              {label}
            </button>
          ))}
        </nav>
        <span className="user">
          <span className="user-name">
            {session.user.full_name} · {ROLE_LABELS[session.user.role]}
          </span>
          <button className="secondary" onClick={handleLogout}>
            Вийти
          </button>
        </span>
      </header>
      <main className="container">
        {current === "slots" ? <SlotSearch session={session} /> : <BookingList session={session} />}
      </main>
    </>
  );
}
