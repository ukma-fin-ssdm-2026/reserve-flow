import { useRef, useState } from "react";
import { api } from "../api.js";
import { formatTime, groupSlotsByDay } from "../format.js";

const BUILDINGS = [
  "Корпус 1",
  "Корпус 2",
  "Корпус 3",
  "Корпус 4",
  "Корпус 5",
  "Корпус 6",
  "Корпус 7",
  "Корпус 8",
  "Корпус 9",
  "Корпус 10",
  "КМЦ",
  "Наукова бібліотека",
  "Історико-музейний комплекс НаУКМА",
];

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

/**
 * Пошук вільних слотів (GET /slots, FR-003/FR-004).
 * Клієнт бронює слот (POST /bookings), постачальник закриває слот (PATCH /slots/{id}).
 */
export default function SlotSearch({ session }) {
  const { access_token: token, user } = session;
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(null);
  const [rooms, setRooms] = useState({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(null); // { slotId, text }
  const roomCache = useRef({});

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
      setError(err.message);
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
        setNotice("Бронювання створено — воно очікує підтвердження постачальника.");
      } else {
        await api.updateSlot(token, slot.id, false, active.text);
        setNotice("Слот закрито.");
      }
      setActive(null);
      setPage((current) => ({
        ...current,
        items: current.items.filter((s) => s.id !== slot.id),
      }));
    } catch (err) {
      setError(err.message);
    }
  }

  const view = page ? groupSlotsByDay(page.items) : { groups: [], hiddenPast: 0 };
  const canAct = user.role === "Client" || user.role === "Provider";
  const actionLabel = user.role === "Client" ? "Забронювати" : "Закрити слот";
  const inputLabel = user.role === "Client" ? "Мета бронювання" : "Причина закриття";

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
          Дата
          <input type="date" value={filters.date} onChange={(e) => update("date", e.target.value)} />
        </label>
        <label>
          Від
          <input type="time" value={filters.start} onChange={(e) => update("start", e.target.value)} />
        </label>
        <label>
          До
          <input type="time" value={filters.end} onChange={(e) => update("end", e.target.value)} />
        </label>
        <label>
          Місткість від
          <input
            type="number"
            min="1"
            max="500"
            value={filters.capacity}
            onChange={(e) => update("capacity", e.target.value)}
          />
        </label>
        <label>
          Корпус
          <select value={filters.building} onChange={(e) => update("building", e.target.value)}>
            <option value="">Будь-який</option>
            {BUILDINGS.map((b) => (
              <option key={b} value={b}>
                {b}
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
          Проєктор
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={filters.is_shelter}
            onChange={(e) => update("is_shelter", e.target.checked)}
          />
          Укриття
        </label>
        <button type="submit" disabled={loading}>
          {loading ? "Пошук…" : "Знайти"}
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
            Знайдено вільних слотів: {page.pagination.total}
            {view.hiddenPast > 0 && ` · приховано тих, що вже почались: ${view.hiddenPast}`}
          </p>
          {view.groups.length === 0 ? (
            <p>Немає вільних слотів за цими фільтрами.</p>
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
                        {formatTime(slot.start_time)}–{formatTime(slot.end_time)}
                      </strong>
                      <div className="muted">
                        {room
                          ? `${room.name_ua} · ${room.building_ua}, ауд. ${room.room_number} · ${room.capacity} місць` +
                            `${room.has_projector ? " · проєктор" : ""}${room.is_shelter ? " · укриття" : ""}`
                          : "Приміщення"}
                      </div>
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
                          <input
                            aria-label={inputLabel}
                            placeholder={inputLabel}
                            value={active.text}
                            onChange={(e) => setActive({ slotId: slot.id, text: e.target.value })}
                            required
                            minLength={user.role === "Client" ? 3 : 1}
                            maxLength={200}
                          />
                          <button type="submit">OK</button>
                          <button type="button" className="secondary" onClick={() => setActive(null)}>
                            Скасувати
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
            <button className="secondary" onClick={() => void search(page.items.length)} disabled={loading}>
              Показати ще
            </button>
          )}
        </div>
      )}
    </section>
  );
}
