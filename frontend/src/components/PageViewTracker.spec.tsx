import { act, render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useNavigate, type NavigateFunction } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import PageViewTracker from "./PageViewTracker";
import { PostVideos } from "@/components/news/PostVideos";
import { siteFetch } from "@/lib/api_auth";
import { readPercent } from "@/lib/visit-stats";

vi.mock("@/lib/api_auth", async (original) => ({ ...await original<object>(), siteFetch: vi.fn() }));

const sent = () => vi.mocked(siteFetch).mock.calls.map(([url, init]) => ({
  url: String(url).replace(/^.*\/api\/analytics\//, ""),
  body: JSON.parse(String(init?.body)) as Record<string, unknown>,
  headers: init?.headers as Record<string, string>,
}));

let navigate: NavigateFunction;
const Navigator = () => { navigate = useNavigate(); return null; };
const open = (path: string) => render(
  <QueryClientProvider client={new QueryClient()}>
    <MemoryRouter initialEntries={[path]}><PageViewTracker /><Navigator /></MemoryRouter>
  </QueryClientProvider>,
);
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

describe("PageViewTracker", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.mocked(siteFetch).mockReset();
    vi.mocked(siteFetch).mockImplementation(async () => new Response(JSON.stringify({ token: "7:a:b" }), { status: 201 }));
    localStorage.setItem("accessToken", "secret-token");
    sessionStorage.setItem("pgknma-visit", "https://l.instagram.com/"); // written by index.html
  });
  afterEach(() => {
    vi.useRealTimers();
    localStorage.clear();
    sessionStorage.clear();
    document.body.innerHTML = "";
  });

  it("counts a page without the account, then its time when the visitor goes on", async () => {
    open("/news");
    await pass(5_000);
    expect(sent()).toHaveLength(1);
    expect(sent()[0]).toMatchObject({ url: "page-view/", body: { path: "/news", entry: true, referrer: "https://l.instagram.com/", campaign: "" } });
    expect(JSON.stringify(sent()[0].headers)).not.toContain("secret-token");

    act(() => navigate("/post/4"));
    await pass(2_000);
    expect(sent()[1]).toMatchObject({ url: "progress/", body: { token: "7:a:b", seconds: 5, read_percent: null } });
    // Only the first page of a visit says where the visitor came from.
    expect(sent()[2].body).toEqual({ path: "/post/4", entry: false, previous: "/news" });
  });

  it("does not count a page that is passed quickly, nor the time when nobody is there", async () => {
    open("/news");
    await pass(300);
    act(() => navigate("/events"));
    await pass(10 * 60_000);
    act(() => navigate("/"));
    const progress = sent().filter(({ url }) => url === "progress/");
    expect(sent().filter(({ body }) => body.path === "/news")).toHaveLength(0);
    expect(progress).toHaveLength(1);
    expect(Number(progress[0].body.seconds)).toBeLessThanOrEqual(61);
  });

  it("does not start a new visit when the page is refreshed", async () => {
    sessionStorage.clear(); // index.html writes nothing after a refresh
    open("/news");
    await pass(1_000);
    expect(sent()[0].body).toEqual({ path: "/news", entry: false });
  });

  it("stays quiet when the counting fails", async () => {
    vi.mocked(siteFetch).mockRejectedValue(new Error("offline"));
    const { container } = open("/news");
    await pass(3_000);
    act(() => navigate("/"));
    await pass(1_000);
    expect(container).toBeEmptyDOMElement();
    // The start of the visit is not lost with the connection.
    expect(sent().slice(-1)[0].body).toMatchObject({ path: "/", entry: true, referrer: "https://l.instagram.com/" });
  });

  it("tells whether a form was started and finished, but not what was typed", async () => {
    document.body.innerHTML = "<main><textarea></textarea></main><input type='search'>";
    open("/contact");
    await pass(2_000);
    act(() => { document.querySelector("input")!.dispatchEvent(new Event("input", { bubbles: true })); });
    act(() => navigate("/news"));
    expect(sent()[1].body).toMatchObject({ stage: 0 });
    act(() => navigate("/contact"));
    await pass(2_000);
    act(() => {
      const text = document.querySelector("textarea")!;
      text.value = "тайна";
      text.dispatchEvent(new Event("input", { bubbles: true }));
      window.dispatchEvent(new CustomEvent("api:posted", { detail: "/api/analytics/action/" }));
    });
    act(() => navigate("/news"));
    expect(sent().slice(-1)[0].body).toMatchObject({ stage: 1 });
    act(() => navigate("/contact"));
    await pass(2_000);
    act(() => { window.dispatchEvent(new CustomEvent("api:posted", { detail: "/api/contact/" })); });
    act(() => navigate("/news"));
    expect(sent().slice(-1)[0].body).toMatchObject({ stage: 2 });
    expect(JSON.stringify(sent())).not.toContain("тайна");
  });

  it("reports a broken picture of the site once, and nothing from elsewhere", async () => {
    open("/news");
    document.body.insertAdjacentHTML("beforeend", `<img id="ours" src="${window.location.origin}/files/a.jpg?w=2"><img id="other" src="https://example.com/b.jpg">`);
    for (const id of ["ours", "ours", "other"]) document.getElementById(id)!.dispatchEvent(new Event("error"));
    expect(sent()).toEqual([expect.objectContaining({ url: "action/", body: { kind: "broken", detail: "/files/a.jpg" } })]);
  });

  it("measures how far the text was read", () => {
    expect(readPercent()).toBeNull();
    document.body.innerHTML = "<div data-reading></div>";
    const text = document.querySelector("[data-reading]")!;
    const at = (top: number, height: number) => {
      vi.spyOn(text, "getBoundingClientRect").mockReturnValue({ top, height } as DOMRect);
      return readPercent();
    };
    expect([at(window.innerHeight, 1000), at(window.innerHeight - 500, 1000), at(-5000, 1000)]).toEqual([0, 50, 100]);
  });

  it("counts a started video once and how much of it was watched", () => {
    const { container, unmount } = render(
      <PostVideos postId={9} postTitle="Концерт" videos={[{ id: 1, title: "", video_url: "/a.mp4", poster_url: null, duration: 60, width: 16, height: 9 }]} />,
    );
    const player = document.createElement("video");
    Object.defineProperties(player, { duration: { value: 60 }, currentTime: { value: 45 } });
    container.querySelector("figure > div")!.append(player);
    ["play", "timeupdate", "play"].forEach((name) => player.dispatchEvent(new Event(name)));
    expect(sent().map(({ body }) => body)).toEqual([{ kind: "video", post: 9 }]);
    unmount();
    expect(sent()[1].body).toEqual({ kind: "video_end", post: 9, value: 75 });
  });
});
