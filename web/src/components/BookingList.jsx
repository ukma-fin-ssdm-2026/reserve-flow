import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { STATUS_LABELS, allowedActions, formatDateTime, formatSlot } from "../format.js";

const ACTION_LABELS = {
  Cancelled: "Скасувати бронювання",
  Confirmed: "Підтвердити",
  Rejected: "Відхилити",
};

/**
 * Бронювання поточного користувача (GET /bookings): клієнт бачить свої,
 * постачальник — у своїх приміщеннях, адміністратор — усі.
 * Дії змінюють статус через PATCH /bookings/{id} за правилами D-03.
 */
export default function BookingList({ session }) {
  const { access_token: token, user } = session;
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [rejecting, setRejecting] = useState(null); // { id, reason }

  const load = useCallback(
    async (offset = 0) => {
      setError("");
      setLoading(true);
      try {
        const result = await api.listBookings(token, { status, limit: 20, offset });
        setPage((previous) =>
          offset === 0 ? result : { ...result, items: [...previous.items, ...result.items] }
        );
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    [token, status]
  );

  useEffect(() => {
    void load(0);
  }, [load]);

  async function changeStatus(booking, newStatus, reason) {
    setError("");
    setNotice("");
    try {
      const updated = await api.updateBooking(token, booking.id, newStatus, reason);
      setPage((current) => ({
        ...current,
        items: current.items.map((b) => (b.id === updated.id ? updated : b)),
      }));
      setRejecting(null);
      setNotice(`Статус змінено: ${STATUS_LABELS[newStatus]}.`);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="card">
      <div className="toolbar">
        <label>
          Статус
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Усі</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <button className="secondary" onClick={() => void load(0)} disabled={loading}>
          Оновити
        </button>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {notice && <p className="notice">{notice}</p>}

      {page && page.items.length === 0 && <p>Бронювань немає.</p>}
      {page && page.items.length > 0 && (
        <ul className="list">
          {page.items.map((booking) => (
            <li key={booking.id}>
              <div>
                {booking.slot && (
                  <div className="when">
                    <strong className="time">{formatSlot(booking.slot)}</strong>
                    <span className="muted">
                      {booking.slot.room_name} · {booking.slot.building}, ауд. {booking.slot.room_number}
                    </span>
                  </div>
                )}
                <span className="purpose">{booking.purpose}</span>{" "}
                <span className={`badge badge-${booking.status.toLowerCase()}`}>
                  {STATUS_LABELS[booking.status]}
                </span>
                <div className="muted">
                  Створено {formatDateTime(booking.created_at)}
                  {booking.reason ? ` · причина: ${booking.reason}` : ""}
                </div>
              </div>
              <div className="actions">
                {rejecting?.id === booking.id ? (
                  <form
                    className="inline"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void changeStatus(booking, "Rejected", rejecting.reason);
                    }}
                  >
                    <input
                      aria-label="Причина відхилення"
                      placeholder="Причина відхилення"
                      value={rejecting.reason}
                      onChange={(e) => setRejecting({ id: booking.id, reason: e.target.value })}
                      required
                      maxLength={500}
                    />
                    <button type="submit">OK</button>
                    <button type="button" className="secondary" onClick={() => setRejecting(null)}>
                      Назад
                    </button>
                  </form>
                ) : (
                  allowedActions(user.role, booking.status).map((action) => (
                    <button
                      key={action}
                      className={action === "Confirmed" ? "" : "secondary"}
                      onClick={() =>
                        action === "Rejected"
                          ? setRejecting({ id: booking.id, reason: "" })
                          : void changeStatus(booking, action)
                      }
                    >
                      {ACTION_LABELS[action]}
                    </button>
                  ))
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {page?.pagination.has_more && (
        <button className="secondary" onClick={() => void load(page.items.length)} disabled={loading}>
          Показати ще
        </button>
      )}
    </section>
  );
}
