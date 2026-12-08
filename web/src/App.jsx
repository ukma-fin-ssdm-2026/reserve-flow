import { useEffect, useState } from "react";
import Login from "./components/Login.jsx";
import Register from "./components/Register.jsx";
import Account from "./components/Account.jsx";
import SlotSearch from "./components/SlotSearch.jsx";
import BookingList from "./components/BookingList.jsx";
import RoomManager from "./components/RoomManager.jsx";
import AdminUsers from "./components/AdminUsers.jsx";
import AuditLogList from "./components/AuditLogList.jsx";
import NotificationList from "./components/NotificationList.jsx";
import LangSwitch from "./components/LangSwitch.jsx";
import { api } from "./api.js";
import { getMessages, loadLang, saveLang } from "./i18n.js";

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

export default function App() {
  const [session, setSession] = useState(loadSession);
  const [tab, setTab] = useState(null);
  const [lang, setLang] = useState(loadLang);
  const [authView, setAuthView] = useState("login");
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    saveLang(lang);
  }, [lang]);

  useEffect(() => {
    if (!session || session.user.role !== "Client") {
      setUnreadCount(0);
      return undefined;
    }
    let cancelled = false;
    api
      .listNotifications(session.access_token, { unread_only: "true", limit: 1 })
      .then((res) => {
        if (!cancelled) {
          setUnreadCount(res.pagination?.total ?? 0);
        }
      })
      .catch(() => {
        // Лічильник непрочитаних не критичний для рендера навігації
      });
    return () => {
      cancelled = true;
    };
  }, [session]);

  function handleLangChange(nextLang) {
    setLang(saveLang(nextLang));
  }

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

  /** Після зміни профілю оновлюємо ім'я в шапці й збережену сесію. */
  function handleUserUpdate(user) {
    setSession((prev) => {
      const next = { ...prev, user };
      try {
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // приватний режим — працюємо без збереження
      }
      return next;
    });
  }

  function handleLogout() {
    try {
      sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // ігноруємо
    }
    setSession(null);
    setAuthView("login");
  }

  if (!session) {
    return (
      <main className="container">
        {authView === "register" ? (
          <Register
            onLogin={handleLogin}
            onShowLogin={() => setAuthView("login")}
            lang={lang}
            onLangChange={handleLangChange}
          />
        ) : (
          <Login
            onLogin={handleLogin}
            onShowRegister={() => setAuthView("register")}
            lang={lang}
            onLangChange={handleLangChange}
          />
        )}
      </main>
    );
  }

  const t = getMessages(lang);
  const tabs = t.tabs[session.user.role];
  const current = tab || tabs[0][0];

  return (
    <>
      <header className="topbar">
        <span className="brand">
          <span className="logo" aria-hidden="true">RF</span>
          <strong>Reserve Flow</strong>
        </span>
        <nav>
          {tabs.map(([key, label]) => {
            const tabLabel =
              key === "notifications" && unreadCount > 0 ? `${label} (${unreadCount})` : label;
            return (
              <button
                key={key}
                className={key === current ? "tab active" : "tab"}
                onClick={() => setTab(key)}
              >
                {tabLabel}
              </button>
            );
          })}
        </nav>
        <span className="user">
          <LangSwitch lang={lang} onChange={handleLangChange} />
          <span className="user-name">
            {session.user.full_name} · {t.roles[session.user.role]}
          </span>
          <button className="secondary" onClick={handleLogout}>
            {t.logout}
          </button>
        </span>
      </header>
      <main className="container">
        {current === "slots" && <SlotSearch session={session} lang={lang} />}
        {current === "bookings" && <BookingList session={session} lang={lang} />}
        {current === "notifications" && (
          <NotificationList session={session} lang={lang} onUnreadChange={setUnreadCount} />
        )}
        {current === "rooms" && <RoomManager session={session} lang={lang} />}
        {current === "users" && <AdminUsers session={session} lang={lang} />}
        {current === "audit" && <AuditLogList session={session} lang={lang} />}
        {current === "account" && (
          <Account session={session} lang={lang} onUserUpdate={handleUserUpdate} />
        )}
      </main>
    </>
  );
}
