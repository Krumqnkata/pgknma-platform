import { render, screen } from "@testing-library/react";
import { axe } from "vitest-axe";
import { describe, expect, it, vi } from "vitest";

import { PostVideos } from "@/components/news/PostVideos";
import "@/components/news/VideoPlayer"; // loaded in advance, so the tests do not wait for it
import type { PostVideo } from "@/lib/api";

const video = (extra: Partial<PostVideo> = {}): PostVideo => ({
  id: 1, title: "", video_url: "/files/post-videos/1/a.mp4", poster_url: "/files/post-videos/1/a.jpg",
  duration: 65, width: 1280, height: 720, ...extra,
});

describe("PostVideos", () => {
  it("shows nothing for an article without videos", () => {
    const { container } = render(<PostVideos videos={[]} postTitle="Концерт" postId={7} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("does not download the video before it is played", async () => {
    const { container } = render(<PostVideos videos={[video({ title: "Хорът" })]} postTitle="Концерт" postId={7} />);
    const player = await screen.findByLabelText("Хорът");
    expect(player).toHaveAttribute("preload", "none");
    await vi.waitFor(() => expect(container.querySelector("img[src='/files/post-videos/1/a.jpg']")).not.toBeNull());
    expect(screen.getAllByRole("button", { name: "Пуснете" })[0]).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Видео" })).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);
  });

  it("fits an upright phone video to the screen", () => {
    const { container } = render(<PostVideos videos={[video({ width: 720, height: 1280 })]} postTitle="Концерт" postId={7} />);
    expect(container.querySelector("figure > div")).toHaveStyle({ aspectRatio: "0.5625" });
  });

  it("falls back to the browser's player when ours does not load", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    vi.resetModules();
    vi.doMock("@/components/news/VideoPlayer", () => { throw new Error("Failed to fetch"); });
    const { PostVideos: Fresh } = await import("@/components/news/PostVideos");
    render(<Fresh videos={[video({ title: "Хорът" })]} postTitle="Концерт" postId={7} />);
    const player = await screen.findByLabelText("Хорът");
    expect(player).toHaveAttribute("controls");
    expect(player).toHaveAttribute("src", "/files/post-videos/1/a.mp4");
    vi.doUnmock("@/components/news/VideoPlayer");
    vi.restoreAllMocks();
  });

  it("names videos without a title after the article", async () => {
    render(<PostVideos videos={[video(), video({ id: 2, poster_url: null })]} postTitle="Концерт" postId={7} />);
    expect(await screen.findByLabelText("Видео 2 към „Концерт“")).toHaveAttribute("preload", "metadata");
    expect(screen.getByRole("heading", { name: "Видеа" })).toBeInTheDocument();
  });
});
