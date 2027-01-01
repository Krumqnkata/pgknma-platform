import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { axe } from "vitest-axe";

import SiteNotice from "@/components/SiteNotice";
import { SiteContentContext } from "@/contexts/site-content-context";
import { DEFAULT_CONTENT, mergeContent, shownLinks } from "@/lib/site-content";

const show = (change: object) => {
  const content = mergeContent({ notice: { visible: true, text: "Утре няма учебни занятия", ...change } });
  return render(<MemoryRouter><SiteContentContext.Provider value={{ content, around: [], version: "", refresh: async () => undefined }}><SiteNotice /></SiteContentContext.Provider></MemoryRouter>);
};
const inHours = (hours: number) => new Date(Date.now() + hours * 3_600_000).toISOString();

describe("the message on top of the site", () => {
  beforeEach(() => localStorage.clear());

  it("is there with its link and has no accessibility problems", async () => {
    const { container } = show({ link: "/news", until: inHours(2) });
    expect(screen.getByRole("region", { name: "Съобщение" }).textContent).toContain("Утре няма учебни занятия");
    expect(screen.getByRole("link", { name: "Вижте повече" }).getAttribute("href")).toBe("/news");
    expect((await axe(container)).violations).toEqual([]);
  });

  it("is not there when it is off, empty or its day has passed", () => {
    for (const change of [{ visible: false }, { text: "" }, { until: inHours(-1) }]) {
      const { container, unmount } = show(change);
      expect(container.innerHTML).toBe("");
      unmount();
    }
  });

  it("stays closed until its text is changed", async () => {
    const { unmount } = show({ tone: "urgent" });
    await userEvent.click(screen.getByRole("button", { name: "Затворете съобщението" }));
    expect(screen.queryByRole("alert")).toBeNull();
    unmount();
    show({ tone: "urgent" }).unmount();
    show({ tone: "urgent", text: "Ново" });
    expect(screen.getByRole("alert").textContent).toContain("Ново");
  });
});

describe("the menus", () => {
  it("leave out pages that cannot be opened and keep the place of the others", () => {
    const { main } = DEFAULT_CONTENT.menus;
    const { menus } = mergeContent({}, [main[0].link]);
    expect(shownLinks(menus.main).map(({ index }) => index)).toEqual(main.slice(1).map((_, index) => index + 1));
  });
});
