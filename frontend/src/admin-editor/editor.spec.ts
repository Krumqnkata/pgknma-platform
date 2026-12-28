import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createEditor, type EditorOptions } from "./editor";

const start = (text: string, options: EditorOptions = {}) => {
  const area = document.createElement("textarea");
  area.value = text;
  document.body.append(area);
  return { area, editor: createEditor(area, options), page: () => document.querySelector<HTMLElement>(".te-text")! };
};
const press = (name: string) => [...document.querySelectorAll<HTMLButtonElement>(".te button, dialog button")].find((button) => (button.title || button.textContent).startsWith(name))!.click();

describe("the editor over a field", () => {
  beforeEach(() => {
    // What jsdom does not have and the editor asks for.
    HTMLDialogElement.prototype.showModal ??= function open(this: HTMLDialogElement) { this.open = true; };
    HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) { this.open = false; this.dispatchEvent(new Event("close")); };
    Range.prototype.getClientRects ??= () => [] as unknown as DOMRectList;
    Range.prototype.getBoundingClientRect ??= () => new DOMRect();
    document.elementFromPoint ??= () => null;
  });
  afterEach(() => { document.querySelectorAll("textarea").forEach((area) => area.textEditor?.destroy()); document.body.replaceChildren(); });

  it("shows bold words bold and leaves the field as it was", () => {
    const { area, page } = start("Виж **това**\n\n\n\n* едно");
    expect(page().querySelector("strong")?.textContent).toBe("това");
    expect(area.hidden).toBe(true);
    expect(area.value).toBe("Виж **това**\n\n\n\n* едно");
  });

  it("opens a saved video and a button as what they are", () => {
    const { page } = start('[Концерт](https://youtu.be/dQw4w9WgXcQ "видео")\n\n[Запиши се](/contact "бутон")');
    expect(page().querySelector<HTMLInputElement>(".is-video .te-field")?.value).toBe("Концерт");
    expect(page().querySelector(".is-button .te-button")?.textContent).toBe("Запиши се");
  });

  it("tells the form about every change", () => {
    const { area } = start("Текст");
    const heard = vi.fn();
    document.body.addEventListener("input", heard);
    press("Списък");
    expect(area.value).toBe("- Текст");
    expect(heard).toHaveBeenCalledTimes(1);
  });

  it("takes a text that something else has put in the field", () => {
    const { area, editor, page } = start("Старо");
    area.value = "## Върнат текст";
    area.dispatchEvent(new Event("input", { bubbles: true }));
    expect(page().querySelector("h2")?.textContent).toBe("Върнат текст");
    expect(editor.value("**ново**")).toBe("**ново**");
    expect(page().querySelector("strong")?.textContent).toBe("ново");
  });

  it("shows the signs in „Код“ and reads them back", () => {
    const { area, page } = start("Текст");
    press("Текстът със знаците му");
    expect(area.hidden).toBe(false);
    area.value = "### Ново";
    area.dispatchEvent(new Event("input", { bubbles: true }));
    press("Текстът със знаците му");
    expect(page().querySelector("h3")?.textContent).toBe("Ново");
    expect(area.value).toBe("### Ново");
  });

  it("changes nothing with AI until a person accepts it", async () => {
    const assist = vi.fn().mockResolvedValue("Имаме изпит в кабинет 204.");
    const { area } = start("Имаме изпит в кабинт 204.", { assist });
    press("Поправи");
    await vi.waitFor(() => expect(document.querySelector("dialog ins")?.textContent).toBe("кабинет"));
    expect(assist).toHaveBeenCalledWith("fix", "Имаме изпит в кабинт 204.");
    expect(area.value).toBe("Имаме изпит в кабинт 204.");
    press("Приеми");
    expect(area.value).toBe("Имаме изпит в кабинет 204.");
  });

  it("has only the simple tools for a notice", () => {
    const { area } = start("Утре **няма** занятия <3", { simple: true });
    expect(document.querySelector(".te-add, .te-style, .te-to-code, .te-ai")).toBeNull();
    press("Списък");
    expect(area.value).toBe("- Утре **няма** занятия <3");
  });

  it("only shows a text that may not be changed", () => {
    const { page } = start("Текст", { readOnly: true });
    expect(page().getAttribute("contenteditable")).toBe("false");
    expect(document.querySelector<HTMLElement>(".te-bar")?.hidden).toBe(true);
  });
});
