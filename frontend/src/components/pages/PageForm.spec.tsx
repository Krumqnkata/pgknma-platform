import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";

import { PageForm } from "@/components/pages/PageForm";
import { Countdown } from "@/components/pages/PageParts";
import { PageFormError, sendPageForm, type PageFormBlock } from "@/lib/api";

const signedIn = vi.hoisted(() => ({ isAuthenticated: false }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => signedIn }));
vi.mock("@/lib/api", async (original) => ({ ...await original<typeof import("@/lib/api")>(), sendPageForm: vi.fn() }));

const form: PageFormBlock = {
  type: "form", key: "abcd1234", title: "Клуб по роботика", text: "", button: "Запишете се", thanks: "Ще се видим във вторник.", closes: "", who: "all", keep: "3 месеца", state: "open",
  questions: [
    { key: "a", label: "Име", kind: "short", options: [], required: true }, { key: "b", label: "Ден", kind: "choice", options: ["Вторник", "Петък"], required: true },
    { key: "c", label: "Умееш", kind: "many", options: ["Python", "C++"], required: false }, { key: "d", label: "Ще идвам", kind: "yes", options: [], required: true },
  ],
};
const show = (change: Partial<PageFormBlock> = {}, preview = false) => render(<MemoryRouter><PageForm form={{ ...form, ...change }} path="/klub" preview={preview} /></MemoryRouter>);

describe("a form of a page", () => {
  beforeEach(() => { signedIn.isAuthenticated = false; });

  it("sends the answers by the names of the questions and says thanks", async () => {
    vi.mocked(sendPageForm).mockResolvedValue();
    const { container } = show();
    expect((await axe(container)).violations).toEqual([]);
    await userEvent.type(screen.getByLabelText(/Име/), "Иван");
    await userEvent.click(screen.getByLabelText("Петък"));
    await userEvent.click(screen.getByLabelText("Python"));
    await userEvent.click(screen.getByLabelText(/Ще идвам/));
    await userEvent.click(screen.getByRole("button", { name: "Запишете се" }));
    expect(sendPageForm).toHaveBeenCalledWith("/klub", "abcd1234", { a: "Иван", b: "Петък", c: ["Python"], d: true }, "");
    expect((await screen.findByText("Ще се видим във вторник."))).toBeTruthy();
  });

  it("shows each mistake under its question and keeps what was typed", async () => {
    vi.mocked(sendPageForm).mockRejectedValue(new PageFormError("Проверете отбелязаните полета.", { b: "Изберете отговор." }));
    show();
    await userEvent.type(screen.getByLabelText(/Име/), "Иван");
    await userEvent.click(screen.getByRole("button", { name: "Запишете се" }));
    expect((await screen.findByText("Изберете отговор."))).toBeTruthy();
    expect((screen.getByLabelText(/Име/) as HTMLInputElement).value).toBe("Иван");
    await userEvent.click(screen.getByLabelText("Вторник"));
    expect(screen.queryByText("Изберете отговор.")).toBeNull();
  });

  it("says why it cannot be filled in", () => {
    const { unmount } = show({ state: "full" });
    expect(screen.getByRole("status").textContent).toBe("Всички места са заети.");
    unmount();
    show({ who: "members" });
    expect(screen.getByRole("link", { name: "Влезте и попълнете" })).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("sends nothing from a preview", async () => {
    show({}, true);
    await userEvent.click(screen.getByRole("button", { name: "Запишете се" }));
    expect(screen.getByRole("alert").textContent).toContain("нищо не се изпраща");
    expect(sendPageForm).not.toHaveBeenCalled();
  });
});

describe("a countdown", () => {
  it("counts to the day and then shows only the sentence for after it", () => {
    const { unmount } = render(<Countdown title="До празника" date={new Date(Date.now() + 90_060_000).toISOString()} after="Започна" />);
    expect(screen.getByRole("timer").getAttribute("aria-label")).toBe("1 ден, 1 час, 1 минута");
    unmount();
    const over = render(<Countdown title="До празника" date="2026-01-01T10:00:00+02:00" after="Започна" />);
    expect(over.container.textContent).toBe("Започна");
    over.rerender(<Countdown title="До празника" date="2026-01-01T10:00:00+02:00" after="" />);
    expect(over.container.innerHTML).toBe("");
  });
});
