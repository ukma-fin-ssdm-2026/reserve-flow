import { afterEach, describe, expect, it } from "vitest";
import { ApiError } from "./api.js";
import { formatDayHeading, groupSlotsByDay } from "./format.js";
import {
  BUILDINGS,
  LANG_STORAGE_KEY,
  MESSAGES,
  loadLang,
  saveLang,
  translateBuilding,
  translateError,
  translateRoomName,
} from "./i18n.js";

afterEach(() => {
  localStorage.clear();
  document.documentElement.lang = "uk";
});

describe("i18n (FR-004)", () => {
  it("словники uk та en мають однакові ключі верхнього і вкладених рівнів", () => {
    expect(Object.keys(MESSAGES.en).sort()).toEqual(Object.keys(MESSAGES.uk).sort());
    for (const section of [
      "tabs",
      "roles",
      "statuses",
      "actions",
      "filters",
      "slots",
      "bookings",
      "notifications",
      "audit",
      "password",
      "account",
      "rooms",
      "users",
    ]) {
      expect(Object.keys(MESSAGES.en[section]).sort()).toEqual(
        Object.keys(MESSAGES.uk[section]).sort()
      );
    }
  });

  it("зберігає й відновлює обрану мову у localStorage та document.documentElement.lang", () => {
    expect(loadLang()).toBe("uk");
    saveLang("en");
    expect(localStorage.getItem(LANG_STORAGE_KEY)).toBe("en");
    expect(document.documentElement.lang).toBe("en");
    expect(loadLang()).toBe("en");

    saveLang("uk");
    expect(document.documentElement.lang).toBe("uk");
    expect(loadLang()).toBe("uk");
  });

  it("перекладає назви корпусів і кімнат у режимі en та залишає uk без змін", () => {
    expect(BUILDINGS).toHaveLength(13);
    expect(translateBuilding("Корпус 1", "en")).toBe("Building 1");
    expect(translateBuilding("Наукова бібліотека", "en")).toBe("Research Library");
    expect(translateBuilding("Корпус 1", "uk")).toBe("Корпус 1");

    expect(translateRoomName("Аудиторія 1-225", "en")).toBe("Room 1-225");
    expect(translateRoomName("Аудиторія 1-225", "uk")).toBe("Аудиторія 1-225");
  });

  it("перекладає коди помилок API англійською", () => {
    const err = new ApiError(409, "SLOT_UNAVAILABLE", "Обраний час уже зайнято");
    expect(translateError(err, "en")).toBe("This time slot is no longer available.");
    expect(translateError(err, "uk")).toBe("Обраний час уже зайнято");

    const loginErr = new ApiError(401, "UNAUTHORIZED", "Unauthorized");
    expect(translateError(loginErr, "en", { isLogin: true })).toBe("Invalid email or password");
    expect(translateError(loginErr, "uk", { isLogin: true })).toBe("Неправильний email або пароль");
  });

  it("форматує заголовки днів англійською у groupSlotsByDay", () => {
    const now = new Date("2026-12-03T10:00:00Z");
    const slot = { id: "s1", start_time: "2026-12-04T09:00:00Z", end_time: "2026-12-04T10:20:00Z" };
    const { groups } = groupSlotsByDay([slot], now, "en");
    expect(groups[0].heading).toContain("December");
    expect(formatDayHeading("2026-12-04T09:00:00Z", "en")).toContain("4 December");
  });
});

{/*Використання ШІ: для генерації тесту використано ШІ Gemini. Код перевірено учасником команди.*/}
