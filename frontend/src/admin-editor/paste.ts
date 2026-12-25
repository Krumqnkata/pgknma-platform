/** Text copied from Word, Google Docs or another site, before the editor reads it. */

/** In Word a list is a row of paragraphs with a drawn dot or number in front. */
function wordLists(body: HTMLElement) {
  const items = [...body.querySelectorAll<HTMLElement>("p[style*='mso-list'], p[class*='MsoListParagraph']")];
  let lists: { level: number; list: HTMLElement }[] = [];
  let last: Element | null = null;
  items.forEach((paragraph) => {
    const level = Number(/level(\d)/.exec(paragraph.getAttribute("style") ?? "")?.[1] ?? 1);
    const sign = paragraph.querySelector<HTMLElement>("span[style*='mso-list:Ignore'], span[style*='mso-list: Ignore']");
    const drawn = sign?.textContent.trim() ?? "";
    sign?.remove();
    const top = lists[0]?.list;
    if (last === null || paragraph.previousElementSibling !== top) lists = [];
    lists = lists.filter((one) => one.level <= level);
    if (lists[lists.length - 1]?.level !== level) {
      const list = document.createElement(/^[\w\u0430-\u044f]{1,3}[.)]$/i.test(drawn) ? "ol" : "ul");
      const outer = lists[lists.length - 1]?.list;
      if (outer) (outer.lastElementChild ?? outer).append(list); else paragraph.before(list);
      lists.push({ level, list });
    }
    const item = document.createElement("li");
    const text = document.createElement("p");
    text.append(...paragraph.childNodes);
    item.append(text);
    lists[lists.length - 1].list.append(item);
    paragraph.remove();
    last = item;
  });
}

const rename = (element: Element, tag: string) => {
  const next = document.createElement(tag);
  next.append(...element.childNodes);
  element.replaceWith(next);
};

export function cleanPaste(html: string): string {
  const { body } = new DOMParser().parseFromString(html.replace(/<!--\[if[\s\S]*?<!\[endif\]-->/g, "").replace(/<!\[(if|endif)[^\]]*\]>/g, "").replace(/<\/?o:p>/g, ""), "text/html");
  body.querySelectorAll("script, style, meta, link, title").forEach((element) => element.remove());
  wordLists(body);
  // Google Docs puts the whole text in a „bold“ that is not bold.
  body.querySelectorAll<HTMLElement>("b, strong").forEach((bold) => { if (/^(normal|400)$/.test(bold.style.fontWeight)) bold.replaceWith(...bold.childNodes); });
  // The big heading of the page is its title, so in the text the headings start one step lower.
  body.querySelectorAll("h1").forEach((heading) => rename(heading, "h2"));
  body.querySelectorAll("h4, h5, h6").forEach((heading) => rename(heading, "h3"));
  body.querySelectorAll("h2 b, h2 strong, h3 b, h3 strong").forEach((bold) => bold.replaceWith(...bold.childNodes));
  body.querySelectorAll("td, th").forEach((cell) => {
    cell.removeAttribute("rowspan");
    cell.removeAttribute("colspan");
    const parts = [...cell.querySelectorAll("p, div")];
    parts.forEach((part, index) => { if (index < parts.length - 1) part.append(document.createElement("br")); part.replaceWith(...part.childNodes); });
  });
  // A table has a first row with names.
  body.querySelectorAll("table").forEach((table) => { if (!table.querySelector("th")) table.rows[0]?.querySelectorAll("td").forEach((cell) => rename(cell, "th")); });
  return body.innerHTML;
}

/** Signs of Markdown in a plain text, for example copied from a chat with an AI. */
export const looksWritten = (text: string) => /^#{1,6} \S|^\s*[-*+] \S|^\s*1\. \S|\*\*\S[^*\n]*\*\*|^\|.+\|$|\[[^\]\n]+\]\(\S+\)/m.test(text);
