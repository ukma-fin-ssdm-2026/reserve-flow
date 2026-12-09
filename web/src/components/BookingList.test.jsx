import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import BookingList from "./BookingList.jsx";
import SlotSearch from "./SlotSearch.jsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const PROVIDER_SESSION = {
  access_token: "jwt",
  user: { id: "p1", email: "provider@ukma.edu.ua", full_name: "Постачальник", role: "Provider" },
};

const FUTURE = new Date(Date.now() + 2 * 24 * 3600 * 1000);
const SLOT_INFO = {
  start_time: FUTURE.toISOString(),
  end_time: new Date(FUTURE.getTime() + 80 * 60 * 1000).toISOString(),
  room_name: "Аудиторія 1-225",
  building: "Корпус 1",
  room_number: "225",
};

const CONFIRMED = {
  id: "b1",
  slot_id: "s1",
  user_id: "c1",
  status: "Confirmed",
  purpose: "Семінар",
  reason: null,
  created_at: "2026-12-01T10:00:00+02:00",
  slot: SLOT_INFO,
};

function reply(status, body) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  });
}

function page(items) {
  return { items, pagination: { total: items.length, limit: 20, offset: 0, has_more: false } };
}

function mockApi(routes) {
  const fetchMock = vi.fn((url, options) => {
    const key = `${options.method} ${url.pathname.replace("/api/v1", "")}`;
    const handler = routes[key];
    return handler
      ? handler(url, options.body ? JSON.parse(options.body) : undefined)
      : reply(404, {});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("FR-009: закриття слота з активним бронюванням після підтвердження", () => {
  it("у бронюваннях постачальника попереджає і закриває слот з підтвердженням", async () => {
    let cancelled = false;
    const patchBodies = [];
    mockApi({
      "GET /bookings": () =>
        reply(
          200,
          page([cancelled ? { ...CONFIRMED, status: "Cancelled", reason: "Ремонт" } : CONFIRMED])
        ),
      "PATCH /slots/s1": (_url, body) => {
        patchBodies.push(body);
        cancelled = true;
        return reply(200, { id: "s1", is_available: false, closure_reason: "Ремонт" });
      },
    });

    render(<BookingList session={PROVIDER_SESSION} lang="uk" />);
    fireEvent.click(await screen.findByRole("button", { name: "Закрити слот" }));

    // Перший крок — лише попередження й причина, запит ще не надіслано
    expect(screen.getByRole("alert").textContent).toContain("бронювання буде скасовано");
    expect(patchBodies).toHaveLength(0);

    fireEvent.change(screen.getByLabelText("Причина закриття"), { target: { value: "Ремонт" } });
    fireEvent.click(screen.getByRole("button", { name: "Закрити й скасувати бронювання" }));

    await screen.findByText("Слот закрито, бронювання скасовано, клієнта сповіщено.");
    expect(patchBodies).toEqual([
      { is_available: false, closure_reason: "Ремонт", confirm_cancel_bookings: true },
    ]);
    await waitFor(() =>
      expect(document.querySelector(".badge-cancelled")?.textContent).toBe("Скасовано")
    );
    expect(screen.queryByRole("button", { name: "Закрити слот" })).toBeNull();
  });

  it("не пропонує закрити слот для неактивного бронювання", async () => {
    mockApi({
      "GET /bookings": () => reply(200, page([{ ...CONFIRMED, status: "Rejected" }])),
    });

    render(<BookingList session={PROVIDER_SESSION} lang="uk" />);
    await screen.findByText("Семінар");
    expect(screen.queryByRole("button", { name: "Закрити слот" })).toBeNull();
  });

  it("у пошуку слотів після 409 просить окремо підтвердити скасування бронювання", async () => {
    const patchBodies = [];
    mockApi({
      "GET /slots": () =>
        reply(
          200,
          page([
            {
              id: "s1",
              room_id: "r1",
              start_time: SLOT_INFO.start_time,
              end_time: SLOT_INFO.end_time,
              is_available: true,
              closure_reason: null,
            },
          ])
        ),
      "GET /rooms/r1": () =>
        reply(200, {
          id: "r1",
          name_ua: "Аудиторія 1-225",
          name_en: "Room 1-225",
          building_ua: "Корпус 1",
          building_en: "Building 1",
          room_number: "225",
          capacity: 40,
          has_projector: true,
          is_shelter: false,
        }),
      "PATCH /slots/s1": (_url, body) => {
        patchBodies.push(body);
        return body.confirm_cancel_bookings
          ? reply(200, { id: "s1", is_available: false, closure_reason: "Ремонт" })
          : reply(409, {
              error: {
                code: "ACTIVE_BOOKING_NEEDS_CONFIRMATION",
                message: "Слот має активне бронювання.",
                details: [],
              },
            });
      },
    });

    render(<SlotSearch session={PROVIDER_SESSION} lang="uk" />);
    fireEvent.click(screen.getByRole("button", { name: "Знайти" }));
    fireEvent.click(await screen.findByRole("button", { name: "Закрити слот" }));
    fireEvent.change(screen.getByLabelText("Причина закриття"), { target: { value: "Ремонт" } });
    fireEvent.click(screen.getByRole("button", { name: "OK" }));

    // 409: замість помилки — попередження й кнопка окремого підтвердження
    await screen.findByText(/бронювання буде скасовано/);
    fireEvent.click(screen.getByRole("button", { name: "Закрити й скасувати бронювання" }));

    await screen.findByText("Слот закрито, бронювання скасовано, клієнта сповіщено.");
    expect(patchBodies).toEqual([
      { is_available: false, closure_reason: "Ремонт" },
      { is_available: false, closure_reason: "Ремонт", confirm_cancel_bookings: true },
    ]);
  });
});

// Використання ШІ: тести підготовано за допомогою Claude Code за FR-009;
// сценарії перевірено учасниками команди.
