import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import MarkdownRenderer from "@/components/MarkdownRenderer";

describe("MarkdownRenderer", () => {
  it("shows a frame from YouTube but runs nothing that is written in the text", () => {
    const { container } = render(<MarkdownRenderer content={[
      '<iframe src="https://www.youtube.com/embed/x" title="Видео"></iframe>',
      '<iframe srcdoc="<script>alert(1)</script>" title="Лошо"></iframe>',
      "<script>alert(2)</script>",
      '<a href="javascript:alert(3)">тук</a>',
    ].join("\n\n")} />);

    expect(container.querySelector('iframe[title="Видео"]')).toHaveAttribute("src", "https://www.youtube.com/embed/x");
    expect(container.querySelector('iframe[title="Лошо"]')).toBeNull(); // nothing is left of it without srcdoc
    expect(container.querySelector("script")).toBeNull();
    expect(container.innerHTML).not.toContain("javascript:");
  });

  it("keeps the frames that the posts have and leaves out what could act instead of the reader", () => {
    const { container } = render(<MarkdownRenderer content={[
      '<iframe src="https://www.facebook.com/plugins/post.php?href=x" width="500"></iframe>',
      '<img src="x" onerror="alert(1)" alt="снимка">',
      '<div style="position:fixed;inset:0">Влезте отново</div>',
      '<form action="https://bad.example"><input name="password"></form>',
      '<blockquote class="instagram-media" data-instgrm-permalink="https://www.instagram.com/reel/DhPd12dydy6/">Вижте</blockquote>',
    ].join("\n\n")} />);

    const frame = container.querySelector("iframe");
    expect(frame).toHaveAttribute("title", "Публикация от Facebook");
    expect(frame?.getAttribute("sandbox")).not.toContain("allow-top-navigation");
    expect(container.querySelector("img")).not.toHaveAttribute("onerror");
    expect(screen.getByText("Влезте отново")).not.toHaveAttribute("style");
    expect(container.querySelector("form, input")).toBeNull();
    expect(screen.getByRole("button", { name: "Покажете видеото от Instagram" })).toBeVisible();
  });

  it("shows what the text editor puts between the paragraphs", async () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={[
      '[Концерт](https://youtu.be/dQw4w9WgXcQ "видео")', '[Клип](https://www.instagram.com/reel/DhPd12dydy6/ "видео")', '[Запишете се](/contact "бутон")', "> [!DEADLINE]\n> До **5 юли**", '![Отбор](/files/a.webp "Отборът")', "> Обикновен цитат",
    ].join("\n\n")} /></MemoryRouter>);
    expect(container.querySelector("iframe")?.getAttribute("src")).toBe("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0");
    expect(container.querySelectorAll("iframe")).toHaveLength(1); // Instagram waits to be asked for
    await userEvent.click(screen.getByRole("button", { name: "Покажете видеото от Instagram" }));
    expect(container.querySelectorAll("iframe")[1].getAttribute("src")).toBe("https://www.instagram.com/reel/DhPd12dydy6/embed/");
    expect(screen.getByRole("link", { name: "Запишете се" }).getAttribute("href")).toBe("/contact");
    expect(container.querySelector("aside")?.textContent).toBe("Срок\nДо 5 юли\n");
    expect(container.querySelector("figcaption:last-of-type")).toBeTruthy();
    expect(screen.getByText("Отборът").tagName).toBe("FIGCAPTION");
    expect(container.querySelector("blockquote")?.textContent).toContain("Обикновен цитат");
  });

  it("leaves out code hidden in drawings, formulas and addresses", () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={[
      '<svg><a xlink:href="javascript:alert(1)"><rect width="100" height="100"/></a></svg>',
      '<svg><a><animate attributeName="href" values="javascript:alert(2)"/><text y="20">натиснете</text></a></svg>',
      '<svg><set attributeName="onmouseover" to="alert(3)"/></svg>',
      '<math><mtext><a href="javascript:alert(4)">формула</a></mtext></math>',
      '<a href="java&#x09;script:alert(5)">с табулация</a>',
      '<a href=" JAVASCRIPT:alert(6)">с главни</a>',
      '<a href="data:text/html,<script>alert(7)</script>">данни</a>',
      '<img src="data:image/svg+xml,<svg onload=alert(8)>" alt="картинка">',
      '<custom-thing onclick="alert(9)">непознато</custom-thing>',
    ].join("\n\n")} /></MemoryRouter>);

    expect(container.querySelector("svg, math, animate, set, custom-thing")).toBeNull();
    expect(container.innerHTML).not.toMatch(/javascript:|data:|onclick/i);
    for (const text of ["с табулация", "с главни", "данни"]) expect(screen.getByText(text)).not.toHaveAttribute("href");
    expect(screen.getByText("непознато").tagName).toBe("P"); // what was inside stays, as text
  });

  it("keeps the links that lead somewhere and opens the outside ones in a new tab", () => {
    render(<MemoryRouter><MarkdownRenderer content={[
      '<a href="mailto:info@example.com">поща</a> <a href="tel:+359000">телефон</a> <a href="/news">новини</a> <a href="#край">долу</a>',
      '<a href="https://example.com" target="_top">навън</a>',
    ].join("\n\n")} /></MemoryRouter>);

    expect(screen.getByText("поща")).toHaveAttribute("href", "mailto:info@example.com");
    expect(screen.getByText("телефон")).toHaveAttribute("href", "tel:+359000");
    expect(screen.getByText("новини")).toHaveAttribute("href", "/news");
    expect(screen.getByText("долу")).toHaveAttribute("href", "#край");
    expect(screen.getByText("навън")).toHaveAttribute("target", "_blank");
    expect(screen.getByText("навън")).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("does not let a text cover the page, but keeps the video boxes that the posts have", () => {
    const { container } = render(<MarkdownRenderer content={[
      '<div style="position:absolute;inset:0;z-index:9999;background:white">Влезте отново</div>',
      '<div class="fixed inset-0 z-50">Прозорец</div>',
      '<p id="root" style="color: red; position: relative; top: -500px; transform: translateY(-500px)">Червено</p>',
      '<div style="position: relative; width: 100%; aspect-ratio: 16 / 9;"><iframe src="https://www.youtube.com/embed/x" title="Видео" style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; border: 0;"></iframe></div>',
    ].join("\n\n")} />);

    const cover = screen.getByText("Влезте отново");
    expect(cover.getAttribute("style")).not.toMatch(/position|inset|z-index/);
    expect(cover.style.background).toContain("white");
    expect(screen.getByText("Прозорец")).not.toHaveAttribute("class");
    const red = screen.getByText("Червено");
    expect(red).not.toHaveAttribute("id");
    expect(red.getAttribute("style")).not.toMatch(/top|transform/);
    expect(red.style.color).toBe("red");
    const frame = container.querySelector("iframe");
    expect(frame?.style.position).toBe("absolute");
    expect(frame?.parentElement?.style.position).toBe("relative");
    expect(container.firstElementChild).toHaveClass("relative", "isolate"); // whatever is placed stays inside the text
  });

  it("keeps the language of a code block, so that it is coloured", () => {
    const { container } = render(<MarkdownRenderer content={"```python\nprint(1)\n```"} />);
    expect(container.querySelector("code.language-python.hljs")).toBeTruthy();
  });

  it("does not let a text pretend to be one of them", () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={'<linked-video url="javascript:alert(1)"></linked-video>\n\n[а](javascript:alert(1) "бутон")\n\n[б](javascript:alert(1) "видео")'} /></MemoryRouter>);
    expect(container.innerHTML).not.toContain("javascript:");
  });
});
