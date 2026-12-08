import { afterEach, describe, expect, it } from "vitest";
import { forgetLegacySession, sanitizeSession, sessionFromTokenOut } from "./session.js";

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

  it("ігнорує некоректні дані й прибирає сесію, збережену версією 1.1.0", () => {
    sessionStorage.setItem("reserve-flow-session", JSON.stringify(TOKEN_OUT));

    forgetLegacySession();

    expect(sessionStorage.getItem("reserve-flow-session")).toBeNull();
    expect(sanitizeSession("garbage")).toBeNull();
  });
});
