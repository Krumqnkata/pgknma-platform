/** Small pieces of the editor's screen. It runs in the admin and on the site, so it is without React. */
import { ICONS, type IconName } from "./icons";

export function make<K extends keyof HTMLElementTagNameMap>(tag: K, className = "", ...children: (globalThis.Node | string | false | null | undefined)[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...children.filter((child): child is globalThis.Node | string => Boolean(child)));
  return node;
}

export function icon(name: IconName) {
  const box = make("span", "te-icon");
  box.setAttribute("aria-hidden", "true");
  box.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;
  return box;
}

export function button(className: string, iconName: IconName | "", text: string, onClick: (event: MouseEvent) => void, label = "") {
  const node = make("button", className, iconName && icon(iconName), text && make("span", "", text));
  node.type = "button";
  if (label) { node.title = label; node.setAttribute("aria-label", label); }
  node.addEventListener("click", onClick);
  return node;
}

interface Question {
  name: string;
  label: string;
  value?: string;
  help?: string;
  max?: number;
  long?: boolean;
  required?: boolean;
  /** Offers the pages of the site while typing. */
  links?: boolean;
  fix?: (text: string) => string;
  check?: (text: string) => string;
}

let number = 0;

/** The pages of the site for an „Адрес“ field: [[address, name]]. */
let known: Promise<[string, string][]> | null = null;
export const setLinks = (load: () => Promise<[string, string][]>) => { known = null; loadLinks = load; };
let loadLinks: () => Promise<[string, string][]> = async () => [];

/** A window with a few fields. Gives what was typed, or null when it was closed. */
export function ask(title: string, questions: Question[], done = "Готово"): Promise<Record<string, string> | null> {
  return new Promise((resolve) => {
    const dialog = make("dialog", "te te-dialog");
    const id = `te-${(number += 1)}`;
    dialog.setAttribute("aria-labelledby", id);
    const heading = make("h2", "", title);
    heading.id = id;
    const fields = questions.map((question, index) => {
      const input = make(question.long ? "textarea" : "input");
      input.id = `${id}-${index}`;
      input.value = question.value ?? "";
      if (question.max) input.maxLength = question.max;
      if (input instanceof HTMLTextAreaElement) input.rows = 8;
      if (question.links) {
        const list = make("datalist");
        list.id = `${id}-links`;
        input.setAttribute("list", list.id);
        known ??= loadLinks().catch(() => []);
        void known.then((links) => list.append(...links.map(([address, name]) => new Option(name, address))));
        dialog.append(list);
      }
      const label = make("label", "", question.label);
      label.htmlFor = input.id;
      const problem = make("p", "te-problem");
      problem.setAttribute("role", "alert");
      return { question, input, problem, node: make("div", "te-question", label, input, question.help && make("p", "te-help", question.help), problem) };
    });
    let answer: Record<string, string> | null = null;
    const finish = () => {
      let wrong: HTMLElement | null = null;
      fields.forEach(({ question, input, problem }) => {
        const text = question.fix ? question.fix(input.value.trim()) : input.value.trim();
        input.value = text;
        problem.textContent = (question.required && !text && "Попълни това поле.") || (text && question.check?.(text)) || "";
        if (problem.textContent) wrong ??= input;
      });
      if (wrong) { (wrong as HTMLElement).focus(); return; }
      answer = Object.fromEntries(fields.map(({ question, input }) => [question.name, input.value]));
      dialog.close();
    };
    dialog.append(heading, ...fields.map(({ node }) => node), make("div", "te-actions", button("te-main", "check", done, finish), button("te-second", "", "Откажи", () => dialog.close())));
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && event.target instanceof HTMLInputElement) { event.preventDefault(); finish(); }
      event.stopPropagation(); // Ctrl+S and the arrows belong to the page behind it
    });
    dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
    dialog.addEventListener("close", () => { dialog.remove(); resolve(answer); });
    // The pencil of the site opens the editor in a window that keeps the keyboard for itself.
    (document.querySelector("[role=dialog][data-state=open]") ?? document.body).append(dialog);
    dialog.showModal();
    fields[0]?.input.focus();
    fields[0]?.input.select();
  });
}
