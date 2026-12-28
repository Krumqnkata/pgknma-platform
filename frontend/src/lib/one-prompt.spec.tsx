import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type Wish = "no" | "later" | "now";

/** A visit: the module is new, what the browser keeps is not. */
const visit = async (wishes: { install: Wish; push: Wish }, cookies = false) => {
  vi.resetModules();
  const { setCookieWindowOpen, useAskTurn } = await import("./one-prompt");
  setCookieWindowOpen(cookies);
  const One = ({ name, wish }: { name: "install" | "push"; wish: Wish }) => (useAskTurn(name, wish) ? <p>{name}</p> : null);
  const both = (now: typeof wishes) => <><One name="install" wish={now.install} /><One name="push" wish={now.push} /></>;
  const { container, rerender } = render(both(wishes));
  return { shown: () => container.textContent, change: (now: typeof wishes) => { rerender(both(now)); return container.textContent; }, answerCookies: () => act(() => setCookieWindowOpen(false)) };
};

describe("which of the two windows asks", () => {
  beforeEach(() => localStorage.clear());
  afterEach(cleanup);

  it("lets the notifications ask first, though installing is ready at once", async () => {
    const { shown, change } = await visit({ install: "now", push: "later" });
    expect(shown()).toBe("");
    expect(change({ install: "now", push: "now" })).toBe("push");
    expect(change({ install: "now", push: "no" })).toBe(""); // one question in a visit
  });

  it("takes turns when nobody answers, also when the second page is never opened", async () => {
    const found: (string | null)[] = [];
    for (let time = 0; time < 4; time += 1) {
      found.push((await visit({ install: "now", push: "later" })).shown());
      cleanup();
    }
    expect(found).toEqual(["", "install", "", "install"]);
  });

  it("does not wait for a window that has nothing to ask", async () => {
    expect((await visit({ install: "now", push: "no" })).shown()).toBe("install");
    cleanup();
    expect((await visit({ install: "no", push: "now" })).shown()).toBe("push");
  });

  it("waits for the cookies", async () => {
    const { shown, answerCookies } = await visit({ install: "no", push: "now" }, true);
    expect(shown()).toBe("");
    answerCookies();
    expect(shown()).toBe("push");
  });

  it("keeps a closed window quiet for a month", async () => {
    const { closeForNow, isClosedForNow } = await import("./one-prompt");
    expect(isClosedForNow("key")).toBe(false);
    closeForNow("key");
    expect(isClosedForNow("key")).toBe(true);
    const month = vi.spyOn(Date, "now").mockReturnValue(Date.now() + 31 * 24 * 60 * 60 * 1000);
    expect(isClosedForNow("key")).toBe(false);
    month.mockRestore();
  });
});
