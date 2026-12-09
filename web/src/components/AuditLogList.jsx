import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { formatDateTime } from "../format.js";
import { getMessages, translateError } from "../i18n.js";

const POSITIVE_ACTIONS = new Set([
  "BookingCreated",
  "BookingConfirmed",
  "RoomApproved",
  "UserUnblocked",
]);

const NEGATIVE_ACTIONS = new Set([
  "BookingRejected",
  "BookingCancelled",
  "RoomRejected",
  "UserBlocked",
  "NotificationFailed",
]);

function badgeClassForAction(action) {
  if (POSITIVE_ACTIONS.has(action)) return "badge badge-confirmed";
  if (NEGATIVE_ACTIONS.has(action)) return "badge badge-rejected";
  return "badge badge-pending";
}

function formatActor(entry, systemLabel) {
  if (entry.user_email) return entry.user_email;
  if (entry.actor_type === "System") return systemLabel;
  return "";
}

/**
 * Системний журнал дій для адміністратора (GET /admin/audit-logs, FR-013, US-002).
 * Підтримує фільтрацію за типом дії та ID користувача, а також посторінкове підвантаження.
 */
export default function AuditLogList({ session, lang = "uk" }) {
  const { access_token: token } = session;
  const [action, setAction] = useState("");
  const [userIdInput, setUserIdInput] = useState("");
  const [appliedUserId, setAppliedUserId] = useState("");
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const t = getMessages(lang);

  const fetchLogs = useCallback(
    async (offset = 0) => {
      setError("");
      setLoading(true);
      try {
        const result = await api.listAuditLogs(token, {
          action,
          user_id: appliedUserId.trim(),
          limit: 20,
          offset,
        });
        setPage((prev) =>
          offset === 0 ? result : { ...result, items: [...prev.items, ...result.items] }
        );
      } catch (err) {
        setError(translateError(err, lang));
      } finally {
        setLoading(false);
      }
    },
    [token, action, appliedUserId, lang]
  );

  useEffect(() => {
    void fetchLogs(0);
  }, [fetchLogs]);

  function handleFilterSubmit(event) {
    event.preventDefault();
    const trimmed = userIdInput.trim();
    if (trimmed === appliedUserId) {
      void fetchLogs(0);
    } else {
      setAppliedUserId(trimmed);
    }
  }

  function handleReset() {
    setAction("");
    setUserIdInput("");
    setAppliedUserId("");
  }

  return (
    <section className="card">
      <form className="filters" onSubmit={handleFilterSubmit}>
        <label>
          {t.audit.actionLabel}
          <select value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">{t.audit.allActions}</option>
            {Object.entries(t.audit.actionNames).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t.audit.userIdLabel}
          <input
            type="text"
            placeholder={t.audit.userIdPlaceholder}
            value={userIdInput}
            onChange={(e) => setUserIdInput(e.target.value)}
          />
        </label>
        <div className="inline">
          <button type="submit" disabled={loading}>
            {t.audit.filterApply}
          </button>
          {(action || userIdInput || appliedUserId) && (
            <button type="button" className="secondary" onClick={handleReset} disabled={loading}>
              {t.audit.clearFilter}
            </button>
          )}
        </div>
      </form>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {page && page.items.length === 0 && <p>{t.audit.empty}</p>}
      {page && page.items.length > 0 && (
        <ul className="list">
          {page.items.map((entry) => {
            const actorText = formatActor(entry, t.audit.systemActor);
            return (
              <li key={entry.id}>
                <div className="item">
                  <div className="item-head">
                    <strong className="time">{formatDateTime(entry.timestamp, lang)}</strong>
                    <span className={badgeClassForAction(entry.action)}>
                      {t.audit.actionNames[entry.action] || entry.action}
                    </span>
                  </div>
                  <div>
                    <span className="purpose">
                      {t.audit.entityNames[entry.entity_type] || entry.entity_type}
                    </span>{" "}
                    <code>{entry.entity_id}</code>
                  </div>
                  <div className="muted">
                    {actorText}
                    {actorText && entry.user_id ? " · " : ""}
                    {entry.user_id && <code>{entry.user_id}</code>}
                    {entry.details ? t.audit.detailsPrefix(entry.details) : ""}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {page?.pagination.has_more && (
        <button
          className="secondary"
          onClick={() => void fetchLogs(page.items.length)}
          disabled={loading}
        >
          {t.audit.loadMore}
        </button>
      )}
    </section>
  );
}

/* Використання ШІ: компонент створено за допомогою ШІ Gemini; перевірено учасником команди. */
