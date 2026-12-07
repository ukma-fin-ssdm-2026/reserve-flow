import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import App from "./App.jsx";

afterEach(() => {
  cleanup();
  localStorage.clear();
  sessionStorage.clear();
  document.documentElement.lang = "uk";
  vi.unstubAllGlobals();
});

describe("App language switch (FR-004, TC-021)", () => {
  it("перемикає інтерфейс форми входу UA ↔ EN без перезавантаження", () => {
    render(<App />);

    expect(screen.getByRole("button", { name: "Увійти" })).toBeTruthy();
    expect(screen.getByLabelText("Пароль")).toBeTruthy();
    expect(screen.getByRole("button", { name: "UA" }).getAttribute("aria-pressed")).toBe("true");

    fireEvent.click(screen.getByRole("button", { name: "EN" }));

    expect(screen.getByRole("button", { name: "Sign in" })).toBeTruthy();
    expect(screen.getByLabelText("Password")).toBeTruthy();
    expect(screen.getByText("NaUKMA Room Booking")).toBeTruthy();
    expect(document.documentElement.lang).toBe("en");
    expect(screen.getByRole("button", { name: "EN" }).getAttribute("aria-pressed")).toBe("true");

    fireEvent.click(screen.getByRole("button", { name: "UA" }));

    expect(screen.getByRole("button", { name: "Увійти" })).toBeTruthy();
    expect(document.documentElement.lang).toBe("uk");
  });

  it("перекладає навігацію, фільтри та роль після входу користувача", () => {
    const session = {
      access_token: "jwt",
      expires_in: 1800,
      expires_at: Date.now() + 1800_000,
      user: { full_name: "Test Client", role: "Client" },
    };
    sessionStorage.setItem("reserve-flow-session", JSON.stringify(session));

    render(<App />);

    expect(screen.getByRole("button", { name: "Пошук і бронювання" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Мої бронювання" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Знайти" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "EN" }));

    expect(screen.getByRole("button", { name: "Search & Book" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "My Bookings" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Search" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeTruthy();
    expect(screen.getByText("Test Client · Client")).toBeTruthy();
  });

  it("відображає вкладку журналу дій для адміністратора та перекладає записи (FR-013)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url) => ({
        ok: true,
        status: 200,
        json: async () =>
          String(url).includes("/admin/audit-logs")
            ? {
                items: [
                  {
                    id: "c3000000-0000-4000-8000-000000000001",
                    actor_type: "User",
                    user_id: "11111111-1111-4111-8111-111111111111",
                    user_email: "client@ukma.edu.ua",
                    action: "BookingCreated",
                    entity_type: "Booking",
                    entity_id: "d4000000-0000-4000-8000-000000000001",
                    details: "Семінар",
                    timestamp: "2026-12-07T10:00:00Z",
                  },
                ],
                pagination: { limit: 20, offset: 0, total: 1, has_more: false },
              }
            : {
                items: [],
                pagination: { limit: 20, offset: 0, total: 0, has_more: false },
              },
      }))
    );

    const adminSession = {
      access_token: "jwt",
      expires_in: 1800,
      expires_at: Date.now() + 1800_000,
      user: { full_name: "Test Admin", role: "Admin" },
    };
    sessionStorage.setItem("reserve-flow-session", JSON.stringify(adminSession));

    render(<App />);

    const auditTab = screen.getByRole("button", { name: "Журнал дій" });
    expect(auditTab).toBeTruthy();
    fireEvent.click(auditTab);

    expect(await screen.findByText(/client@ukma\.edu\.ua/)).toBeTruthy();
    expect(screen.getByText(/деталі: Семінар/)).toBeTruthy();
    expect(screen.getAllByText("Створення бронювання")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: "EN" }));

    expect(screen.getByRole("button", { name: "Audit Log" })).toBeTruthy();
    expect(await screen.findByText(/details: Семінар/)).toBeTruthy();
    expect(screen.getAllByText("Booking created")).toHaveLength(2);
  });
});

{/*Використання ШІ: для генерації тесту використано ШІ Gemini. Код перевірено учасником команди.*/}
