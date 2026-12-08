// Сесія користувача в sessionStorage (JWT + профіль).
// У сховище потрапляє не відповідь сервера як є, а перевірена копія лише відомих полів
// з очікуваними типами (Sonar jssecurity:S8475 — Browser Storage Poisoning): навіть
// підмінена відповідь API не запише в сховище довільні дані.

export const STORAGE_KEY = "reserve-flow-session";

const JWT_RE = /^[\w-]+\.[\w-]+\.[\w-]+$/;
const ROLES = ["Client", "Provider", "Admin"];

function cleanString(value, maxLength) {
  return typeof value === "string" && value.length > 0 && value.length <= maxLength
    ? String(value)
    : null;
}

/** Перевірений профіль користувача або null. */
export function sanitizeUser(raw) {
  if (!raw || typeof raw !== "object") return null;
  const id = cleanString(raw.id, 64);
  const email = cleanString(raw.email, 254);
  const fullName = cleanString(raw.full_name, 100);
  const role = ROLES.find((r) => r === raw.role);
  if (!id || !email || !fullName || !role) return null;
  return {
    id,
    email,
    full_name: fullName,
    role,
    notifications_enabled: raw.notifications_enabled !== false,
  };
}

/** Перевірена сесія або null. `expires_at` — мітка часу в мс. */
export function sanitizeSession(raw) {
  if (!raw || typeof raw !== "object") return null;
  const token = cleanString(raw.access_token, 4096);
  const expiresAt = Number(raw.expires_at);
  const user = sanitizeUser(raw.user);
  if (!token || !JWT_RE.test(token) || !Number.isFinite(expiresAt) || !user) return null;
  return { access_token: token, token_type: "bearer", expires_at: expiresAt, user };
}

/** Сесія з відповіді /auth/token, /auth/register, /auth/microsoft. Невалідна → помилка. */
export function sessionFromTokenOut(tokenOut, now = Date.now()) {
  const expiresIn = Number(tokenOut?.expires_in);
  const session = sanitizeSession({
    ...tokenOut,
    expires_at: now + (Number.isFinite(expiresIn) ? expiresIn : 0) * 1000,
  });
  if (!session) throw new Error("Некоректна відповідь сервера під час входу");
  return session;
}

export function saveSession(session) {
  const clean = sanitizeSession(session);
  if (!clean) return;
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(clean));
  } catch {
    // приватний режим — працюємо без збереження
  }
}

/** Збережена сесія, якщо вона валідна й не прострочена. */
export function loadSession(now = Date.now()) {
  try {
    const session = sanitizeSession(JSON.parse(sessionStorage.getItem(STORAGE_KEY)));
    return session && session.expires_at > now ? session : null;
  } catch {
    return null;
  }
}

export function clearSession() {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // ігноруємо
  }
}

// Використання ШІ: код написано за допомогою ШІ Claude.
