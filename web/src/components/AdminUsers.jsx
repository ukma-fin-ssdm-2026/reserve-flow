import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { getMessages, translateErrorWithDetails } from "../i18n.js";
import RefreshButton from "./RefreshButton.jsx";

function UserBlockControls({ user, confirming, setConfirming, onToggleBlock, t }) {
  if (user.role === "Admin") {
    return <span className="muted">{t.users.adminProtected}</span>;
  }
  if (user.is_blocked) {
    return (
      <button className="secondary" onClick={() => onToggleBlock(user.id, false)}>
        {t.users.unblockAction}
      </button>
    );
  }
  if (confirming?.id === user.id) {
    return (
      <form
        className="inline"
        onSubmit={(e) => {
          e.preventDefault();
          onToggleBlock(user.id, true, confirming.reason);
        }}
      >
        <input
          aria-label={t.users.blockReasonPlaceholder}
          placeholder={t.users.blockReasonPlaceholder}
          value={confirming.reason}
          onChange={(e) => setConfirming({ id: user.id, reason: e.target.value })}
          maxLength={500}
        />
        <button type="submit">{t.users.confirmBlock}</button>
        <button type="button" className="secondary" onClick={() => setConfirming(null)}>
          {t.slots.cancel}
        </button>
      </form>
    );
  }
  return (
    <button className="secondary" onClick={() => setConfirming({ id: user.id, reason: "" })}>
      {t.users.blockAction}
    </button>
  );
}

function UserRoleSelect({ user, onChangeRole, t }) {
  if (user.role === "Admin") return null;
  return (
    <label className="inline">
      {t.users.roleChangeLabel}
      <select value={user.role} onChange={(e) => onChangeRole(user.id, e.target.value)}>
        {Object.entries(t.roles).map(([code, label]) => (
          <option key={code} value={code}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}

function UserRow({ user, confirming, setConfirming, onToggleBlock, onChangeRole, t }) {
  const statusBadgeClass = user.is_blocked ? "badge badge-rejected" : "badge badge-confirmed";
  const statusLabel = user.is_blocked ? t.users.blockedBadge : t.users.activeBadge;
  const roleLabel = t.roles[user.role] || user.role;

  return (
    <li>
      <div className="item">
        <div className="item-head">
          <strong className="purpose">{user.full_name}</strong>
          <span className="tags">
            <span className="badge">{roleLabel}</span>
            <span className={statusBadgeClass}>{statusLabel}</span>
          </span>
        </div>
        <div className="muted">
          {user.email} · <code>{user.id}</code>
        </div>
      </div>
      <div className="actions">
        <UserRoleSelect user={user} onChangeRole={onChangeRole} t={t} />
        <UserBlockControls
          user={user}
          confirming={confirming}
          setConfirming={setConfirming}
          onToggleBlock={onToggleBlock}
          t={t}
        />
      </div>
    </li>
  );
}

/**
 * Адмін-панель керування обліковими записами користувачів (US-008, FR-012):
 * перегляд списку, фільтрація за роллю/станом, зміна ролі (FR-001), блокування з підтвердженням
 * і розблокування.
 */
export default function AdminUsers({ session, lang = "uk" }) {
  const { access_token: token } = session;
  const [roleFilter, setRoleFilter] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [confirming, setConfirming] = useState(null);
  const t = getMessages(lang);

  const loadUsers = useCallback(
    async (offset = 0) => {
      setError("");
      setLoading(true);
      try {
        const query = { role: roleFilter, limit: 20, offset };
        if (stateFilter !== "") {
          query.is_blocked = stateFilter === "blocked";
        }
        const result = await api.listAdminUsers(token, query);
        setPage((prev) =>
          offset === 0 ? result : { ...result, items: [...prev.items, ...result.items] }
        );
      } catch (err) {
        setError(translateErrorWithDetails(err, lang));
      } finally {
        setLoading(false);
      }
    },
    [token, roleFilter, stateFilter, lang]
  );

  useEffect(() => {
    void loadUsers(0);
  }, [loadUsers]);

  function replaceUser(updated) {
    setPage((prev) => ({
      ...prev,
      items: prev.items.map((u) => (u.id === updated.id ? updated : u)),
    }));
  }

  async function handleChangeRole(userId, role) {
    setError("");
    setNotice("");
    try {
      const updated = await api.setUserRole(token, userId, role);
      replaceUser(updated);
      setNotice(t.users.roleChangedNotice(t.roles[updated.role] || updated.role));
    } catch (err) {
      setError(translateErrorWithDetails(err, lang));
    }
  }

  async function handleToggleBlock(userId, isBlocked, reason) {
    setError("");
    setNotice("");
    try {
      const updated = await api.setUserBlocked(token, userId, isBlocked, reason?.trim() || undefined);
      replaceUser(updated);
      setConfirming(null);
      if (!isBlocked) {
        setNotice(t.users.unblockedNotice);
      } else {
        setNotice(
          updated.role === "Provider" ? t.users.blockedProviderNotice : t.users.blockedNotice
        );
      }
    } catch (err) {
      setError(translateErrorWithDetails(err, lang));
    }
  }

  return (
    <section className="card">
      <div className="toolbar">
        <label>
          {t.users.roleLabel}
          <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
            <option value="">{t.users.allRoles}</option>
            {Object.entries(t.roles).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t.users.stateLabel}
          <select value={stateFilter} onChange={(e) => setStateFilter(e.target.value)}>
            <option value="">{t.users.allStates}</option>
            <option value="active">{t.users.activeOnly}</option>
            <option value="blocked">{t.users.blockedOnly}</option>
          </select>
        </label>
        <RefreshButton
          label={t.rooms.refresh}
          onClick={() => void loadUsers(0)}
          disabled={loading}
        />
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {notice && <p className="notice">{notice}</p>}

      {page?.items.length === 0 && <p>{t.users.empty}</p>}
      {page?.items.length > 0 && (
        <ul className="list">
          {page.items.map((user) => (
            <UserRow
              key={user.id}
              user={user}
              confirming={confirming}
              setConfirming={setConfirming}
              onToggleBlock={(id, blocked, reason) => void handleToggleBlock(id, blocked, reason)}
              onChangeRole={(id, role) => void handleChangeRole(id, role)}
              t={t}
            />
          ))}
        </ul>
      )}

      {page?.pagination.has_more && (
        <button
          className="secondary"
          onClick={() => void loadUsers(page.items.length)}
          disabled={loading}
        >
          {t.bookings.loadMore}
        </button>
      )}
    </section>
  );
}

/* Використання ШІ: компонент створено за допомогою ШІ Gemini; перевірено учасником команди.
   Зміну ролі додано за допомогою ШІ Claude. */
