// Форматування дат і статусів для інтерфейсу. Час показуємо за Києвом, як і в API.

const KYIV = "Europe/Kyiv";

export function formatDateTime(iso) {
  return new Intl.DateTimeFormat("uk-UA", {
    timeZone: KYIV,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

export function formatTime(iso) {
  return new Intl.DateTimeFormat("uk-UA", {
    timeZone: KYIV,
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

export function formatSlot(slot) {
  return `${formatDateTime(slot.start_time)}–${formatTime(slot.end_time)}`;
}

export const STATUS_LABELS = {
  Pending: "Очікує підтвердження",
  Confirmed: "Підтверджено",
  Rejected: "Відхилено",
  Cancelled: "Скасовано",
};

export const ROLE_LABELS = {
  Client: "Клієнт",
  Provider: "Постачальник",
  Admin: "Адміністратор",
};

/** Які дії доступні ролі для бронювання з таким статусом (правила D-03 з API). */
export function allowedActions(role, status) {
  if (role === "Client" && (status === "Pending" || status === "Confirmed")) return ["Cancelled"];
  if (role === "Provider" && status === "Pending") return ["Confirmed", "Rejected"];
  return [];
}
