// Клієнт REST API Reserve Flow (/api/v1).
// API_URL порожній у розробці (Vite проксіює /api на FastAPI) і задається під час збирання
// для GitHub Pages (VITE_API_URL=https://reserve-flow.onrender.com).

export const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

/** Помилка API з кодом і повідомленням з тіла `{ error: { code, message } }`. */
export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function request(path, { token, method = "GET", body, query } = {}) {
  const url = new URL(`${API_URL}/api/v1${path}`, window.location.origin);
  for (const [key, value] of Object.entries(query || {})) {
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, value);
  }
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = data?.error;
    throw new ApiError(
      response.status,
      error?.code || "HTTP_ERROR",
      error?.message || `Помилка ${response.status}`
    );
  }
  return data;
}

export const api = {
  login: (email, password) =>
    request("/auth/token", { method: "POST", body: { email, password } }),
  searchSlots: (token, filters) => request("/slots", { token, query: filters }),
  getRoom: (token, roomId) => request(`/rooms/${roomId}`, { token }),
  createBooking: (token, slotId, purpose) =>
    request("/bookings", { token, method: "POST", body: { slot_id: slotId, purpose } }),
  listBookings: (token, query) => request("/bookings", { token, query }),
  updateBooking: (token, bookingId, status, reason) =>
    request(`/bookings/${bookingId}`, {
      token,
      method: "PATCH",
      body: reason ? { status, reason } : { status },
    }),
  updateSlot: (token, slotId, isAvailable, closureReason) =>
    request(`/slots/${slotId}`, {
      token,
      method: "PATCH",
      body: isAvailable
        ? { is_available: true }
        : { is_available: false, closure_reason: closureReason },
    }),
  listAuditLogs: (token, query) => request("/admin/audit-logs", { token, query }),
};
