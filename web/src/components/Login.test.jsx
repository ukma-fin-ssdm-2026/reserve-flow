import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import Login from "./Login.jsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function fill(email, password) {
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: email } });
  fireEvent.change(screen.getByLabelText("Пароль"), { target: { value: password } });
  fireEvent.click(screen.getByRole("button", { name: "Увійти" }));
}

describe("Login", () => {
  it("після успішного входу передає сесію нагору", async () => {
    const session = { access_token: "jwt", expires_in: 1800, user: { role: "Client" } };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve(session) })
    );
    const onLogin = vi.fn();
    render(<Login onLogin={onLogin} />);

    fill("client@ukma.edu.ua", "secret");

    await waitFor(() => expect(onLogin).toHaveBeenCalledWith(session));
  });

  it("на 401 показує зрозуміле повідомлення", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: () => Promise.resolve({ error: { code: "UNAUTHORIZED", message: "Unauthorized" } }),
      })
    );
    const onLogin = vi.fn();
    render(<Login onLogin={onLogin} />);

    fill("client@ukma.edu.ua", "wrong");

    expect((await screen.findByRole("alert")).textContent).toContain("Неправильний email або пароль");
    expect(onLogin).not.toHaveBeenCalled();
  });

  it("показує кнопку Microsoft, лише якщо вхід увімкнено на сервері", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ enabled: true, tenant_id: "t", client_id: "c" }),
      })
    );
    render(<Login onLogin={vi.fn()} />);

    expect(await screen.findByRole("button", { name: /Microsoft/ })).toBeTruthy();
  });

  it("без налаштувань Microsoft кнопки немає", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ enabled: false, tenant_id: null, client_id: null }),
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<Login onLogin={vi.fn()} />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /Microsoft/ })).toBeNull();
  });

  it("після повернення з Microsoft обмінює id_token на сесію", async () => {
    sessionStorage.setItem(
      "reserve-flow-microsoft",
      JSON.stringify({ nonce: "nonce-1", state: "state-1" })
    );
    window.history.replaceState(null, "", "/#id_token=ms.jwt.token&state=state-1");
    const session = { access_token: "jwt", expires_in: 1800, user: { role: "Client" } };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: () => Promise.resolve(session),
    });
    vi.stubGlobal("fetch", fetchMock);
    const onLogin = vi.fn();
    render(<Login onLogin={onLogin} />);

    await waitFor(() => expect(onLogin).toHaveBeenCalledWith(session));
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/api/v1/auth/microsoft");
    expect(JSON.parse(init.body)).toEqual({ id_token: "ms.jwt.token", nonce: "nonce-1" });
    expect(window.location.hash).toBe("");
  });
});
