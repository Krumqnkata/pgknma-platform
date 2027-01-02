import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import MarkdownRenderer from "@/components/MarkdownRenderer";
import { clearConsentCookie, writeConsentCookie } from "@/lib/cookie-consent";

describe("MarkdownRenderer", () => {
  beforeEach(() => writeConsentCookie({ status: "ACCEPTED", policyVersion: "2027-01-02", recorded: true }));
  afterEach(() => clearConsentCookie());

  it("loads nothing from another site before the visitor agrees or asks for it", async () => {
    clearConsentCookie();
    const { container } = render(<MarkdownRenderer content={[
      '<iframe src="https://www.youtube.com/embed/x"></iframe>',
      '[Концерт](https://youtu.be/dQw4w9WgXcQ "видео")',
    ].join("\n\n")} />);
    expect(container.querySelector("iframe")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Покажете: Видео от YouTube" }));
    expect(container.querySelectorAll("iframe")).toHaveLength(1); // only the one that was asked for
  });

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
    expect(screen.getByTitle("Видео от Instagram")).toBeVisible();
  });

  it("shows what the text editor puts between the paragraphs", async () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={[
      '[Концерт](https://youtu.be/dQw4w9WgXcQ "видео")', '[Клип](https://www.instagram.com/reel/DhPd12dydy6/ "видео")', '[Запишете се](/contact "бутон")', "> [!DEADLINE]\n> До **5 юли**", '![Отбор](/files/a.webp "Отборът")', "> Обикновен цитат",
    ].join("\n\n")} /></MemoryRouter>);
    expect(container.querySelector("iframe")?.getAttribute("src")).toBe("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0");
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

    expect(container.querySelector("math, animate, set, custom-thing")).toBeNull();
    expect(container.querySelector("svg a")).not.toHaveAttribute("href"); // the drawing stays, its link leads nowhere
    expect(container.innerHTML).not.toMatch(/javascript:|data:|onclick|onmouseover/i);
    for (const text of ["с табулация", "с главни", "данни"]) expect(screen.getByText(text)).not.toHaveAttribute("href");
    expect(screen.getByText("непознато").tagName).toBe("P"); // what was inside stays, as text
  });

  it("shows a drawing with its picture, links and animations, like the cake of the first year", () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={[
      '<figure><svg viewBox="0 0 100 100" style="display:block;width:100%;overflow:visible" aria-label="Торта">',
      '<image href="/files/library/a/cake.webp" width="60" height="90"/>',
      '<g aria-hidden="true" fill="currentColor" font-size="16"><path d="M0 0H10" stroke="currentColor" stroke-opacity=".3"/><text x="11" y="5">януари</text></g>',
      '<a href="/post/7" tabindex="-1" class="opacity-0 hover:opacity-100 fixed inset-0 z-50"><title>Първа публикация</title><path d="M1 1h2v2z"/></a>',
      '<g id="plam" class="cursor-pointer" transform="translate(5 5)"><circle cx="1" cy="1" r="2" class="animate-pulse motion-reduce:animate-none"/></g>',
      '<g opacity="0"><animate attributeName="opacity" values="0;1;0" keyTimes="0;.5;1" dur="9s" begin="plam.click" restart="whenNotActive"/>',
      '<animateTransform attributeName="transform" type="scale" values=".1;1" dur="9s" begin="plam.click"/></g>',
      '</svg><figcaption>Свещичката</figcaption></figure>',
    ].join("")} /></MemoryRouter>);

    const svg = container.querySelector("svg");
    expect(svg).toHaveAttribute("viewBox", "0 0 100 100");
    expect(svg?.getAttribute("style")).toContain("width: 100%");
    expect(svg?.getAttribute("style")).not.toContain("overflow"); // it stays inside its box
    expect(container.querySelector("image")).toHaveAttribute("href", "/files/library/a/cake.webp");
    expect(container.querySelector("path")).toHaveAttribute("stroke-opacity", "0.3");
    expect(screen.getByText("януари").tagName).toBe("text");
    const link = container.querySelector("svg a");
    expect(link).toHaveAttribute("href", "/post/7");
    expect(link).toHaveAttribute("tabindex", "-1");
    expect(link?.getAttribute("class")).toBe("opacity-0 hover:opacity-100"); // not over the whole page
    expect(link?.querySelector("title")?.textContent).toBe("Първа публикация");
    expect(container.querySelector("circle")?.getAttribute("class")).toBe("animate-pulse motion-reduce:animate-none");
    // The flame starts the animations; its id gets the prefix, and so does what points at it.
    expect(container.querySelector("g.cursor-pointer")).toHaveAttribute("id", "user_content_plam");
    expect(container.querySelector("animate")).toHaveAttribute("begin", "user_content_plam.click");
    expect(container.querySelector("animateTransform")).toHaveAttribute("type", "scale");
  });

  it("leaves out of a drawing what could run, reach out or cover the page", () => {
    const { container } = render(<MemoryRouter><MarkdownRenderer content={[
      '<svg onload="alert(1)"><script>alert(2)</script><style>a{}</style><foreignObject><div>вътре</div></foreignObject><rect width="1" height="1"/></svg>',
      '<svg><use href="https://example.com/x.svg#a"/><use href="#a"/><image href="data:image/svg+xml,x"/></svg>',
      '<svg><rect fill="url(https://example.com/p.svg#p)" stroke="url(#g)" overflow="visible"/><animate attributeName="fill" values="url(https://example.com/x)"/></svg>',
    ].join("\n\n")} /></MemoryRouter>);

    expect(container.querySelector("script, style, foreignObject, animate")).toBeNull();
    expect(screen.queryByText("вътре")).toBeNull();
    expect(container.innerHTML).not.toMatch(/onload|example\.com|data:/);
    const [outside, inside] = Array.from(container.querySelectorAll("use"));
    expect(outside).not.toHaveAttribute("href");
    expect(inside).toHaveAttribute("href", "#user_content_a");
    expect(container.querySelector("image")).not.toHaveAttribute("href");
    const painted = container.querySelectorAll("rect")[1];
    expect(painted).not.toHaveAttribute("fill");
    expect(painted).toHaveAttribute("stroke", "url(#user_content_g)");
    expect(painted).not.toHaveAttribute("overflow");
  });

  it("keeps the links that lead somewhere and opens the outside ones in a new tab", () => {
    render(<MemoryRouter><MarkdownRenderer content={[
      '<a href="mailto:info@example.com">поща</a> <a href="tel:+359000">телефон</a> <a href="/news">новини</a> <a href="#край">долу</a>',
      '<a href="https://example.com" target="_top">навън</a>',
    ].join("\n\n")} /></MemoryRouter>);

    expect(screen.getByText("поща")).toHaveAttribute("href", "mailto:info@example.com");
    expect(screen.getByText("телефон")).toHaveAttribute("href", "tel:+359000");
    expect(screen.getByText("новини")).toHaveAttribute("href", "/news");
    expect(screen.getByText("долу")).toHaveAttribute("href", "#user_content_край");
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
    expect(red).toHaveAttribute("id", "user_content_root"); // not the name of the page's own root
    expect(red.getAttribute("style")).not.toMatch(/top|transform/);
    expect(red.style.color).toBe("red");
    const frame = container.querySelector("iframe");
    expect(frame?.style.position).toBe("absolute");
    expect(frame?.parentElement?.style.position).toBe("relative");
    expect(container.firstElementChild).toHaveClass("relative", "isolate"); // whatever is placed stays inside the text
  });

  it("lets a link in one text lead to an anchor in another, and keeps the footnotes", () => {
    const { container } = render(<MemoryRouter>
      <MarkdownRenderer content={'Пожела ли си нещо? <a href="#pozhelanie">Напишете го</a> или [тук](#pozhelanie).'} />
      <MarkdownRenderer content={'<p id="pozhelanie">Пожелания</p>\n\nС бележка[^1].\n\n[^1]: Бележката.'} />
    </MemoryRouter>);

    expect(screen.getByText("Напишете го")).toHaveAttribute("href", "#user_content_pozhelanie");
    expect(screen.getByText("тук")).toHaveAttribute("href", "#user_content_pozhelanie");
    expect(container.querySelector("#user_content_pozhelanie")?.textContent).toBe("Пожелания");
    expect(container.querySelector('a[data-footnote-ref]')?.getAttribute("href")).toBe("#user-content-fn-1");
    expect(container.querySelector("#user-content-fn-1")).toBeTruthy();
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
