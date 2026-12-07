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
});

{/*Використання ШІ: для генерації тесту використано ШІ Gemini. Код перевірено учасником команди.*/}
