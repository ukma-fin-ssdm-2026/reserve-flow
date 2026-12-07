// Форматування дат і статусів для інтерфейсу. Час показуємо за Києвом, як і в API.

const KYIV = "Europe/Kyiv";

function localeFor(lang) {
  return lang === "en" ? "en-GB" : "uk-UA";
}

export function formatDateTime(iso, lang = "uk") {
  return new Intl.DateTimeFormat(localeFor(lang), {
    timeZone: KYIV,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(iso));
}

export function formatTime(iso, lang = "uk") {
  return new Intl.DateTimeFormat(localeFor(lang), {
    timeZone: KYIV,
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(iso));
}

export function formatSlot(slot, lang = "uk") {
  return `${formatDateTime(slot.start_time, lang)}–${formatTime(slot.end_time, lang)}`;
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

/** Ключ дня (YYYY-MM-DD) за Києвом — для групування слотів по днях. */
export function kyivDayKey(iso) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: KYIV }).format(new Date(iso));
}

export function formatDayHeading(iso, lang = "uk") {
  const text = new Intl.DateTimeFormat(localeFor(lang), {
    timeZone: KYIV,
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(new Date(iso));
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/**
 * Готує слоти до показу: прибирає ті, що вже почались (бронювати їх не можна — 409),
 * сортує за часом початку і групує по днях за Києвом.
 */
export function groupSlotsByDay(slots, now = new Date(), lang = "uk") {
  const upcoming = slots
    .filter((slot) => new Date(slot.start_time) > now)
    .sort((a, b) => new Date(a.start_time) - new Date(b.start_time));
  const groups = [];
  for (const slot of upcoming) {
    const key = kyivDayKey(slot.start_time);
    const last = groups[groups.length - 1];
    if (last && last.key === key) last.slots.push(slot);
    else groups.push({ key, heading: formatDayHeading(slot.start_time, lang), slots: [slot] });
  }
  return { groups, hiddenPast: slots.length - upcoming.length };
}
