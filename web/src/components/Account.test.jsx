import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import Account from "./Account.jsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const ME = {
  id: "u1",
  email: "client@ukma.edu.ua",
  full_name: "Тестовий Клієнт",
  role: "Client",
  notifications_enabled: true,
};
const SESSION = { access_token: "jwt", user: { ...ME } };

function reply(status, body) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => (body === undefined ? Promise.reject(new Error("no body")) : Promise.resolve(body)),
  });
}

/** fetch-заглушка: GET /auth/me віддає ME, решта — за routes["METHOD /path"]. */
function mockApi(routes = {}) {
  const fetchMock = vi.fn((url, options) => {
    const key = `${options.method} ${url.pathname.replace("/api/v1", "")}`;
    if (key === "GET /auth/me") return reply(200, ME);
    const handler = routes[key];
    return handler ? handler(JSON.parse(options.body)) : reply(404, {});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function fillPasswords(current, next, confirm = next) {
  fireEvent.change(screen.getByLabelText("Поточний пароль"), { target: { value: current } });
  fireEvent.change(screen.getByLabelText("Новий пароль"), { target: { value: next } });
  fireEvent.change(screen.getByLabelText("Повторіть новий пароль"), { target: { value: confirm } });
  fireEvent.click(screen.getByRole("button", { name: "Змінити пароль" }));
}

describe("Account (FR-017)", () => {
  it("показує email і роль лише для читання", async () => {
    mockApi();
    render(<Account session={SESSION} />);

    expect(screen.getByText("client@ukma.edu.ua")).toBeTruthy();
    expect(screen.getByText("Клієнт")).toBeTruthy();
    expect(screen.queryByDisplayValue("client@ukma.edu.ua")).toBeNull();
  });

  it("зберігає ім'я та вимкнені нагадування і передає користувача нагору", async () => {
    const updated = { ...ME, full_name: "Нове Ім'я", notifications_enabled: false };
    const fetchMock = mockApi({ "PATCH /auth/me": () => reply(200, updated) });
    const onUserUpdate = vi.fn();
    render(<Account session={SESSION} onUserUpdate={onUserUpdate} />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    fireEvent.change(screen.getByLabelText("Ім'я та прізвище"), { target: { value: " Нове Ім'я " } });
    fireEvent.click(screen.getByLabelText("Надсилати нагадування про бронювання"));
    fireEvent.click(screen.getByRole("button", { name: "Зберегти" }));

    await waitFor(() => expect(onUserUpdate).toHaveBeenCalledWith(updated));
    const [, options] = fetchMock.mock.calls[1];
    expect(JSON.parse(options.body)).toEqual({ full_name: "Нове Ім'я", notifications_enabled: false });
    expect(screen.getByRole("status").textContent).toContain("Профіль збережено");
  });

  it("пізня відповідь GET /me не затирає вже введене ім'я", async () => {
    let resolveMe;
    const fetchMock = vi.fn((url, options) => {
      if (options.method === "GET") return new Promise((resolve) => (resolveMe = resolve));
      return reply(200, { ...ME, full_name: JSON.parse(options.body).full_name });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<Account session={SESSION} />);

    fireEvent.change(screen.getByLabelText("Ім'я та прізвище"), { target: { value: "Введене Ім'я" } });
    resolveMe({ ok: true, status: 200, json: () => Promise.resolve(ME) });
    await waitFor(() => expect(screen.getByText("client@ukma.edu.ua")).toBeTruthy());
    await new Promise((r) => setTimeout(r, 0));

    expect(screen.getByLabelText("Ім'я та прізвище").value).toBe("Введене Ім'я");
  });

  it("змінює пароль, переходить на новий токен і очищає поля", async () => {
    const tokenOut = { access_token: "new-jwt", expires_in: 1800, user: ME };
    const fetchMock = mockApi({ "POST /auth/me/password": () => reply(200, tokenOut) });
    const onSessionRefresh = vi.fn();
    render(<Account session={SESSION} onSessionRefresh={onSessionRefresh} />);

    fillPasswords("old-pass1", "new-pass22");

    expect((await screen.findByRole("status")).textContent).toContain("Пароль змінено");
    const call = fetchMock.mock.calls.find(([url]) => url.pathname.endsWith("/me/password"));
    expect(JSON.parse(call[1].body)).toEqual({
      current_password: "old-pass1",
      new_password: "new-pass22",
    });
    expect(screen.getByLabelText("Поточний пароль").value).toBe("");
    expect(onSessionRefresh).toHaveBeenCalledWith(tokenOut);
  });

  it("не відправляє запит, якщо нові паролі не збігаються або пароль слабкий", async () => {
    const fetchMock = mockApi();
    render(<Account session={SESSION} />);

    fillPasswords("old-pass1", "new-pass22", "new-pass23");
    expect((await screen.findByRole("alert")).textContent).toContain("не збігаються");

    fillPasswords("old-pass1", "onlyletters");
    expect((await screen.findByRole("alert")).textContent).toContain("хоча б одну цифру");

    expect(fetchMock.mock.calls.some(([url]) => url.pathname.endsWith("/me/password"))).toBe(false);
  });

  it("на невірний поточний пароль показує помилку сервера", async () => {
    mockApi({
      "POST /auth/me/password": () =>
        reply(400, {
          error: { code: "INVALID_CURRENT_PASSWORD", message: "Поточний пароль невірний", details: [] },
        }),
    });
    render(<Account session={SESSION} />);

    fillPasswords("wrong-pass1", "new-pass22");

    expect((await screen.findByRole("alert")).textContent).toContain("Поточний пароль невірний");
  });
});
