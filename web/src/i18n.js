// Локалізація вебінтерфейсу (FR-004): українська (uk) та англійська (en).

export const LANG_STORAGE_KEY = "reserve-flow-lang";

/** Відповідність назв корпусів між значеннями API (BuildingEnum) та інтерфейсом UA / EN. */
export const BUILDINGS = [
  ...Array.from({ length: 10 }, (_, idx) => {
    const num = idx + 1;
    return { value: `Корпус ${num}`, uk: `Корпус ${num}`, en: `Building ${num}` };
  }),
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
    "This slot has an active booking. Confirm closing it to cancel the booking.",
  ROOM_ALREADY_EXISTS: "A room with this number already exists in the selected building.",
  PROVIDER_HAS_ROOMS:
    "This provider is still responsible for rooms. Assign the rooms to another provider first.",
  EMAIL_ALREADY_USED: "An account with this email already exists.",
  INVALID_CURRENT_PASSWORD: "Current password is incorrect.", // pragma: allowlist secret
  SERVICE_UNAVAILABLE: "Service is temporarily unavailable. Please try again in a few seconds.",
  INTERNAL_ERROR: "Internal server error. Please try again later.",
};

const fmt = (uk, en) => [
  (val) => uk.replace("{0}", () => String(val)),
  (val) => en.replace("{0}", () => String(val)),
];

const tabList = (items) => [
  items.map(([id, uk]) => [id, uk]),
  items.map(([id, , en]) => [id, en]),
];

// Єдиний словник пар [uk, en] без повторення структури для обох мов.
const DICT = {
  subtitle: ["Бронювання приміщень НаУКМА", "NaUKMA Room Booking"],
  email: ["Email", "Email"],
  authFieldLabel: ["Пароль", "Password"], // pragma: allowlist secret
  signIn: ["Увійти", "Sign in"],
  signingIn: [
    "Вхід… (сервер може прокидатися до хвилини)",
    "Signing in… (server may take up to a minute to wake up)",
  ],
  invalidCredentials: ["Неправильний email або пароль", "Invalid email or password"],
  or: ["або", "or"],
  microsoftSignIn: ["Увійти через Microsoft (пошта НаУКМА)", "Sign in with Microsoft (NaUKMA email)"],
  microsoftFailed: [
    "Не вдалося увійти через Microsoft. Спробуйте ще раз.",
    "Microsoft sign-in failed. Please try again.",
  ],
  testAccounts: ["Тестові акаунти:", "Test accounts:"],
  newAccountHint: [
    "Новий акаунт створюється під час першого входу через Microsoft. Роль постачальника чи адміністратора призначає адміністратор.",
    "A new account is created on your first Microsoft sign-in. Provider or admin roles are granted by an administrator.",
  ],
  password: {
    passwordHint: [
      "Щонайменше 8 символів, хоча б одна літера й одна цифра.",
      "At least 8 characters, including a letter and a digit.",
    ],
    tooShort: ["Пароль має містити щонайменше 8 символів.", "Password must be at least 8 characters."],
    noLetter: ["Пароль має містити хоча б одну літеру.", "Password must contain a letter."],
    noDigit: ["Пароль має містити хоча б одну цифру.", "Password must contain a digit."],
    tooLong: [
      "Пароль задовгий (не більше 72 байтів).",
      "Password is too long (72 bytes max).",
    ],
  },
  logout: ["Вийти", "Sign out"],
  langSwitchLabel: ["Мова інтерфейсу", "Interface language"],
  tabs: {
    Client: tabList([
      ["slots", "Пошук і бронювання", "Search & Book"],
      ["bookings", "Мої бронювання", "My Bookings"],
      ["notifications", "Сповіщення", "Notifications"],
      ["account", "Мій акаунт", "My Account"],
    ]),
    Provider: tabList([
      ["bookings", "Заявки на мої приміщення", "Room Requests"],
      ["rooms", "Мої приміщення", "My Rooms"],
      ["slots", "Слоти", "Time Slots"],
      ["account", "Мій акаунт", "My Account"],
    ]),
    Admin: tabList([
      ["bookings", "Усі бронювання", "All Bookings"],
      ["rooms", "Модерація приміщень", "Room Moderation"],
      ["users", "Користувачі", "Users"],
      ["slots", "Слоти", "Time Slots"],
      ["audit", "Журнал дій", "Audit Log"],
      ["account", "Мій акаунт", "My Account"],
    ]),
  },
  roles: {
    Client: ["Клієнт", "Client"],
    Provider: ["Постачальник", "Provider"],
    Admin: ["Адміністратор", "Administrator"],
  },
  statuses: {
    Pending: ["Очікує підтвердження", "Pending"],
    Confirmed: ["Підтверджено", "Confirmed"],
    Rejected: ["Відхилено", "Rejected"],
    Cancelled: ["Скасовано", "Cancelled"],
  },
  actions: {
    Cancelled: ["Скасувати бронювання", "Cancel booking"],
    Confirmed: ["Підтвердити", "Confirm"],
    Rejected: ["Відхилити", "Reject"],
  },
  filters: {
    date: ["Дата", "Date"],
    start: ["Від", "From"],
    end: ["До", "To"],
    capacity: ["Місткість від", "Min capacity"],
    building: ["Корпус", "Building"],
    anyBuilding: ["Будь-який", "Any"],
    projector: ["Проєктор", "Projector"],
    shelter: ["Укриття", "Shelter"],
    search: ["Знайти", "Search"],
    searching: ["Пошук…", "Searching…"],
  },
  slots: {
    foundTotal: fmt("Знайдено вільних слотів: {0}", "Available slots found: {0}"),
    hiddenPast: fmt(
      " · приховано тих, що вже почались: {0}",
      " · already started hidden: {0}"
    ),
    empty: [
      "Немає вільних слотів за цими фільтрами.",
      "No available slots match these filters.",
    ],
    roomFallback: ["Приміщення", "Room"],
    roomNumberPrefix: ["ауд.", "room"],
    seats: fmt("{0} місць", "{0} seats"),
    projectorTag: [" · проєктор", " · projector"],
    shelterTag: [" · укриття", " · shelter"],
    bookAction: ["Забронювати", "Book"],
    closeAction: ["Закрити слот", "Close slot"],
    purposeLabel: ["Мета бронювання", "Booking purpose"],
    closureLabel: ["Причина закриття", "Closure reason"],
    bookingCreated: [
      "Бронювання створено — воно очікує підтвердження постачальника.",
      "Booking created — waiting for provider confirmation.",
    ],
    slotClosed: ["Слот закрито.", "Time slot closed."],
    closeWithBookingWarning: [
      "На слоті є активне бронювання. Якщо закрити слот, бронювання буде скасовано, а клієнт отримає сповіщення з причиною.",
      "This slot has an active booking. Closing the slot cancels the booking, and the client is notified with the reason.",
    ],
    closeAndCancel: ["Закрити й скасувати бронювання", "Close and cancel booking"],
    slotClosedBookingCancelled: [
      "Слот закрито, бронювання скасовано, клієнта сповіщено.",
      "Time slot closed, booking cancelled, client notified.",
    ],
    confirmOk: ["OK", "OK"],
    cancel: ["Скасувати", "Cancel"],
    loadMore: ["Показати ще", "Load more"],
  },
  bookings: {
    statusLabel: ["Статус", "Status"],
    allStatuses: ["Усі", "All"],
    refresh: ["Оновити", "Refresh"],
    empty: ["Бронювань немає.", "No bookings found."],
    createdAt: fmt("Створено {0}", "Created {0}"),
    reasonPrefix: fmt(" · причина: {0}", " · reason: {0}"),
    rejectionReasonLabel: ["Причина відхилення", "Rejection reason"],
    back: ["Назад", "Back"],
    statusChanged: fmt("Статус змінено: {0}.", "Status updated: {0}."),
    loadMore: ["Показати ще", "Load more"],
  },
  notifications: {
    filterLabel: ["Показати сповіщення", "Show notifications"],
    filterAll: ["Усі", "All"],
    filterUnread: ["Непрочитані", "Unread"],
    refresh: ["Оновити", "Refresh"],
    markRead: ["Позначити прочитаним", "Mark as read"],
    unreadBadge: ["Нове", "New"],
    readBadge: ["Прочитано", "Read"],
    empty: ["Сповіщень поки немає.", "No notifications yet."],
    events: {
      BookingConfirmed: ["Бронювання підтверджено", "Booking confirmed"],
      BookingRejected: ["Бронювання відхилено", "Booking rejected"],
      BookingReminder: ["Нагадування про бронювання", "Booking reminder"],
      BookingCancelledSlotClosed: [
        "Бронювання скасовано: слот закрито",
        "Booking cancelled: slot closed",
      ],
    },
  },
  account: {
    profileTitle: ["Профіль", "Profile"],
    email: ["Email", "Email"],
    role: ["Роль", "Role"],
    readOnlyHint: [
      "Email і роль змінити не можна.",
      "Email and role cannot be changed.",
    ],
    fullName: ["Ім'я та прізвище", "Full name"],
    notifications: [
      "Надсилати нагадування про бронювання",
      "Send booking reminders",
    ],
    save: ["Зберегти", "Save"],
    saving: ["Збереження…", "Saving…"],
    saved: ["Профіль збережено.", "Profile saved."],
    passwordTitle: ["Зміна пароля", "Change password"],
    currentPassword: ["Поточний пароль", "Current password"],
    newPassword: ["Новий пароль", "New password"],
    confirmPassword: ["Повторіть новий пароль", "Repeat new password"],
    mismatch: ["Нові паролі не збігаються.", "New passwords do not match."],
    changePassword: ["Змінити пароль", "Change password"],
    changingPassword: ["Зміна…", "Changing…"],
    passwordChanged: ["Пароль змінено.", "Password changed."],
  },
  rooms: {
    statusLabel: ["Статус модерації", "Moderation status"],
    allStatuses: ["Усі", "All"],
    refresh: ["Оновити", "Refresh"],
    addButton: ["Додати приміщення", "Add room"],
    addTitle: ["Нове приміщення", "New room request"],
    editTitle: ["Редагування приміщення", "Edit room request"],
    nameUa: ["Назва (українською)", "Name (Ukrainian)"],
    nameEn: ["Назва (англійською, необов'язково)", "Name (English, optional)"],
    roomNumber: ["Номер аудиторії", "Room number"],
    capacity: ["Місткість", "Capacity"],
    submitRequest: ["Надіслати на модерацію", "Submit for moderation"],
    submitting: ["Надсилання…", "Submitting…"],
    editAction: ["Редагувати", "Edit"],
    approveAction: ["Погодити", "Approve"],
    rejectAction: ["Відхилити", "Reject"],
    rejectionReason: ["Причина відхилення", "Rejection reason"],
    empty: ["Приміщень за цим фільтром немає.", "No rooms match this filter."],
    providerPrefix: fmt("Постачальник: {0}", "Provider: {0}"),
    submittedNotice: [
      "Запит надіслано адміністратору на модерацію.",
      "Room request submitted for administrator moderation.",
    ],
    approvedNotice: [
      "Приміщення погоджено й опубліковано в пошуку.",
      "Room approved and published in search.",
    ],
    rejectedNotice: ["Запит на приміщення відхилено.", "Room request rejected."],
    frozenBadge: ["Заморожено: постачальника заблоковано", "Frozen: provider blocked"],
    changeProviderAction: ["Змінити постачальника", "Change provider"],
    newProviderLabel: ["Новий постачальник", "New provider"],
    assignProviderAction: ["Призначити", "Assign"],
    noActiveProviders: [
      "Немає інших активних постачальників.",
      "There are no other active providers.",
    ],
    providerChangedNotice: [
      "Постачальника змінено. Приміщення знову доступне для бронювання, якщо погоджене.",
      "Provider changed. The room is bookable again if approved.",
    ],
    statuses: {
      Pending: ["Очікує модерації", "Pending moderation"],
      Approved: ["Погоджено", "Approved"],
      Rejected: ["Відхилено", "Rejected"],
    },
  },
  users: {
    roleLabel: ["Роль", "Role"],
    allRoles: ["Усі ролі", "All roles"],
    stateLabel: ["Стан акаунта", "Account status"],
    allStates: ["Усі", "All"],
    activeOnly: ["Активні", "Active"],
    blockedOnly: ["Заблоковані", "Blocked"],
    activeBadge: ["Активний", "Active"],
    blockedBadge: ["Заблокований", "Blocked"],
    blockAction: ["Заблокувати", "Block"],
    unblockAction: ["Розблокувати", "Unblock"],
    confirmBlock: ["Підтвердити блокування", "Confirm block"],
    blockReasonPlaceholder: ["Причина (необов'язково)", "Reason (optional)"],
    adminProtected: ["Адміністратор захищений", "Admin protected"],
    roleChangeLabel: ["Змінити роль", "Change role"],
    roleChangedNotice: fmt(
      "Роль змінено на «{0}». Користувач увійде знову вже з новою роллю.",
      "Role changed to “{0}”. The user will sign in again with the new role.",
    ),
    blockedNotice: [
      "Користувача заблоковано — активні сесії анульовано.",
      "User blocked — active sessions revoked.",
    ],
    blockedProviderNotice: [
      "Постачальника заблоковано: його приміщення заморожено, бронювання, що очікували підтвердження, відхилено. Призначте приміщенням іншого постачальника на вкладці «Приміщення».",
      "Provider blocked: their rooms are frozen and pending bookings were rejected. Assign the rooms to another provider on the Rooms tab.",
    ],
    unblockedNotice: ["Користувача розблоковано.", "User unblocked."],
    empty: ["Користувачів за цими фільтрами немає.", "No users match these filters."],
  },
  audit: {
    actionLabel: ["Дія", "Action"],
    allActions: ["Усі дії", "All actions"],
    userIdLabel: ["ID користувача", "User ID"],
    userIdPlaceholder: ["UUID користувача…", "User UUID…"],
    filterApply: ["Фільтрувати", "Filter"],
    clearFilter: ["Скинути", "Clear"],
    empty: ["Записів у журналі не знайдено.", "No audit log entries found."],
    systemActor: ["Система", "System"],
    detailsPrefix: fmt(" · деталі: {0}", " · details: {0}"),
    loadMore: ["Показати ще", "Load more"],
    actionNames: {
      BookingCreated: ["Створення бронювання", "Booking created"],
      BookingConfirmed: ["Підтвердження бронювання", "Booking confirmed"],
      BookingRejected: ["Відхилення бронювання", "Booking rejected"],
      BookingCancelled: ["Скасування бронювання", "Booking cancelled"],
      SlotStatusChanged: ["Зміна статусу слота", "Slot status changed"],
      RoomRequestSubmitted: ["Запит на приміщення", "Room request submitted"],
      RoomApproved: ["Погодження приміщення", "Room approved"],
      RoomRejected: ["Відхилення приміщення", "Room rejected"],
      RoomProviderChanged: ["Зміна постачальника приміщення", "Room provider changed"],
      UserBlocked: ["Блокування користувача", "User blocked"],
      UserRoleChanged: ["Зміна ролі користувача", "User role changed"],
      UserUnblocked: ["Розблокування користувача", "User unblocked"],
      NotificationFailed: ["Помилка сповіщення", "Notification failed"],
    },
    entityNames: {
      Booking: ["Бронювання", "Booking"],
      TimeSlot: ["Слот", "Time slot"],
      Room: ["Приміщення", "Room"],
      User: ["Користувач", "User"],
      Notification: ["Сповіщення", "Notification"],
    },
  },
  networkError: [
    "Не вдалося з'єднатися з сервером. Спробуйте ще раз.",
    "Unable to reach the server. Please try again.",
  ],
};

function pickLocale(node, idx) {
  if (Array.isArray(node)) return node[idx];
  return Object.fromEntries(
    Object.entries(node).map(([key, value]) => [key, pickLocale(value, idx)])
  );
}

export const MESSAGES = {
  uk: pickLocale(DICT, 0),
  en: pickLocale(DICT, 1),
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

/** Як translateError, але українською додає деталі сервера (яке поле й що з ним не так). */
export function translateErrorWithDetails(err, lang = "uk") {
  const details =
    lang !== "en" && err?.details?.length ? " " + err.details.map((d) => d.issue).join("; ") : "";
  return translateError(err, lang) + details;
}

{/*Використання ШІ: в локалізації допомогала ШІ Gemini. Код перевірено учасником команди.*/}
