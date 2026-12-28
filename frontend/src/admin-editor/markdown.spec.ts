import { getSchema } from "@tiptap/core";
import { describe, expect, it } from "vitest";

import { MarkdownText } from "./markdown";
import { extensions } from "./nodes";

const schema = getSchema(extensions(""));
const text = new MarkdownText(schema);
const kinds = (source: string) => text.read(source).content.content.map(({ type }) => type.name);
/** The text after everything in it was written anew. */
const anew = (source: string) => text.text(text.read(source), true);

const EVERYTHING = `# Голямо

Първи ред с **важно**, *наклонено*, ~~старо~~ и \`код\`.  
Нов ред и [връзка](https://pgknma.space "Сайтът") с <https://pgknma.com>.

## Срокове

- едно
- две
  - вътре

3. трето
4. четвърто

> Цитат

> [!TIP]
> Съвет

---

| Ден | Час |
| :--- | ---: |
| Вторник | 14:00<br>и 15:00 |

\`\`\`python
print("**не е важно**")
\`\`\`

![Отбор](/files/a.webp "Отбор")

[Концерт](https://youtu.be/dQw4w9WgXcQ "видео")

[Запиши се](/contact "бутон")`;

describe("the text of the editor", () => {
  it("writes everything it knows the way it has read it", () => {
    expect(kinds(EVERYTHING)).toEqual([
      "heading", "paragraph", "heading", "bulletList", "orderedList", "blockquote", "callout", "horizontalRule", "table", "codeBlock", "picture", "video", "button",
    ]);
    expect(anew(EVERYTHING)).toBe(EVERYTHING);
  });

  it("keeps the parts that nobody has changed letter by letter", () => {
    const source = "Setext\n===\n\n*  със звезда\n*  и разстояние\n\n__друг знак__\n\n\n\nкрай";
    const doc = text.read(source);
    expect(text.text(doc)).toBe("Setext\n===\n\n*  със звезда\n*  и разстояние\n\n__друг знак__\n\nкрай");
    const last = schema.node("paragraph", null, [schema.text("нов край")]);
    expect(text.text(doc.copy(doc.content.replaceChild(doc.childCount - 1, last)))).toMatch(/^Setext\n===[\s\S]+__друг знак__\n\nнов край$/);
  });

  it("holds HTML it does not know as one piece", () => {
    const frame = '<div style="display:flex">\n\n<iframe src="https://www.instagram.com/reel/abc/embed/"></iframe>\n\n</div>';
    const doc = text.read(`Преди\n\n${frame}\n\nСлед`);
    expect(doc.content.content.map(({ type }) => type.name)).toEqual(["paragraph", "raw", "paragraph"]);
    expect(doc.child(1).attrs.source).toBe(frame);
    expect(text.text(doc, true)).toBe(`Преди\n\n${frame}\n\nСлед`);
    expect(kinds("<div>\n\nбез край")).toEqual(["raw", "paragraph"]);
    expect(anew("Дума <span style=\"color:red\">червена</span> дума")).toBe("Дума <span style=\"color:red\">червена</span> дума");
    expect(anew("[1]: https://a.bg\n\nТекст")).toBe("[1]: https://a.bg\n\nТекст");
  });

  it("does not turn ordinary words into signs", () => {
    for (const words of ["5*3 и a_b, _така_", "<b>не е код</b>", "Рок & рол &amp;", "8. клас", "- не е списък", "# не е заглавие", "[скоби](нищо)", "1 < 2", "~20 души"]) {
      const doc = schema.node("doc", null, [schema.node("paragraph", null, [schema.text(words)])]);
      const again = text.read(text.text(doc));
      expect(again.textContent, words).toBe(words);
      expect(again.childCount === 1 && again.firstChild?.type.name, words).toBe("paragraph");
    }
  });

  it("reads <strong> and <br> as signs and keeps two lists apart", () => {
    expect(anew("<strong>Важно</strong> нещо<br>\nдруг ред")).toBe("**Важно** нещо  \nдруг ред");
    const item = (words: string) => schema.node("bulletList", null, [schema.node("listItem", null, [schema.node("paragraph", null, [schema.text(words)])])]);
    const written = text.text(schema.node("doc", null, [item("едно"), item("друг списък")]));
    expect(written).toBe("- едно\n\n* друг списък");
    expect(kinds(written)).toEqual(["bulletList", "bulletList"]);
  });

  it("knows a video, a button and a box only by their sign", () => {
    expect(kinds("[Клип](https://youtu.be/dQw4w9WgXcQ)")).toEqual(["paragraph"]);
    expect(kinds("[Клип](https://example.com \"видео\")")).toEqual(["paragraph"]);
    expect(kinds("Виж [тук](/news \"бутон\")")).toEqual(["paragraph"]);
    expect(kinds("> [!WARNING]\n> нещо")).toEqual(["blockquote"]);
    expect(anew("> [!IMPORTANT]\n> - едно\n> - две")).toBe("> [!IMPORTANT]\n>\n> - едно\n> - две");
  });
});
