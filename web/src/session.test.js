import { afterEach, describe, expect, it } from "vitest";
import {
  STORAGE_KEY,
  loadSession,
  sanitizeSession,
  saveSession,
  sessionFromTokenOut,
} from "./session.js";

const USER = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "client@ukma.edu.ua",
  full_name: "Тестовий Клієнт",
  role: "Client",
  notifications_enabled: true,
};
const TOKEN_OUT = { access_token: "aaa.bbb.ccc", token_type: "bearer", expires_in: 1800, user: USER };

afterEach(() => sessionStorage.clear());

describe("session", () => {
  it("з відповіді сервера бере лише відомі поля", () => {
    const session = sessionFromTokenOut({ ...TOKEN_OUT, extra: "<script>", user: { ...USER, x: 1 } }, 0);

    expect(session).toEqual({
      access_token: "aaa.bbb.ccc",
      token_type: "bearer",
      expires_at: 1_800_000,
      user: USER,
    });
  });

  it.each([
    ["токен не схожий на JWT", { ...TOKEN_OUT, access_token: "not a jwt" }],
    ["невідома роль", { ...TOKEN_OUT, user: { ...USER, role: "Root" } }],
    ["немає користувача", { ...TOKEN_OUT, user: null }],
    ["email не рядок", { ...TOKEN_OUT, user: { ...USER, email: { a: 1 } } }],
  ])("відхиляє некоректну відповідь: %s", (_, tokenOut) => {
    expect(() => sessionFromTokenOut(tokenOut)).toThrow();
  });

  it("зберігає й відновлює сесію, але не прострочену", () => {
    saveSession(sessionFromTokenOut(TOKEN_OUT, 0));

    expect(loadSession(1000)?.user.email).toBe("client@ukma.edu.ua");
    expect(loadSession(1_800_001)).toBeNull();
  });

  it("ігнорує підмінений вміст сховища", () => {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ access_token: "x", expires_at: 9e15 }));

    expect(loadSession()).toBeNull();
    expect(sanitizeSession("garbage")).toBeNull();
  });
});
