import { describe, expect, it } from "vitest";
import { passwordProblems } from "./password.js";

describe("passwordProblems", () => {
  it("повторює правила сервера", () => {
    expect(passwordProblems("strong-pass1")).toEqual([]);
    expect(passwordProblems("abc1")).toContain("tooShort");
    expect(passwordProblems("password")).toContain("noDigit");
    expect(passwordProblems("12345678")).toContain("noLetter");
    expect(passwordProblems("ї".repeat(36) + "a1")).toContain("tooLong");
  });
});

/* Використання ШІ: тест перенесено з Register.test.jsx за допомогою ШІ Claude. */
