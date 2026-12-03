import { describe, expect, it } from "vitest";
import { allowedActions, formatSlot, groupSlotsByDay } from "./format.js";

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

describe("groupSlotsByDay", () => {
  const now = new Date("2026-12-03T10:00:00Z");
  const slot = (id, start) => ({ id, start_time: start, end_time: start });

  it("сортує за часом, групує по днях за Києвом і приховує минулі", () => {
    const { groups, hiddenPast } = groupSlotsByDay(
      [
        slot("b", "2026-12-04T09:00:00Z"),
        slot("past", "2026-12-03T06:30:00Z"),
        slot("a", "2026-12-04T06:30:00Z"),
        slot("c", "2026-12-03T22:30:00Z"), // 00:30 4 грудня за Києвом
        slot("d", "2026-12-03T11:30:00Z"),
      ],
      now
    );

    expect(hiddenPast).toBe(1);
    expect(groups.map((g) => g.key)).toEqual(["2026-12-03", "2026-12-04"]);
    expect(groups[0].slots.map((s) => s.id)).toEqual(["d"]);
    expect(groups[1].slots.map((s) => s.id)).toEqual(["c", "a", "b"]);
    expect(groups[1].heading).toContain("4 грудня");
  });
});
