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
});
