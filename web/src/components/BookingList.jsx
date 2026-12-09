import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { allowedActions, formatDateTime, formatSlot } from "../format.js";
import { getMessages, translateBuilding, translateError, translateRoomName } from "../i18n.js";
import RefreshButton from "./RefreshButton.jsx";

/** Постачальник може закрити слот активного бронювання, поки слот не почався (FR-009). */
function canCloseSlot(role, booking) {
  return (
    role === "Provider" &&
    (booking.status === "Pending" || booking.status === "Confirmed") &&
    booking.slot &&
    new Date(booking.slot.start_time) > new Date()
  );
}

/**
 * Бронювання поточного користувача (GET /bookings): клієнт бачить свої,
 * постачальник — у своїх приміщеннях, адміністратор — усі.
 * Дії змінюють статус через PATCH /bookings/{id} за правилами D-03.
 * Постачальник може закрити слот з активним бронюванням (PATCH /slots/{id}) лише після
 * окремого підтвердження: форма попереджає, що бронювання буде скасовано (FR-009).
 */
export default function BookingList({ session, lang = "uk" }) {
  const { access_token: token, user } = session;
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [rejecting, setRejecting] = useState(null); // { id, reason }
  const [closing, setClosing] = useState(null); // { id, reason } — закриття слота (FR-009)
  const t = getMessages(lang);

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
        setError(translateError(err, lang));
      } finally {
        setLoading(false);
      }
    },
    [token, status, lang]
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
      setNotice(t.bookings.statusChanged(t.statuses[newStatus]));
    } catch (err) {
      setError(translateError(err, lang));
    }
  }

  async function closeSlot(booking, reason) {
    setError("");
    setNotice("");
    try {
      await api.updateSlot(token, booking.slot_id, false, reason, true);
      setClosing(null);
      setNotice(t.slots.slotClosedBookingCancelled);
      await load(0);
    } catch (err) {
      setError(translateError(err, lang));
    }
  }

  return (
    <section className="card">
      <div className="toolbar">
        <label>
          {t.bookings.statusLabel}
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">{t.bookings.allStatuses}</option>
            {Object.entries(t.statuses).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <RefreshButton
          label={t.bookings.refresh}
          onClick={() => void load(0)}
          disabled={loading}
        />
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {notice && <p className="notice">{notice}</p>}

      {page && page.items.length === 0 && <p>{t.bookings.empty}</p>}
      {page && page.items.length > 0 && (
        <ul className="list">
          {page.items.map((booking) => (
            <li key={booking.id}>
              <div className="item">
                {booking.slot && (
                  <div className="when">
                    <strong className="time">{formatSlot(booking.slot, lang)}</strong>
                    <span className="muted">
                      {translateRoomName(booking.slot.room_name, lang)} ·{" "}
                      {translateBuilding(booking.slot.building, lang)}, {t.slots.roomNumberPrefix}{" "}
                      {booking.slot.room_number}
                    </span>
                  </div>
                )}
                <div className="item-head">
                  <span className="purpose">{booking.purpose}</span>
                  <span className={`badge badge-${booking.status.toLowerCase()}`}>
                    {t.statuses[booking.status]}
                  </span>
                </div>
                <div className="muted">
                  {t.bookings.createdAt(formatDateTime(booking.created_at, lang))}
                  {booking.reason ? t.bookings.reasonPrefix(booking.reason) : ""}
                </div>
              </div>
              <div className="actions">
                {closing?.id === booking.id ? (
                  <form
                    className="inline confirm-close"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void closeSlot(booking, closing.reason);
                    }}
                  >
                    <p className="warning" role="alert">
                      {t.slots.closeWithBookingWarning}
                    </p>
                    <input
                      aria-label={t.slots.closureLabel}
                      placeholder={t.slots.closureLabel}
                      value={closing.reason}
                      onChange={(e) => setClosing({ id: booking.id, reason: e.target.value })}
                      required
                      maxLength={200}
                    />
                    <button type="submit">{t.slots.closeAndCancel}</button>
                    <button type="button" className="secondary" onClick={() => setClosing(null)}>
                      {t.bookings.back}
                    </button>
                  </form>
                ) : rejecting?.id === booking.id ? (
                  <form
                    className="inline"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void changeStatus(booking, "Rejected", rejecting.reason);
                    }}
                  >
                    <input
                      aria-label={t.bookings.rejectionReasonLabel}
                      placeholder={t.bookings.rejectionReasonLabel}
                      value={rejecting.reason}
                      onChange={(e) => setRejecting({ id: booking.id, reason: e.target.value })}
                      required
                      maxLength={500}
                    />
                    <button type="submit">{t.slots.confirmOk}</button>
                    <button type="button" className="secondary" onClick={() => setRejecting(null)}>
                      {t.bookings.back}
                    </button>
                  </form>
                ) : (
                  <>
                    {allowedActions(user.role, booking.status).map((action) => (
                      <button
                        key={action}
                        className={action === "Confirmed" ? "" : "secondary"}
                        onClick={() =>
                          action === "Rejected"
                            ? setRejecting({ id: booking.id, reason: "" })
                            : void changeStatus(booking, action)
                        }
                      >
                        {t.actions[action]}
                      </button>
                    ))}
                    {canCloseSlot(user.role, booking) && (
                      <button
                        className="secondary"
                        onClick={() => {
                          setRejecting(null);
                          setClosing({ id: booking.id, reason: "" });
                        }}
                      >
                        {t.slots.closeAction}
                      </button>
                    )}
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {page?.pagination.has_more && (
        <button className="secondary" onClick={() => void load(page.items.length)} disabled={loading}>
          {t.bookings.loadMore}
        </button>
      )}
    </section>
  );
}
