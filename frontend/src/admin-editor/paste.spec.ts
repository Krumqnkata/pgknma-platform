import { describe, expect, it } from "vitest";

import { compare } from "./diff";
import { cleanPaste, looksWritten } from "./paste";

const word = (level: number, sign: string, text: string) => (
  `<p class="MsoListParagraph" style="mso-list:l0 level${level} lfo1"><![if !supportLists]><span style="mso-list:Ignore">${sign}<span>&nbsp;</span></span><![endif]>${text}</p>`
);

describe("text from other programs", () => {
  it("makes real lists from the paragraphs of Word", () => {
    expect(cleanPaste(`<p>Преди</p>${word(1, "1.", "едно")}${word(2, "а.", "вътре")}${word(1, "2.", "две")}<p>Между</p>${word(1, "·", "точка")}`)).toBe(
      "<p>Преди</p><ol><li><p>едно</p><ol><li><p>вътре</p></li></ol></li><li><p>две</p></li></ol><p>Между</p><ul><li><p>точка</p></li></ul>",
    );
  });

  it("starts the headings one step lower and forgets the false bold of Google Docs", () => {
    expect(cleanPaste('<b style="font-weight:normal"><h1><b>План</b></h1><p>Текст</p></b>')).toBe("<h2>План</h2><p>Текст</p>");
  });

  it("gives a table a first row with names and one line in each cell", () => {
    expect(cleanPaste("<table><tr><td colspan=2><p>Ден</p><p>и час</p></td></tr><tr><td>1</td></tr></table>"))
      .toBe("<table><tbody><tr><th>Ден<br>и час</th></tr><tr><td>1</td></tr></tbody></table>");
  });

  it("knows Markdown from an ordinary sentence", () => {
    for (const text of ["## План", "- едно\n- две", "1. първо", "виж **това**", "| а | б |", "[тук](https://a.bg)"]) expect(looksWritten(text), text).toBe(true);
    for (const text of ["8. клас отива", "24. май е", "5 * 3 = 15", "обикновено", "a*b*c"]) expect(looksWritten(text), text).toBe(false);
  });
});

describe("the comparison for the helper with AI", () => {
  it("shows only the words that are different", () => {
    expect(compare("Утре имаме изпит в кабинт 204, ела.", "Утре имаме изпит в кабинет 204, ела."))
      .toEqual([{ text: "Утре имаме изпит в ", kind: "same" }, { text: "кабинт", kind: "gone" }, { text: "кабинет", kind: "new" }, { text: " 204, ела.", kind: "same" }]);
    expect(compare("същото", "същото")).toEqual([{ text: "същото", kind: "same" }]);
    expect(compare("", "ново")).toEqual([{ text: "ново", kind: "new" }]);
  });
});
