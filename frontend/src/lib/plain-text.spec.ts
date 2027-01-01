import { describe, expect, it } from "vitest";

import { plainText } from "./plain-text";

describe("plainText", () => {
  it("keeps dates, classes and numbers", () => {
    expect(plainText("Среща на 15.12.2026 г. в 14.30 ч. за 8. клас – зала 2-3.")).toBe("Среща на 15.12.2026 г. в 14.30 ч. за 8. клас – зала 2-3.");
  });

  it("drops the signs of a list, a heading and a quote only at the start of a line", () => {
    expect(plainText("## Програма\n\n1. Откриване\n2. Награди\n\n- песни > танци\n\n> Елате!")).toBe("Програма Откриване Награди песни > танци Елате!");
  });

  it("reads neither code nor HTML", () => {
    expect(plainText("Преди ```js\nconst a = 1;\n``` след <div class=\"x\">кутия</div> <iframe src=\"https://a.bg\"></iframe>край")).toBe("Преди след кутия край");
  });

  it("keeps the words of links and bold text", () => {
    expect(plainText("**Важно:** вижте [програмата](/program) и *не* закъснявай, 2 * 3 * 4, име_на_файл")).toBe("Важно: вижте програмата и не закъснявай, 2 * 3 * 4, име_на_файл");
  });
});
