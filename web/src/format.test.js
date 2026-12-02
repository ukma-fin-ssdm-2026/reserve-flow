import { describe, expect, it } from "vitest";
import { allowedActions, formatSlot } from "./format.js";

describe("allowedActions (правила D-03)", () => {
  it("клієнт може скасувати очікуване або підтверджене бронювання", () => {
    expect(allowedActions("Client", "Pending")).toEqual(["Cancelled"]);
    expect(allowedActions("Client", "Confirmed")).toEqual(["Cancelled"]);
  });

  it("клієнт не може змінити відхилене чи скасоване", () => {
    expect(allowedActions("Client", "Rejected")).toEqual([]);
    expect(allowedActions("Client", "Cancelled")).toEqual([]);
  });

  it("постачальник підтверджує або відхиляє лише очікуване", () => {
    expect(allowedActions("Provider", "Pending")).toEqual(["Confirmed", "Rejected"]);
    expect(allowedActions("Provider", "Confirmed")).toEqual([]);
  });

  it("адміністратор лише переглядає", () => {
    expect(allowedActions("Admin", "Pending")).toEqual([]);
  });
});

describe("formatSlot", () => {
  it("показує час за Києвом", () => {
    // 15.11.2026 12:00 UTC = 14:00 за Києвом (зимовий час, UTC+2)
    const slot = { start_time: "2026-11-15T12:00:00Z", end_time: "2026-11-15T13:30:00Z" };
    expect(formatSlot(slot)).toContain("14:00");
    expect(formatSlot(slot)).toContain("15:30");
  });
});
