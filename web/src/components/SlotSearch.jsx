import { useRef, useState } from "react";
import { api } from "../api.js";
import { formatTime, groupSlotsByDay } from "../format.js";
import { BUILDINGS, getMessages, translateError } from "../i18n.js";

// Максимум API — 100 на сторінку. API повертає і слоти, що вже почались (бронювати їх не можна),
// тож якщо на сторінці лише такі, довантажуємо наступну (не більше MAX_EXTRA_PAGES разів).
const PAGE_SIZE = 100;
const MAX_EXTRA_PAGES = 5;

const EMPTY_FILTERS = {
  date: "",
  start: "",
  end: "",
  capacity: "",
  building: "",
  has_projector: false,
  is_shelter: false,
};

function toQuery(filters, offset) {
  return {
    date: filters.date,
    start: filters.start,
    end: filters.end,
    capacity: filters.capacity,
    building: filters.building,
    has_projector: filters.has_projector ? "true" : "",
    is_shelter: filters.is_shelter ? "true" : "",
    limit: PAGE_SIZE,
    offset,
  };
}

function formatRoomSummary(room, lang, tSlots) {
  if (!room) return tSlots.roomFallback;
  const name = lang === "en" ? room.name_en || room.name_ua : room.name_ua;
  const building = lang === "en" ? room.building_en || room.building_ua : room.building_ua;
  const projector = room.has_projector ? tSlots.projectorTag : "";
  const shelter = room.is_shelter ? tSlots.shelterTag : "";
  return `${name} · ${building}, ${tSlots.roomNumberPrefix} ${room.room_number} · ${tSlots.seats(room.capacity)}${projector}${shelter}`;
}

/**
 * Пошук вільних слотів (GET /slots, FR-003/FR-004).
 * Клієнт бронює слот (POST /bookings), постачальник закриває слот (PATCH /slots/{id}).
 */
export default function SlotSearch({ session, lang = "uk" }) {
  const { access_token: token, user } = session;
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(null);
  const [rooms, setRooms] = useState({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  // { slotId, text, needsConfirm } — needsConfirm: сервер відповів 409, бо на слоті вже є
  // бронювання, і постачальник має окремо підтвердити його скасування (FR-009)
  const [active, setActive] = useState(null);
  const roomCache = useRef({});
  const t = getMessages(lang);

  function update(field, value) {
    setFilters((current) => ({ ...current, [field]: value }));
  }

  async function loadRooms(slots) {
    const missing = [...new Set(slots.map((s) => s.room_id))].filter(
      (id) => !(id in roomCache.current)
    );
    await Promise.all(
      missing.map(async (id) => {
        try {
          roomCache.current[id] = await api.getRoom(token, id);
        } catch {
          roomCache.current[id] = null;
        }
      })
    );
    setRooms({ ...roomCache.current });
  }

  async function search(offset = 0) {
    setError("");
    setNotice("");
    setLoading(true);
    try {
      let result = await api.searchSlots(token, toQuery(filters, offset));
      let items = result.items;
      for (let extra = 0; extra < MAX_EXTRA_PAGES; extra += 1) {
        const hasUpcoming = items.some((slot) => new Date(slot.start_time) > new Date());
        if (hasUpcoming || !result.pagination.has_more) break;
        result = await api.searchSlots(token, toQuery(filters, offset + items.length));
        items = [...items, ...result.items];
      }
      const loaded = { ...result, items };
      setPage((previous) =>
        offset === 0 ? loaded : { ...loaded, items: [...previous.items, ...loaded.items] }
      );
      await loadRooms(items);
    } catch (err) {
      setError(translateError(err, lang));
    } finally {
      setLoading(false);
    }
  }

  async function confirmAction(slot) {
    setError("");
    setNotice("");
    try {
      if (user.role === "Client") {
        await api.createBooking(token, slot.id, active.text);
        setNotice(t.slots.bookingCreated);
      } else {
        await api.updateSlot(token, slot.id, false, active.text, Boolean(active.needsConfirm));
        setNotice(active.needsConfirm ? t.slots.slotClosedBookingCancelled : t.slots.slotClosed);
      }
      setActive(null);
      setPage((current) => ({
        ...current,
        items: current.items.filter((s) => s.id !== slot.id),
      }));
    } catch (err) {
      if (err?.code === "ACTIVE_BOOKING_NEEDS_CONFIRMATION" && user.role === "Provider") {
        setActive({ ...active, needsConfirm: true });
        return;
      }
      setError(translateError(err, lang));
    }
  }

  const view = page ? groupSlotsByDay(page.items, new Date(), lang) : { groups: [], hiddenPast: 0 };
  const canAct = user.role === "Client" || user.role === "Provider";
  const actionLabel = user.role === "Client" ? t.slots.bookAction : t.slots.closeAction;
  const inputLabel = user.role === "Client" ? t.slots.purposeLabel : t.slots.closureLabel;

  return (
    <section>
      <form
        className="card filters"
        onSubmit={(e) => {
          e.preventDefault();
          void search(0);
        }}
      >
        <label>
          {t.filters.date}
          <input type="date" value={filters.date} onChange={(e) => update("date", e.target.value)} />
        </label>
        <label>
          {t.filters.start}
          <input type="time" value={filters.start} onChange={(e) => update("start", e.target.value)} />
        </label>
        <label>
          {t.filters.end}
          <input type="time" value={filters.end} onChange={(e) => update("end", e.target.value)} />
        </label>
        <label>
          {t.filters.capacity}
          <input
            type="number"
            min="1"
            max="500"
            value={filters.capacity}
            onChange={(e) => update("capacity", e.target.value)}
          />
        </label>
        <label>
          {t.filters.building}
          <select value={filters.building} onChange={(e) => update("building", e.target.value)}>
            <option value="">{t.filters.anyBuilding}</option>
            {BUILDINGS.map((b) => (
              <option key={b.value} value={b.value}>
                {b[lang] || b.uk}
              </option>
            ))}
          </select>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={filters.has_projector}
            onChange={(e) => update("has_projector", e.target.checked)}
          />
          {t.filters.projector}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={filters.is_shelter}
            onChange={(e) => update("is_shelter", e.target.checked)}
          />
          {t.filters.shelter}
        </label>
        <button type="submit" disabled={loading}>
          {loading ? t.filters.searching : t.filters.search}
        </button>
      </form>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {notice && <p className="notice">{notice}</p>}

      {page && (
        <div className="card">
          <p className="muted">
            {t.slots.foundTotal(page.pagination.total)}
            {view.hiddenPast > 0 && t.slots.hiddenPast(view.hiddenPast)}
          </p>
          {view.groups.length === 0 ? (
            <p>{t.slots.empty}</p>
          ) : (
            view.groups.map((group) => (
              <div key={group.key} className="day">
                <h3 className="day-heading">{group.heading}</h3>
                <ul className="list">
                  {group.slots.map((slot) => {
                    const room = rooms[slot.room_id];
                    return (
                      <li key={slot.id}>
                        <div>
                          <strong className="time">
                            {formatTime(slot.start_time, lang)}–{formatTime(slot.end_time, lang)}
                          </strong>
                          <div className="muted">{formatRoomSummary(room, lang, t.slots)}</div>
                        </div>
                        {canAct &&
                          (active?.slotId === slot.id ? (
                            <form
                              className="inline"
                              onSubmit={(e) => {
                                e.preventDefault();
                                void confirmAction(slot);
                              }}
                            >
                              {active.needsConfirm && (
                                <p className="warning" role="alert">
                                  {t.slots.closeWithBookingWarning}
                                </p>
                              )}
                              <input
                                aria-label={inputLabel}
                                placeholder={inputLabel}
                                value={active.text}
                                onChange={(e) =>
                                  setActive({ ...active, slotId: slot.id, text: e.target.value })
                                }
                                required
                                minLength={user.role === "Client" ? 3 : 1}
                                maxLength={200}
                              />
                              <button type="submit">
                                {active.needsConfirm ? t.slots.closeAndCancel : t.slots.confirmOk}
                              </button>
                              <button
                                type="button"
                                className="secondary"
                                onClick={() => setActive(null)}
                              >
                                {t.slots.cancel}
                              </button>
                            </form>
                          ) : (
                            <button onClick={() => setActive({ slotId: slot.id, text: "" })}>
                              {actionLabel}
                            </button>
                          ))}
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))
          )}
          {page.pagination.has_more && (
            <button
              className="secondary"
              onClick={() => void search(page.items.length)}
              disabled={loading}
            >
              {t.slots.loadMore}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
