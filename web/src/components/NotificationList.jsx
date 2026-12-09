import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { formatDateTime } from "../format.js";
import { getMessages, translateErrorWithDetails } from "../i18n.js";

const EVENT_BADGE_CLASSES = {
  BookingConfirmed: "badge badge-confirmed",
  BookingRejected: "badge badge-rejected",
  BookingReminder: "badge badge-pending",
  BookingCancelledSlotClosed: "badge badge-cancelled",
};

function NotificationRow({ item, lang, t, onMarkRead }) {
  const badgeClass = EVENT_BADGE_CLASSES[item.event_type] || "badge";
  const eventLabel = t.notifications.events[item.event_type] || item.event_type;
  const message = lang === "en" ? item.message_en : item.message_ua;

  return (
    <li>
      <div>
        <div className="when">
          <strong className="time">{formatDateTime(item.created_at, lang)}</strong>
          <span className={badgeClass}>{eventLabel}</span>
          {!item.is_read && <span className="badge badge-pending">{t.notifications.unreadBadge}</span>}
        </div>
        <div className="purpose">{message}</div>
      </div>
      <div className="actions">
        {!item.is_read && (
          <button className="secondary" onClick={() => onMarkRead(item.id)}>
            {t.notifications.markRead}
          </button>
        )}
      </div>
    </li>
  );
}

/**
 * Список внутрішніх сповіщень користувача про статус бронювань (US-004, TC-010).
 */
export default function NotificationList({ session, lang = "uk", onUnreadChange }) {
  const { access_token: token } = session;
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const t = getMessages(lang);

  const loadNotifications = useCallback(
    async (offset = 0) => {
      setError("");
      setLoading(true);
      try {
        const result = await api.listNotifications(token, {
          unread_only: unreadOnly ? "true" : "",
          limit: 20,
          offset,
        });
        setPage((prev) =>
          offset === 0 ? result : { ...result, items: [...prev.items, ...result.items] }
        );
        if (offset === 0 && unreadOnly) {
          onUnreadChange?.(result.pagination.total);
        }
      } catch (err) {
        setError(translateErrorWithDetails(err, lang));
      } finally {
        setLoading(false);
      }
    },
    [token, unreadOnly, lang, onUnreadChange]
  );

  useEffect(() => {
    void loadNotifications(0);
  }, [loadNotifications]);

  async function handleMarkRead(notificationId) {
    setError("");
    try {
      const updated = await api.markNotificationRead(token, notificationId, true);
      setPage((prev) => {
        if (!prev) return prev;
        const nextItems = unreadOnly
          ? prev.items.filter((item) => item.id !== updated.id)
          : prev.items.map((item) => (item.id === updated.id ? updated : item));
        return { ...prev, items: nextItems };
      });
      onUnreadChange?.((prevCount) => Math.max(0, prevCount - 1));
    } catch (err) {
      setError(translateErrorWithDetails(err, lang));
    }
  }

  return (
    <section className="card">
      <div className="toolbar">
        <label className="check">
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(e) => setUnreadOnly(e.target.checked)}
          />
          {t.notifications.unreadOnly}
        </label>
        <button className="secondary" onClick={() => void loadNotifications(0)} disabled={loading}>
          {t.notifications.refresh}
        </button>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {page?.items.length === 0 && <p>{t.notifications.empty}</p>}
      {page?.items.length > 0 && (
        <ul className="list">
          {page.items.map((item) => (
            <NotificationRow
              key={item.id}
              item={item}
              lang={lang}
              t={t}
              onMarkRead={(id) => void handleMarkRead(id)}
            />
          ))}
        </ul>
      )}

      {page?.pagination.has_more && (
        <button
          className="secondary"
          onClick={() => void loadNotifications(page.items.length)}
          disabled={loading}
        >
          {t.bookings.loadMore}
        </button>
      )}
    </section>
  );
}

/* Використання ШІ: компонент створено за допомогою ШІ Gemini; перевірено учасником команди. */
