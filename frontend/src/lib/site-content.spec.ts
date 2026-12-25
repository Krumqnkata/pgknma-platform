import { describe, expect, it } from "vitest";

import appSource from "@/App.tsx?raw";
import { DEFAULT_CONTENT, mergeContent, phoneLink, textAt, withoutColour } from "@/lib/site-content";
import { isSitePath } from "@/lib/site-navigation";

const WITHOUT_TEXTS = ["/verify-email", "*"]; // not real pages for visitors

describe("the texts of the site", () => {
  it("has a name and a description for every page in App.tsx", () => {
    const paths = [...appSource.matchAll(/<Route\s+path="([^"]+)"/g)].map((match) => match[1]).filter((path) => !path.includes(":") && !WITHOUT_TEXTS.includes(path));
    expect(paths.length).toBeGreaterThan(10);
    for (const path of paths) {
      expect(DEFAULT_CONTENT.pages[path]?.name, `Липсва име за ${path} в backend/blog/site_content.json`).toBeTruthy();
      expect(DEFAULT_CONTENT.pages[path]?.description, `Липсва описание за ${path} в backend/blog/site_content.json`).toBeTruthy();
    }
  });

  it("puts only the changes over the first texts", () => {
    const content = mergeContent({
      home: { hero_text: "Ново" },
      pages: { "/news": { name: "Вести" } },
      ...({ "from a newer version": { x: 1 } } as object),
    });
    expect(content.home.hero_text).toBe("Ново");
    expect(content.home.hero_label).toBe(DEFAULT_CONTENT.home.hero_label);
    expect(content.pages["/news"]).toEqual({ ...DEFAULT_CONTENT.pages["/news"], name: "Вести" });
    expect(content.pages["/faq"]).toEqual(DEFAULT_CONTENT.pages["/faq"]);
    expect(DEFAULT_CONTENT.home.hero_text).not.toBe("Ново");
  });

  it("finds a text in a list and is quiet about one that is gone", () => {
    expect(textAt(DEFAULT_CONTENT, "faq", ["questions", 0, "question"])).toBe("Какво е ПГКНМА Блог?");
    expect(textAt(DEFAULT_CONTENT, "faq", ["questions", 999, "question"])).toBe("");
    expect(withoutColour("Последни *новини*")).toBe("Последни новини");
    expect(phoneLink("+359 88 499 4500")).toBe("tel:+359884994500");
  });

  it("knows which addresses React draws", () => {
    expect(["/", "/news", "/priem-2027", "/administracia"].every(isSitePath)).toBe(true);
    expect(["/admin/", "/files/a.pdf", "/valentines", "https://pgknma.com"].some(isSitePath)).toBe(false);
  });
});
