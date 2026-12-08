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
      access_token: "header.payload.signature",
      expires_in: 1800,
      expires_at: Date.now() + 1800_000,
      user: { id: "u-client", email: "client@ukma.edu.ua", full_name: "Test Client", role: "Client" },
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
      access_token: "header.payload.signature",
      expires_in: 1800,
      expires_at: Date.now() + 1800_000,
      user: { id: "u-admin", email: "admin@ukma.edu.ua", full_name: "Test Admin", role: "Admin" },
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

  it("дозволяє постачальнику надіслати запит на нове приміщення (FR-011)", async () => {
    const rooms = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url, options = {}) => {
        if (String(url).includes("/rooms") && options.method === "POST") {
          const body = JSON.parse(options.body);
          const created = {
            id: "a1000000-0000-4000-8000-000000000099",
            provider_id: "22222222-2222-4222-8222-222222222222",
            name_ua: body.name_ua,
            name_en: "Room 4-305",
            building_ua: body.building_ua,
            building_en: "Building 4",
            room_number: body.room_number,
            capacity: body.capacity,
            has_projector: body.has_projector,
            is_shelter: body.is_shelter,
            moderation_status: "Pending",
          };
          rooms.push(created);
          return { ok: true, status: 201, json: async () => created };
        }
        if (String(url).includes("/rooms")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [...rooms],
              pagination: { limit: 20, offset: 0, total: rooms.length, has_more: false },
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            items: [],
            pagination: { limit: 20, offset: 0, total: 0, has_more: false },
          }),
        };
      })
    );

    sessionStorage.setItem(
      "reserve-flow-session",
      JSON.stringify({
        access_token: "header.payload.signature",
        expires_in: 1800,
        expires_at: Date.now() + 1800_000,
        user: { id: "u-provider", email: "provider@ukma.edu.ua", full_name: "Test Provider", role: "Provider" },
      })
    );

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Мої приміщення" }));

    expect(await screen.findByText("Приміщень за цим фільтром немає.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Додати приміщення" }));

    fireEvent.change(screen.getByLabelText("Назва (українською)"), {
      target: { value: "Аудиторія 4-305" },
    });
    fireEvent.change(screen.getByLabelText("Номер аудиторії"), {
      target: { value: "305" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Надіслати на модерацію" }));

    expect(await screen.findByText("Запит надіслано адміністратору на модерацію.")).toBeTruthy();
    expect(await screen.findByText("Аудиторія 4-305")).toBeTruthy();
  });

  it("дозволяє адміністратору погодити запит на приміщення (FR-011, TC-001)", async () => {
    let statusValue = "Pending";
    const makeRoom = () => ({
      id: "a1000000-0000-4000-8000-000000000099",
      provider_id: "22222222-2222-4222-8222-222222222222",
      provider_email: "provider@ukma.edu.ua",
      name_ua: "Аудиторія 4-305",
      name_en: "Room 4-305",
      building_ua: "Корпус 4",
      building_en: "Building 4",
      room_number: "305",
      capacity: 32,
      has_projector: true,
      is_shelter: false,
      moderation_status: statusValue,
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url, options = {}) => {
        if (String(url).includes("/admin/rooms/") && options.method === "PATCH") {
          statusValue = "Approved";
          return { ok: true, status: 200, json: async () => makeRoom() };
        }
        if (String(url).includes("/admin/rooms")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [makeRoom()],
              pagination: { limit: 20, offset: 0, total: 1, has_more: false },
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            items: [],
            pagination: { limit: 20, offset: 0, total: 0, has_more: false },
          }),
        };
      })
    );

    sessionStorage.setItem(
      "reserve-flow-session",
      JSON.stringify({
        access_token: "header.payload.signature",
        expires_in: 1800,
        expires_at: Date.now() + 1800_000,
        user: { id: "u-admin", email: "admin@ukma.edu.ua", full_name: "Test Admin", role: "Admin" },
      })
    );

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Модерація приміщень" }));

    expect(await screen.findByText("Аудиторія 4-305")).toBeTruthy();
    expect(screen.getAllByText("Очікує модерації")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: "Погодити" }));
    expect(await screen.findByText("Приміщення погоджено й опубліковано в пошуку.")).toBeTruthy();
    expect(screen.getAllByText("Погоджено")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: "EN" }));
    expect(screen.getByRole("button", { name: "Room Moderation" })).toBeTruthy();
    expect(await screen.findByText("Room 4-305")).toBeTruthy();
  });

  it("дозволяє адміністратору блокувати й розблоковувати користувача з підтвердженням (US-008)", async () => {
    let clientBlocked = false;
    const makeUsers = () => [
      {
        id: "11111111-1111-4111-8111-111111111111",
        email: "client@ukma.edu.ua",
        full_name: "Тестовий Клієнт",
        role: "Client",
        is_blocked: clientBlocked,
      },
      {
        id: "33333333-3333-4333-8333-333333333333",
        email: "admin@ukma.edu.ua",
        full_name: "Тестовий Адміністратор",
        role: "Admin",
        is_blocked: false,
      },
    ];

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url, options = {}) => {
        if (String(url).includes("/admin/users/") && options.method === "PATCH") {
          const body = JSON.parse(options.body);
          clientBlocked = body.is_blocked;
          return { ok: true, status: 200, json: async () => makeUsers()[0] };
        }
        if (String(url).includes("/admin/users")) {
          const items = makeUsers();
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items,
              pagination: { limit: 20, offset: 0, total: items.length, has_more: false },
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            items: [],
            pagination: { limit: 20, offset: 0, total: 0, has_more: false },
          }),
        };
      })
    );

    sessionStorage.setItem(
      "reserve-flow-session",
      JSON.stringify({
        access_token: "header.payload.signature",
        expires_in: 1800,
        expires_at: Date.now() + 1800_000,
        user: { id: "u-admin", email: "admin@ukma.edu.ua", full_name: "Test Admin", role: "Admin" },
      })
    );

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Користувачі" }));

    expect(await screen.findByText("Тестовий Клієнт")).toBeTruthy();
    expect(screen.getByText("Адміністратор захищений")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Заблокувати" }));
    fireEvent.click(screen.getByRole("button", { name: "Підтвердити блокування" }));

    expect(
      await screen.findByText("Користувача заблоковано — активні сесії анульовано.")
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Розблокувати" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Розблокувати" }));
    expect(await screen.findByText("Користувача розблоковано.")).toBeTruthy();
  });
});

{/*Використання ШІ: для генерації тесту використано ШІ Gemini. Код перевірено учасником команди.*/}
