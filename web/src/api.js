// Клієнт REST API Reserve Flow (/api/v1).
// API_URL порожній у розробці (Vite проксіює /api на FastAPI) і задається під час збирання
// для GitHub Pages (VITE_API_URL=https://reserve-flow.onrender.com).

export const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

/** Помилка API з кодом, повідомленням і деталями з тіла `{ error: { code, message, details } }`. */
export class ApiError extends Error {
  constructor(status, code, message, details = []) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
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
      error?.message || `Помилка ${response.status}`,
      Array.isArray(error?.details) ? error.details : []
    );
  }
  return data;
}

export const api = {
  login: (email, password) =>
    request("/auth/token", { method: "POST", body: { email, password } }),
  microsoftConfig: () => request("/auth/microsoft/config"),
  microsoftLogin: (idToken, nonce) =>
    request("/auth/microsoft", { method: "POST", body: { id_token: idToken, nonce } }),
  getMe: (token) => request("/auth/me", { token }),
  updateMe: (token, fields) => request("/auth/me", { token, method: "PATCH", body: fields }),
  changePassword: (token, currentPassword, newPassword) =>
    request("/auth/me/password", {
      token,
      method: "POST",
      body: { current_password: currentPassword, new_password: newPassword },
    }),
  searchSlots: (token, filters) => request("/slots", { token, query: filters }),
  getRoom: (token, roomId) => request(`/rooms/${roomId}`, { token }),
  listRooms: (token, query) => request("/rooms", { token, query }),
  createRoom: (token, body) => request("/rooms", { token, method: "POST", body }),
  editRoom: (token, roomId, body) =>
    request(`/rooms/${roomId}`, { token, method: "PATCH", body }),
  listAdminRooms: (token, query) => request("/admin/rooms", { token, query }),
  moderateRoom: (token, roomId, moderationStatus, reason) =>
    request(`/admin/rooms/${roomId}`, {
      token,
      method: "PATCH",
      body: reason
        ? { moderation_status: moderationStatus, reason }
        : { moderation_status: moderationStatus },
    }),
  reassignRoomProvider: (token, roomId, providerId) =>
    request(`/admin/rooms/${roomId}/provider`, {
      token,
      method: "PATCH",
      body: { provider_id: providerId },
    }),
  createBooking: (token, slotId, purpose) =>
    request("/bookings", { token, method: "POST", body: { slot_id: slotId, purpose } }),
  listBookings: (token, query) => request("/bookings", { token, query }),
  updateBooking: (token, bookingId, status, reason) =>
    request(`/bookings/${bookingId}`, {
      token,
      method: "PATCH",
      body: reason ? { status, reason } : { status },
    }),
  // confirmCancelBookings — додаткове підтвердження (FR-009): закрити слот з активним
  // бронюванням і скасувати його; без нього такий запит повертає 409.
  updateSlot: (token, slotId, isAvailable, closureReason, confirmCancelBookings = false) =>
    request(`/slots/${slotId}`, {
      token,
      method: "PATCH",
      body: isAvailable
        ? { is_available: true }
        : {
            is_available: false,
            closure_reason: closureReason,
            ...(confirmCancelBookings ? { confirm_cancel_bookings: true } : {}),
          },
    }),
  listAuditLogs: (token, query) => request("/admin/audit-logs", { token, query }),
  listAdminUsers: (token, query) => request("/admin/users", { token, query }),
  setUserBlocked: (token, userId, isBlocked, reason) =>
    request(`/admin/users/${userId}`, {
      token,
      method: "PATCH",
      body: reason ? { is_blocked: isBlocked, reason } : { is_blocked: isBlocked },
    }),
  setUserRole: (token, userId, role) =>
    request(`/admin/users/${userId}/role`, { token, method: "PATCH", body: { role } }),
  listNotifications: (token, query) => request("/notifications", { token, query }),
  markNotificationRead: (token, notificationId, isRead = true) =>
    request(`/notifications/${notificationId}`, {
      token,
      method: "PATCH",
      body: { is_read: isRead },
    }),
};
