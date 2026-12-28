import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import HeroVideo from "./HeroVideo";

vi.mock("@/hooks/use-accessibility", () => ({ useAccessibility: () => ({ reduceMotion: false }) }));

describe("HeroVideo", () => {
  beforeEach(() => {
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  });
  afterEach(() => vi.restoreAllMocks());

  it("shows the picture until the video plays", () => {
    const { container } = render(<HeroVideo />);
    expect(container.querySelector("video")).toHaveAttribute("poster", "/home-loop.webp");
  });

  it("puts a picture in the place of a video that does not load", () => {
    const { container } = render(<HeroVideo />);
    fireEvent.error(container.querySelector("video")!);
    expect(container.querySelector("video")).toBeNull();
    expect(screen.getByRole("presentation")).toHaveAttribute("src", "/home-loop.webp");
  });
});
