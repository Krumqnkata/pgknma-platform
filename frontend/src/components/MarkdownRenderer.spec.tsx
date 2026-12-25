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
      '<blockquote class="instagram-media" data-instgrm-permalink="https://www.instagram.com/reel/DhPd12dydy6/">Виж</blockquote>',
    ].join("\n\n")} />);

    const frame = container.querySelector("iframe");
    expect(frame).toHaveAttribute("title", "Публикация от Facebook");
    expect(frame?.getAttribute("sandbox")).not.toContain("allow-top-navigation");
    expect(container.querySelector("img")).not.toHaveAttribute("onerror");
    expect(screen.getByText("Влезте отново")).not.toHaveAttribute("style");
    expect(container.querySelector("form, input")).toBeNull();
    expect(screen.getByRole("button", { name: "Покажи видеото от Instagram" })).toBeVisible();
  });

  it("shows what the text editor puts between the paragraphs", async () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={[
      '[Концерт](https://youtu.be/dQw4w9WgXcQ "видео")', '[Клип](https://www.instagram.com/reel/DhPd12dydy6/ "видео")', '[Запиши се](/contact "бутон")', "> [!DEADLINE]\n> До **5 юли**", '![Отбор](/files/a.webp "Отборът")', "> Обикновен цитат",
    ].join("\n\n")} /></MemoryRouter>);
    expect(container.querySelector("iframe")?.getAttribute("src")).toBe("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0");
    expect(container.querySelectorAll("iframe")).toHaveLength(1); // Instagram waits to be asked for
    await userEvent.click(screen.getByRole("button", { name: "Покажи видеото от Instagram" }));
    expect(container.querySelectorAll("iframe")[1].getAttribute("src")).toBe("https://www.instagram.com/reel/DhPd12dydy6/embed/");
    expect(screen.getByRole("link", { name: "Запиши се" }).getAttribute("href")).toBe("/contact");
    expect(container.querySelector("aside")?.textContent).toBe("Срок\nДо 5 юли\n");
    expect(container.querySelector("figcaption:last-of-type")).toBeTruthy();
    expect(screen.getByText("Отборът").tagName).toBe("FIGCAPTION");
    expect(container.querySelector("blockquote")?.textContent).toContain("Обикновен цитат");
  });

  it("does not let a text pretend to be one of them", () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={'<linked-video url="javascript:alert(1)"></linked-video>\n\n[а](javascript:alert(1) "бутон")\n\n[б](javascript:alert(1) "видео")'} /></MemoryRouter>);
    expect(container.innerHTML).not.toContain("javascript:");
  });
});
