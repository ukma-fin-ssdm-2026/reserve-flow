import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { BUILDINGS, getMessages, translateBuilding, translateErrorWithDetails } from "../i18n.js";
import RefreshButton from "./RefreshButton.jsx";

const EMPTY_ROOM_FORM = {
  name_ua: "",
  name_en: "",
  building_ua: BUILDINGS[0].value,
  room_number: "",
  capacity: "30",
  has_projector: false,
  is_shelter: false,
};

const MODERATION_BADGE = {
  Approved: "badge badge-confirmed",
  Rejected: "badge badge-rejected",
  Pending: "badge badge-pending",
};

function toFormValues(room) {
  if (!room) return EMPTY_ROOM_FORM;
  return {
    name_ua: room.name_ua,
    name_en: room.name_en || "",
    building_ua: room.building_ua,
    room_number: room.room_number,
    capacity: String(room.capacity),
    has_projector: Boolean(room.has_projector),
    is_shelter: Boolean(room.is_shelter),
  };
}

function formatRoomSubtitle(room, lang, t) {
  const base = `${translateBuilding(room.building_ua, lang)}, ${t.slots.roomNumberPrefix} ${room.room_number} · ${t.slots.seats(room.capacity)}`;
  const proj = room.has_projector ? t.slots.projectorTag : "";
  const shelter = room.is_shelter ? t.slots.shelterTag : "";
  return `${base}${proj}${shelter}`;
}

function formatRoomExtraLine(room, isAdmin, t) {
  const providerPart =
    isAdmin && room.provider_email ? t.rooms.providerPrefix(room.provider_email) : "";
  const reasonPart = room.decision_reason ? t.bookings.reasonPrefix(room.decision_reason) : "";
  return `${providerPart}${reasonPart}`;
}

function RoomRequestForm({ initialRoom, lang, saving, onSave, onCancel }) {
  const [form, setForm] = useState(() => toFormValues(initialRoom));
  const t = getMessages(lang);

  function setField(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function handleSubmit(event) {
    event.preventDefault();
    const payload = {
      name_ua: form.name_ua.trim(),
      building_ua: form.building_ua,
      room_number: form.room_number.trim(),
      capacity: Number(form.capacity),
      has_projector: form.has_projector,
      is_shelter: form.is_shelter,
    };
    if (form.name_en.trim()) {
      payload.name_en = form.name_en.trim();
    }
    onSave(payload);
  }

  return (
    <form className="card form-stack" onSubmit={handleSubmit}>
      <h2>{initialRoom ? t.rooms.editTitle : t.rooms.addTitle}</h2>
      <div className="filters">
        <label>
          {t.rooms.nameUa}
          <input
            type="text"
            value={form.name_ua}
            onChange={(e) => setField("name_ua", e.target.value)}
            minLength={2}
            maxLength={120}
            required
          />
        </label>
        <label>
          {t.rooms.nameEn}
          <input
            type="text"
            value={form.name_en}
            onChange={(e) => setField("name_en", e.target.value)}
            maxLength={120}
          />
        </label>
        <label>
          {t.filters.building}
          <select
            value={form.building_ua}
            onChange={(e) => setField("building_ua", e.target.value)}
          >
            {BUILDINGS.map((b) => (
              <option key={b.value} value={b.value}>
                {b[lang] || b.uk}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t.rooms.roomNumber}
          <input
            type="text"
            value={form.room_number}
            onChange={(e) => setField("room_number", e.target.value)}
            minLength={1}
            maxLength={20}
            required
          />
        </label>
        <label>
          {t.rooms.capacity}
          <input
            type="number"
            min="1"
            max="500"
            value={form.capacity}
            onChange={(e) => setField("capacity", e.target.value)}
            required
          />
        </label>
      </div>
      <div className="inline">
        <label className="check">
          <input
            type="checkbox"
            checked={form.has_projector}
            onChange={(e) => setField("has_projector", e.target.checked)}
          />
          {t.filters.projector}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={form.is_shelter}
            onChange={(e) => setField("is_shelter", e.target.checked)}
          />
          {t.filters.shelter}
        </label>
      </div>
      <div className="inline">
        <button type="submit" disabled={saving}>
          {saving ? t.rooms.submitting : t.rooms.submitRequest}
        </button>
        <button type="button" className="secondary" onClick={onCancel} disabled={saving}>
          {t.slots.cancel}
        </button>
      </div>
    </form>
  );
}

function AdminModerationControls({ roomId, rejectDraft, setRejectDraft, onDecide, t }) {
  if (rejectDraft?.id === roomId) {
    return (
      <form
        className="inline"
        onSubmit={(e) => {
          e.preventDefault();
          onDecide(roomId, "Rejected", rejectDraft.reason);
        }}
      >
        <input
          aria-label={t.rooms.rejectionReason}
          placeholder={t.rooms.rejectionReason}
          value={rejectDraft.reason}
          onChange={(e) => setRejectDraft({ id: roomId, reason: e.target.value })}
          minLength={3}
          maxLength={500}
          required
        />
        <button type="submit">{t.slots.confirmOk}</button>
        <button type="button" className="secondary" onClick={() => setRejectDraft(null)}>
          {t.bookings.back}
        </button>
      </form>
    );
  }

  return (
    <>
      <button onClick={() => onDecide(roomId, "Approved")}>{t.rooms.approveAction}</button>
      <button className="secondary" onClick={() => setRejectDraft({ id: roomId, reason: "" })}>
        {t.rooms.rejectAction}
      </button>
    </>
  );
}

function AdminProviderControls({ room, providers, draft, setDraft, onAssign, t }) {
  const candidates = (providers || []).filter((p) => p.id !== room.provider_id);

  if (draft?.roomId !== room.id) {
    return (
      <button
        className={room.provider_blocked ? "" : "secondary"}
        onClick={() => setDraft({ roomId: room.id, providerId: "" })}
      >
        {t.rooms.changeProviderAction}
      </button>
    );
  }

  if (providers && candidates.length === 0) {
    return (
      <span className="inline">
        <span className="muted">{t.rooms.noActiveProviders}</span>
        <button type="button" className="secondary" onClick={() => setDraft(null)}>
          {t.bookings.back}
        </button>
      </span>
    );
  }

  return (
    <form
      className="inline"
      onSubmit={(e) => {
        e.preventDefault();
        onAssign(room.id, draft.providerId);
      }}
    >
      <select
        aria-label={t.rooms.newProviderLabel}
        value={draft.providerId}
        onChange={(e) => setDraft({ roomId: room.id, providerId: e.target.value })}
        disabled={!providers}
        required
      >
        <option value="">{t.rooms.newProviderLabel}</option>
        {candidates.map((p) => (
          <option key={p.id} value={p.id}>
            {p.full_name} ({p.email})
          </option>
        ))}
      </select>
      <button type="submit">{t.rooms.assignProviderAction}</button>
      <button type="button" className="secondary" onClick={() => setDraft(null)}>
        {t.bookings.back}
      </button>
    </form>
  );
}

function RoomRow({
  room,
  role,
  lang,
  t,
  rejectDraft,
  setRejectDraft,
  onEdit,
  onDecide,
  providers,
  providerDraft,
  setProviderDraft,
  onAssign,
}) {
  const isAdmin = role === "Admin";
  const displayName = lang === "en" && room.name_en ? room.name_en : room.name_ua;
  const badgeClass = MODERATION_BADGE[room.moderation_status] || "badge";
  const statusText = t.rooms.statuses[room.moderation_status] || room.moderation_status;
  const extraLine = formatRoomExtraLine(room, isAdmin, t);

  return (
    <li>
      <div className="item">
        <div className="item-head">
          <strong className="purpose">{displayName}</strong>
          <span className="tags">
            <span className={badgeClass}>{statusText}</span>
            {room.provider_blocked && (
              <span className="badge badge-rejected">{t.rooms.frozenBadge}</span>
            )}
          </span>
        </div>
        <div className="muted">{formatRoomSubtitle(room, lang, t)}</div>
        {extraLine && <div className="muted">{extraLine}</div>}
      </div>
      <div className="actions">
        {role === "Provider" && (
          <button className="secondary" onClick={() => onEdit(room)}>
            {t.rooms.editAction}
          </button>
        )}
        {isAdmin && room.moderation_status === "Pending" && (
          <AdminModerationControls
            roomId={room.id}
            rejectDraft={rejectDraft}
            setRejectDraft={setRejectDraft}
            onDecide={onDecide}
            t={t}
          />
        )}
        {isAdmin && rejectDraft?.id !== room.id && (
          <AdminProviderControls
            room={room}
            providers={providers}
            draft={providerDraft}
            setDraft={setProviderDraft}
            onAssign={onAssign}
            t={t}
          />
        )}
      </div>
    </li>
  );
}

/**
 * Керування приміщеннями та їх модерація (FR-011, US-001):
 * - Постачальник подає запити на додавання або редагування власних приміщень;
 * - Адміністратор переглядає запити постачальників, погоджує або відхиляє їх із причиною
 *   і призначає приміщенню іншого постачальника — так розморожуються приміщення
 *   заблокованого постачальника (FR-012).
 */
export default function RoomManager({ session, lang = "uk" }) {
  const { access_token: token, user } = session;
  const isAdmin = user.role === "Admin";
  const isProvider = user.role === "Provider";
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [savingForm, setSavingForm] = useState(false);
  const [formState, setFormState] = useState(null);
  const [rejectDraft, setRejectDraft] = useState(null);
  const [providerDraft, setProviderDraft] = useState(null); // { roomId, providerId }
  const [providers, setProviders] = useState(null); // активні постачальники для адміна
  const t = getMessages(lang);

  const loadRooms = useCallback(
    async (offset = 0) => {
      setError("");
      setLoading(true);
      try {
        const loader = isAdmin ? api.listAdminRooms : api.listRooms;
        const result = await loader(token, { status: statusFilter, limit: 20, offset });
        setPage((prev) =>
          offset === 0 ? result : { ...result, items: [...prev.items, ...result.items] }
        );
      } catch (err) {
        setError(translateErrorWithDetails(err, lang));
      } finally {
        setLoading(false);
      }
    },
    [token, isAdmin, statusFilter, lang]
  );

  useEffect(() => {
    void loadRooms(0);
  }, [loadRooms]);

  async function handleSaveRoom(payload) {
    setError("");
    setNotice("");
    setSavingForm(true);
    try {
      if (formState?.mode === "edit" && formState.room) {
        await api.editRoom(token, formState.room.id, payload);
      } else {
        await api.createRoom(token, payload);
      }
      setFormState(null);
      setNotice(t.rooms.submittedNotice);
      await loadRooms(0);
    } catch (err) {
      setError(translateErrorWithDetails(err, lang));
    } finally {
      setSavingForm(false);
    }
  }

  async function openProviderDraft(draft) {
    setProviderDraft(draft);
    if (!draft || providers) return;
    try {
      const result = await api.listAdminUsers(token, {
        role: "Provider",
        is_blocked: "false",
        limit: 100,
      });
      setProviders(result.items);
    } catch (err) {
      setProviderDraft(null);
      setError(translateErrorWithDetails(err, lang));
    }
  }

  async function handleAssignProvider(roomId, providerId) {
    setError("");
    setNotice("");
    try {
      const updated = await api.reassignRoomProvider(token, roomId, providerId);
      setPage((prev) => ({
        ...prev,
        items: prev.items.map((r) => (r.id === updated.id ? updated : r)),
      }));
      setProviderDraft(null);
      setNotice(t.rooms.providerChangedNotice);
    } catch (err) {
      setError(translateErrorWithDetails(err, lang));
    }
  }

  async function handleDecision(roomId, decision, reason) {
    setError("");
    setNotice("");
    try {
      const updated = await api.moderateRoom(token, roomId, decision, reason);
      setPage((prev) => ({
        ...prev,
        items: prev.items.map((r) => (r.id === updated.id ? updated : r)),
      }));
      setRejectDraft(null);
      setNotice(decision === "Approved" ? t.rooms.approvedNotice : t.rooms.rejectedNotice);
    } catch (err) {
      setError(translateErrorWithDetails(err, lang));
    }
  }

  return (
    <>
      {isProvider && formState && (
        <RoomRequestForm
          key={formState.room?.id || "new"}
          initialRoom={formState.room}
          lang={lang}
          saving={savingForm}
          onSave={(payload) => void handleSaveRoom(payload)}
          onCancel={() => setFormState(null)}
        />
      )}

      <section className="card">
        <div className="toolbar">
          <label>
            {t.rooms.statusLabel}
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">{t.rooms.allStatuses}</option>
              {Object.entries(t.rooms.statuses).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <div className="toolbar-end">
            <RefreshButton
              label={t.rooms.refresh}
              onClick={() => void loadRooms(0)}
              disabled={loading}
            />
            {isProvider && !formState && (
              <button onClick={() => setFormState({ mode: "add", room: null })}>
                {t.rooms.addButton}
              </button>
            )}
          </div>
        </div>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {notice && <p className="notice">{notice}</p>}

        {page?.items.length === 0 && <p>{t.rooms.empty}</p>}
        {page?.items.length > 0 && (
          <ul className="list">
            {page.items.map((room) => (
              <RoomRow
                key={room.id}
                room={room}
                role={user.role}
                lang={lang}
                t={t}
                rejectDraft={rejectDraft}
                setRejectDraft={setRejectDraft}
                onEdit={(target) => setFormState({ mode: "edit", room: target })}
                onDecide={(id, decision, reason) => void handleDecision(id, decision, reason)}
                providers={providers}
                providerDraft={providerDraft}
                setProviderDraft={(draft) => void openProviderDraft(draft)}
                onAssign={(id, providerId) => void handleAssignProvider(id, providerId)}
              />
            ))}
          </ul>
        )}

        {page?.pagination.has_more && (
          <button
            className="secondary"
            onClick={() => void loadRooms(page.items.length)}
            disabled={loading}
          >
            {t.bookings.loadMore}
          </button>
        )}
      </section>
    </>
  );
}

/* Використання ШІ: компонент створено за допомогою ШІ Gemini; перевірено учасником команди. */
