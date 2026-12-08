import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { getMessages, translateErrorWithDetails } from "../i18n.js";
import { passwordProblems } from "./Register.jsx";

/** Сторінка «Мій акаунт» (FR-017): ім'я, нагадування (FR-014), зміна пароля. */
export default function Account({ session, lang = "uk", onUserUpdate, onSessionRefresh }) {
  const t = getMessages(lang);
  const a = t.account;
  const token = session.access_token;
  const [user, setUser] = useState(session.user);

  const [fullName, setFullName] = useState(session.user.full_name || "");
  const [notifications, setNotifications] = useState(session.user.notifications_enabled ?? true);
  const [profileMsg, setProfileMsg] = useState(null);
  const [savingProfile, setSavingProfile] = useState(false);
  // Поля, які користувач уже змінив: відповідь GET /me, що прийшла пізніше, їх не перезаписує
  const touched = useRef({ fullName: false, notifications: false });

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordMsg, setPasswordMsg] = useState(null);
  const [savingPassword, setSavingPassword] = useState(false);

  // Свіжі дані з сервера: у збереженій сесії може не бути notifications_enabled
  useEffect(() => {
    let cancelled = false;
    api
      .getMe(token)
      .then((me) => {
        if (cancelled) return;
        setUser(me);
        if (!touched.current.fullName) setFullName(me.full_name);
        if (!touched.current.notifications) setNotifications(me.notifications_enabled);
      })
      .catch(() => {
        // Залишаємо дані з сесії; помилку покаже збереження
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function handleProfileSubmit(event) {
    event.preventDefault();
    setProfileMsg(null);
    setSavingProfile(true);
    try {
      const updated = await api.updateMe(token, {
        full_name: fullName.trim(),
        notifications_enabled: notifications,
      });
      setUser(updated);
      setFullName(updated.full_name);
      onUserUpdate?.(updated);
      setProfileMsg({ ok: true, text: a.saved });
    } catch (err) {
      setProfileMsg({ ok: false, text: translateErrorWithDetails(err, lang) });
    } finally {
      setSavingProfile(false);
    }
  }

  async function handlePasswordSubmit(event) {
    event.preventDefault();
    setPasswordMsg(null);
    if (newPassword !== confirmPassword) {
      setPasswordMsg({ ok: false, text: a.mismatch });
      return;
    }
    const problems = passwordProblems(newPassword);
    if (problems.length) {
      setPasswordMsg({ ok: false, text: problems.map((code) => t.register[code]).join(" ") });
      return;
    }
    setSavingPassword(true);
    try {
      // Старі токени після зміни пароля не діють — переходимо на новий з відповіді
      const tokenOut = await api.changePassword(token, currentPassword, newPassword);
      onSessionRefresh?.(tokenOut);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPasswordMsg({ ok: true, text: a.passwordChanged });
    } catch (err) {
      setPasswordMsg({ ok: false, text: translateErrorWithDetails(err, lang) });
    } finally {
      setSavingPassword(false);
    }
  }

  return (
    <div className="account">
      <form className="card form-stack" onSubmit={handleProfileSubmit}>
        <h2>{a.profileTitle}</h2>
        <dl className="account-info">
          <dt>{a.email}</dt>
          <dd>{user.email}</dd>
          <dt>{a.role}</dt>
          <dd>{t.roles[user.role]}</dd>
        </dl>
        <p className="hint">{a.readOnlyHint}</p>
        <label>
          {a.fullName}
          <input
            type="text"
            autoComplete="name"
            value={fullName}
            onChange={(e) => {
              touched.current.fullName = true;
              setFullName(e.target.value);
            }}
            minLength={2}
            maxLength={100}
            required
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={notifications}
            onChange={(e) => {
              touched.current.notifications = true;
              setNotifications(e.target.checked);
            }}
          />
          {a.notifications}
        </label>
        {profileMsg && (
          <p className={profileMsg.ok ? "notice" : "error"} role={profileMsg.ok ? "status" : "alert"}>
            {profileMsg.text}
          </p>
        )}
        <button type="submit" disabled={savingProfile}>
          {savingProfile ? a.saving : a.save}
        </button>
      </form>

      <form className="card form-stack" onSubmit={handlePasswordSubmit}>
        <h2>{a.passwordTitle}</h2>
        <label>
          {a.currentPassword}
          <input
            type="password"
            autoComplete="current-password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
        </label>
        <label>
          {a.newPassword}
          <input
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            aria-describedby="new-password-hint"
            required
          />
        </label>
        <p id="new-password-hint" className="hint">
          {t.register.passwordHint}
        </p>
        <label>
          {a.confirmPassword}
          <input
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
          />
        </label>
        {passwordMsg && (
          <p className={passwordMsg.ok ? "notice" : "error"} role={passwordMsg.ok ? "status" : "alert"}>
            {passwordMsg.text}
          </p>
        )}
        <button type="submit" disabled={savingPassword}>
          {savingPassword ? a.changingPassword : a.changePassword}
        </button>
      </form>
    </div>
  );
}
