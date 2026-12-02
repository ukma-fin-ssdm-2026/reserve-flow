import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, request } from "./api.js";

function mockFetch(status, body) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("request", () => {
  it("додає Bearer-токен і пропускає порожні параметри запиту", async () => {
    const fetchMock = mockFetch(200, { items: [] });

    await request("/slots", { token: "t0k", query: { date: "2026-12-10", building: "", capacity: null } });

    const [url, options] = fetchMock.mock.calls[0];
    expect(url.pathname).toBe("/api/v1/slots");
    expect(url.searchParams.get("date")).toBe("2026-12-10");
    expect(url.searchParams.has("building")).toBe(false);
    expect(url.searchParams.has("capacity")).toBe(false);
    expect(options.headers.Authorization).toBe("Bearer t0k");
  });

  it("перетворює тіло помилки API на ApiError з кодом і повідомленням", async () => {
    mockFetch(409, { error: { code: "SLOT_UNAVAILABLE", message: "Обраний час уже зайнято" } });

    const promise = request("/bookings", { method: "POST", body: {} });

    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toMatchObject({
      status: 409,
      code: "SLOT_UNAVAILABLE",
      message: "Обраний час уже зайнято",
    });
  });
});

describe("api", () => {
  it("відхилення надсилає причину, скасування — лише статус", async () => {
    const fetchMock = mockFetch(200, {});

    await api.updateBooking("t", "b1", "Rejected", "Ремонт");
    await api.updateBooking("t", "b1", "Cancelled");

    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ status: "Rejected", reason: "Ремонт" });
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ status: "Cancelled" });
  });

  it("закриття слота надсилає причину", async () => {
    const fetchMock = mockFetch(200, {});

    await api.updateSlot("t", "s1", false, "Ремонт");

    expect(fetchMock.mock.calls[0][1].method).toBe("PATCH");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      is_available: false,
      closure_reason: "Ремонт",
    });
  });
});
