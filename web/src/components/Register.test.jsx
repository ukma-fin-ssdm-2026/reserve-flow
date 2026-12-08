import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import Register, { passwordProblems } from "./Register.jsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function mockFetch(status, body) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function fill({
  name = "Олена Петренко",
  email = "olena@ukma.edu.ua",
  password = "strong-pass1" } = {}) { // pragma: allowlist secret
  fireEvent.change(screen.getByLabelText("Ім'я та прізвище"), { target: { value: name } });
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: email } });
  fireEvent.change(screen.getByLabelText("Пароль"), { target: { value: password } });
}

describe("passwordProblems", () => {
  it("повторює правила сервера", () => {
    expect(passwordProblems("strong-pass1")).toEqual([]);
    expect(passwordProblems("abc1")).toContain("tooShort");
    expect(passwordProblems("password")).toContain("noDigit");
    expect(passwordProblems("12345678")).toContain("noLetter");
    expect(passwordProblems("ї".repeat(36) + "a1")).toContain("tooLong");
  });
});

describe("Register", () => {
  it("надсилає дані з обраною роллю і передає сесію нагору", async () => {
    const session = { access_token: "jwt", expires_in: 1800, user: { role: "Provider" } };
    const fetchMock = mockFetch(201, session);
    const onLogin = vi.fn();
    render(<Register onLogin={onLogin} />);

    fill({ name: "  Олена Петренко  " });
    fireEvent.change(screen.getByLabelText("Я хочу"), { target: { value: "Provider" } });
    fireEvent.click(screen.getByRole("button", { name: "Зареєструватися" }));

    await waitFor(() => expect(onLogin).toHaveBeenCalledWith(session));
    const [url, options] = fetchMock.mock.calls[0];
    expect(url.pathname).toBe("/api/v1/auth/register");
    expect(JSON.parse(options.body)).toEqual({
      email: "olena@ukma.edu.ua",
      full_name: "Олена Петренко",
      password: "strong-pass1", // pragma: allowlist secret
      role: "Provider",
    });
  });

  it("слабкий пароль не відправляє на сервер і пояснює, що не так", async () => {
    const fetchMock = mockFetch(201, {});
    render(<Register onLogin={vi.fn()} />);

    fill({ password: "password" }); // pragma: allowlist secret
    fireEvent.click(screen.getByRole("button", { name: "Зареєструватися" }));

    expect((await screen.findByRole("alert")).textContent).toContain("хоча б одну цифру");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("на 409 показує, що email уже зайнятий", async () => {
    mockFetch(409, {
      error: {
        code: "EMAIL_ALREADY_USED",
        message: "Користувач із таким email уже зареєстрований",
      },
    });
    const onLogin = vi.fn();
    render(<Register onLogin={onLogin} />);

    fill({ email: "client@ukma.edu.ua" });
    fireEvent.click(screen.getByRole("button", { name: "Зареєструватися" }));

    expect((await screen.findByRole("alert")).textContent).toContain("уже зареєстрований");
    expect(onLogin).not.toHaveBeenCalled();
  });

  it("посилання «Увійти» повертає до форми входу", () => {
    const onShowLogin = vi.fn();
    render(<Register onLogin={vi.fn()} onShowLogin={onShowLogin} />);

    fireEvent.click(screen.getByRole("button", { name: "Увійти" }));

    expect(onShowLogin).toHaveBeenCalled();
  });

  it.each(["Client", "Provider"])(
    "для ролі %s блокує email поза доменом @ukma.edu.ua без запиту на сервер",
    async (role) => {
      const fetchMock = mockFetch(201, {});
      render(<Register onLogin={vi.fn()} />);

      fill({ email: "external@gmail.com" });
      fireEvent.change(screen.getByLabelText("Я хочу"), { target: { value: role } });
      fireEvent.click(screen.getByRole("button", { name: "Зареєструватися" }));

      expect((await screen.findByRole("alert")).textContent).toContain("@ukma.edu.ua");
      expect(fetchMock).not.toHaveBeenCalled();
    }
  );
});
