import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import RoomManager from "./RoomManager.jsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const ADMIN_SESSION = {
  access_token: "jwt",
  user: { id: "a1", email: "admin@ukma.edu.ua", full_name: "Адмін", role: "Admin" },
};

const FROZEN_ROOM = {
  id: "r1",
  provider_id: "p-old",
  provider_email: "provider@ukma.edu.ua",
  provider_blocked: true,
  name_ua: "Аудиторія 1-225",
  name_en: "Room 1-225",
  building_ua: "Корпус 1",
  building_en: "Building 1",
  room_number: "225",
  capacity: 40,
  has_projector: true,
  is_shelter: false,
  moderation_status: "Approved",
  approved_by: "a1",
  decision_reason: null,
};

const PROVIDERS = [
  { id: "p-old", email: "provider@ukma.edu.ua", full_name: "Старий", role: "Provider" },
  { id: "p-new", email: "new@ukma.edu.ua", full_name: "Новий Постачальник", role: "Provider" },
];

function reply(status, body) {
  return Promise.resolve({ ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body) });
}

function page(items) {
  return { items, pagination: { total: items.length, limit: 20, offset: 0, has_more: false } };
}

function mockApi(routes) {
  const fetchMock = vi.fn((url, options) => {
    const key = `${options.method} ${url.pathname.replace("/api/v1", "")}`;
    const handler = routes[key];
    return handler ? handler(url, options.body ? JSON.parse(options.body) : undefined) : reply(404, {});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("RoomManager: приміщення заблокованого постачальника (FR-012)", () => {
  it("показує позначку «заморожено» і призначає іншого активного постачальника", async () => {
    const reassigned = {
      ...FROZEN_ROOM,
      provider_id: "p-new",
      provider_email: "new@ukma.edu.ua",
      provider_blocked: false,
    };
    const fetchMock = mockApi({
      "GET /admin/rooms": () => reply(200, page([FROZEN_ROOM])),
      "GET /admin/users": () => reply(200, page(PROVIDERS)),
      "PATCH /admin/rooms/r1/provider": () => reply(200, reassigned),
    });
    render(<RoomManager session={ADMIN_SESSION} />);

    expect(await screen.findByText("Заморожено: постачальника заблоковано")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Змінити постачальника" }));
    const select = await screen.findByLabelText("Новий постачальник");
    await waitFor(() => expect(select.disabled).toBe(false));

    // Поточного постачальника серед варіантів немає; запит — лише активних постачальників
    const usersCall = fetchMock.mock.calls.find(([url]) => url.pathname.endsWith("/admin/users"));
    expect(usersCall[0].searchParams.get("role")).toBe("Provider");
    expect(usersCall[0].searchParams.get("is_blocked")).toBe("false");
    expect(screen.queryByRole("option", { name: /Старий/ })).toBeNull();

    fireEvent.change(select, { target: { value: "p-new" } });
    fireEvent.click(screen.getByRole("button", { name: "Призначити" }));

    await screen.findByText(/Постачальника змінено/);
    const patch = fetchMock.mock.calls.find(([, options]) => options.method === "PATCH");
    expect(patch[0].pathname).toBe("/api/v1/admin/rooms/r1/provider");
    expect(JSON.parse(patch[1].body)).toEqual({ provider_id: "p-new" });
    expect(screen.queryByText("Заморожено: постачальника заблоковано")).toBeNull();
    expect(screen.getByText(/new@ukma\.edu\.ua/)).toBeTruthy();
  });

  it("повідомляє, якщо інших активних постачальників немає", async () => {
    mockApi({
      "GET /admin/rooms": () => reply(200, page([FROZEN_ROOM])),
      "GET /admin/users": () => reply(200, page([PROVIDERS[0]])),
    });
    render(<RoomManager session={ADMIN_SESSION} />);

    fireEvent.click(await screen.findByRole("button", { name: "Змінити постачальника" }));

    expect(await screen.findByText("Немає інших активних постачальників.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Призначити" })).toBeNull();
  });

  it("не показує зміну постачальника самому постачальнику", async () => {
    mockApi({ "GET /rooms": () => reply(200, page([{ ...FROZEN_ROOM, provider_blocked: false }])) });
    render(
      <RoomManager session={{ access_token: "jwt", user: { id: "p-old", role: "Provider" } }} />
    );

    expect(await screen.findByText("Аудиторія 1-225")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Змінити постачальника" })).toBeNull();
  });
});
