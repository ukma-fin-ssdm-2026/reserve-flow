import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import AdminUsers from "./AdminUsers.jsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const SESSION = { access_token: "jwt", user: { full_name: "Адмін", role: "Admin" } };
const USERS = [
  { id: "a1", email: "admin@ukma.edu.ua", full_name: "Тестовий Адмін", role: "Admin", is_blocked: false },
  { id: "c1", email: "olena@ukma.edu.ua", full_name: "Олена Петренко", role: "Client", is_blocked: false },
];

function reply(status, body) {
  return Promise.resolve({ ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body) });
}

function mockApi(roleReply) {
  const fetchMock = vi.fn((url, options) => {
    const path = url.pathname.replace("/api/v1", "");
    if (options.method === "GET" && path === "/admin/users") {
      return reply(200, { items: USERS, pagination: { total: 2, limit: 20, offset: 0, has_more: false } });
    }
    if (options.method === "PATCH" && path === "/admin/users/c1/role") {
      return roleReply(JSON.parse(options.body));
    }
    return reply(404, {});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("AdminUsers: зміна ролі (FR-001, FR-012)", () => {
  it("адміністратор призначає клієнту роль постачальника", async () => {
    const fetchMock = mockApi((body) => reply(200, { ...USERS[1], role: body.role }));
    render(<AdminUsers session={SESSION} />);

    const row = (await screen.findByText("Олена Петренко")).closest("li");
    fireEvent.change(within(row).getByLabelText("Змінити роль"), { target: { value: "Provider" } });

    await screen.findByText(/Роль змінено на «Постачальник»/);
    const patch = fetchMock.mock.calls.find(([, o]) => o.method === "PATCH");
    expect(JSON.parse(patch[1].body)).toEqual({ role: "Provider" });
    expect(within(row).getByText("Постачальник", { selector: ".badge" })).toBeTruthy();
  });

  it("для адміністратора вибору ролі немає", async () => {
    mockApi(() => reply(200, {}));
    render(<AdminUsers session={SESSION} />);

    const row = (await screen.findByText("Тестовий Адмін")).closest("li");
    expect(within(row).queryByLabelText("Змінити роль")).toBeNull();
  });

  it("показує помилку сервера", async () => {
    mockApi(() =>
      reply(403, { error: { code: "FORBIDDEN", message: "Неможливо змінити роль", details: [] } })
    );
    render(<AdminUsers session={SESSION} />);

    const row = (await screen.findByText("Олена Петренко")).closest("li");
    fireEvent.change(within(row).getByLabelText("Змінити роль"), { target: { value: "Admin" } });

    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
  });
});

/* Використання ШІ: тести написано за допомогою ШІ Claude. */
