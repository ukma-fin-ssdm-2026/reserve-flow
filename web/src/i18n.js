// Локалізація вебінтерфейсу (FR-004): українська (uk) та англійська (en).

export const LANG_STORAGE_KEY = "reserve-flow-lang";

/** Відповідність назв корпусів між значеннями API (BuildingEnum) та інтерфейсом UA / EN. */
export const BUILDINGS = [
  { value: "Корпус 1", uk: "Корпус 1", en: "Building 1" },
  { value: "Корпус 2", uk: "Корпус 2", en: "Building 2" },
  { value: "Корпус 3", uk: "Корпус 3", en: "Building 3" },
  { value: "Корпус 4", uk: "Корпус 4", en: "Building 4" },
  { value: "Корпус 5", uk: "Корпус 5", en: "Building 5" },
  { value: "Корпус 6", uk: "Корпус 6", en: "Building 6" },
  { value: "Корпус 7", uk: "Корпус 7", en: "Building 7" },
  { value: "Корпус 8", uk: "Корпус 8", en: "Building 8" },
  { value: "Корпус 9", uk: "Корпус 9", en: "Building 9" },
  { value: "Корпус 10", uk: "Корпус 10", en: "Building 10" },
  { value: "КМЦ", uk: "КМЦ", en: "Cultural and Art Center (KMC)" },
  { value: "Наукова бібліотека", uk: "Наукова бібліотека", en: "Research Library" },
  {
    value: "Історико-музейний комплекс НаУКМА",
    uk: "Історико-музейний комплекс НаУКМА",
    en: "Historical and Museum Complex of NaUKMA",
  },
];

const BUILDING_EN_MAP = Object.fromEntries(BUILDINGS.map((b) => [b.value, b.en]));

const ERROR_MESSAGES_EN = {
  UNAUTHORIZED: "Authentication required or session expired.",
  FORBIDDEN: "You do not have permission to perform this action.",
  NOT_FOUND: "Requested resource was not found.",
  METHOD_NOT_ALLOWED: "HTTP method is not allowed for this resource.",
  BAD_REQUEST: "Invalid request.",
  VALIDATION_ERROR: "Invalid request parameters. Please check the fields.",
  SLOT_UNAVAILABLE: "This time slot is no longer available.",
  SLOT_ALREADY_STARTED: "Cannot book a time slot that has already started.",
  CLIENT_SCHEDULE_CONFLICT: "You already have an active booking that overlaps this time slot.",
  CANCELLATION_TOO_LATE: "Cancellation is only allowed at least 2 hours before the slot starts.",
  INVALID_STATUS_TRANSITION: "This booking status change is not allowed.",
  ACTIVE_BOOKING_NEEDS_CONFIRMATION:
    "This slot has an active booking and cannot be closed directly.",
  SERVICE_UNAVAILABLE: "Service is temporarily unavailable. Please try again in a few seconds.",
  INTERNAL_ERROR: "Internal server error. Please try again later.",
};

export const MESSAGES = {
  uk: {
    subtitle: "Бронювання приміщень НаУКМА",
    email: "Email",
    authFieldLabel: "Пароль",
    signIn: "Увійти",
    signingIn: "Вхід… (сервер може прокидатися до хвилини)",
    invalidCredentials: "Неправильний email або пароль",
    testAccounts: "Тестові акаунти:",
    logout: "Вийти",
    langSwitchLabel: "Мова інтерфейсу",
    tabs: {
      Client: [
        ["slots", "Пошук і бронювання"],
        ["bookings", "Мої бронювання"],
      ],
      Provider: [
        ["bookings", "Заявки на мої приміщення"],
        ["slots", "Слоти"],
      ],
      Admin: [
        ["bookings", "Усі бронювання"],
        ["slots", "Слоти"],
      ],
    },
    roles: {
      Client: "Клієнт",
      Provider: "Постачальник",
      Admin: "Адміністратор",
    },
    statuses: {
      Pending: "Очікує підтвердження",
      Confirmed: "Підтверджено",
      Rejected: "Відхилено",
      Cancelled: "Скасовано",
    },
    actions: {
      Cancelled: "Скасувати бронювання",
      Confirmed: "Підтвердити",
      Rejected: "Відхилити",
    },
    filters: {
      date: "Дата",
      start: "Від",
      end: "До",
      capacity: "Місткість від",
      building: "Корпус",
      anyBuilding: "Будь-який",
      projector: "Проєктор",
      shelter: "Укриття",
      search: "Знайти",
      searching: "Пошук…",
    },
    slots: {
      foundTotal: (n) => `Знайдено вільних слотів: ${n}`,
      hiddenPast: (n) => ` · приховано тих, що вже почались: ${n}`,
      empty: "Немає вільних слотів за цими фільтрами.",
      roomFallback: "Приміщення",
      roomNumberPrefix: "ауд.",
      seats: (n) => `${n} місць`,
      projectorTag: " · проєктор",
      shelterTag: " · укриття",
      bookAction: "Забронювати",
      closeAction: "Закрити слот",
      purposeLabel: "Мета бронювання",
      closureLabel: "Причина закриття",
      bookingCreated: "Бронювання створено — воно очікує підтвердження постачальника.",
      slotClosed: "Слот закрито.",
      confirmOk: "OK",
      cancel: "Скасувати",
      loadMore: "Показати ще",
    },
    bookings: {
      statusLabel: "Статус",
      allStatuses: "Усі",
      refresh: "Оновити",
      empty: "Бронювань немає.",
      createdAt: (dt) => `Створено ${dt}`,
      reasonPrefix: (r) => ` · причина: ${r}`,
      rejectionReasonLabel: "Причина відхилення",
      back: "Назад",
      statusChanged: (label) => `Статус змінено: ${label}.`,
      loadMore: "Показати ще",
    },
    networkError: "Не вдалося з'єднатися з сервером. Спробуйте ще раз.",
  },
  en: {
    subtitle: "NaUKMA Room Booking",
    email: "Email",
    authFieldLabel: "Password", // pragma: allowlist secret
    signIn: "Sign in",
    signingIn: "Signing in… (server may take up to a minute to wake up)",
    invalidCredentials: "Invalid email or password",
    testAccounts: "Test accounts:",
    logout: "Sign out",
    langSwitchLabel: "Interface language",
    tabs: {
      Client: [
        ["slots", "Search & Book"],
        ["bookings", "My Bookings"],
      ],
      Provider: [
        ["bookings", "Room Requests"],
        ["slots", "Time Slots"],
      ],
      Admin: [
        ["bookings", "All Bookings"],
        ["slots", "Time Slots"],
      ],
    },
    roles: {
      Client: "Client",
      Provider: "Provider",
      Admin: "Administrator",
    },
    statuses: {
      Pending: "Pending",
      Confirmed: "Confirmed",
      Rejected: "Rejected",
      Cancelled: "Cancelled",
    },
    actions: {
      Cancelled: "Cancel booking",
      Confirmed: "Confirm",
      Rejected: "Reject",
    },
    filters: {
      date: "Date",
      start: "From",
      end: "To",
      capacity: "Min capacity",
      building: "Building",
      anyBuilding: "Any",
      projector: "Projector",
      shelter: "Shelter",
      search: "Search",
      searching: "Searching…",
    },
    slots: {
      foundTotal: (n) => `Available slots found: ${n}`,
      hiddenPast: (n) => ` · already started hidden: ${n}`,
      empty: "No available slots match these filters.",
      roomFallback: "Room",
      roomNumberPrefix: "room",
      seats: (n) => `${n} seats`,
      projectorTag: " · projector",
      shelterTag: " · shelter",
      bookAction: "Book",
      closeAction: "Close slot",
      purposeLabel: "Booking purpose",
      closureLabel: "Closure reason",
      bookingCreated: "Booking created — waiting for provider confirmation.",
      slotClosed: "Time slot closed.",
      confirmOk: "OK",
      cancel: "Cancel",
      loadMore: "Load more",
    },
    bookings: {
      statusLabel: "Status",
      allStatuses: "All",
      refresh: "Refresh",
      empty: "No bookings found.",
      createdAt: (dt) => `Created ${dt}`,
      reasonPrefix: (r) => ` · reason: ${r}`,
      rejectionReasonLabel: "Rejection reason",
      back: "Back",
      statusChanged: (label) => `Status updated: ${label}.`,
      loadMore: "Load more",
    },
    networkError: "Unable to reach the server. Please try again.",
  },
};

export function getMessages(lang = "uk") {
  return MESSAGES[lang] || MESSAGES.uk;
}

export function loadLang() {
  try {
    return localStorage.getItem(LANG_STORAGE_KEY) === "en" ? "en" : "uk";
  } catch {
    return "uk";
  }
}

export function saveLang(lang) {
  const normalized = lang === "en" ? "en" : "uk";
  try {
    localStorage.setItem(LANG_STORAGE_KEY, normalized);
  } catch {
    // приватний режим — працюємо без збереження
  }
  if (typeof document !== "undefined") {
    document.documentElement.lang = normalized;
  }
  return normalized;
}

export function translateBuilding(buildingUa, lang = "uk") {
  if (lang !== "en") return buildingUa;
  return BUILDING_EN_MAP[buildingUa] || buildingUa;
}

export function translateRoomName(nameUa, lang = "uk") {
  if (lang !== "en" || !nameUa) return nameUa;
  return nameUa.replace(/^Аудиторія\s+/i, "Room ");
}

export function translateError(err, lang = "uk", { isLogin = false } = {}) {
  const t = getMessages(lang);
  if (isLogin && err?.status === 401) return t.invalidCredentials;
  if (lang === "en") {
    if (err?.code && ERROR_MESSAGES_EN[err.code]) {
      return ERROR_MESSAGES_EN[err.code];
    }
    if (err?.name === "TypeError") {
      return t.networkError;
    }
  }
  return err?.message || t.networkError;
}

{/*Використання ШІ: в локалізації допомогала ШІ Gemini. Код перевірено учасником команди.*/}
