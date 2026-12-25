import { describe, expect, it } from "vitest";

import { calloutKind, videoFrom } from "@/lib/video-links";

describe("videos from other sites", () => {
  it("opens YouTube without its cookies, from every kind of address", () => {
    for (const address of ["https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=x", "https://youtu.be/dQw4w9WgXcQ?si=abc", "https://m.youtube.com/live/dQw4w9WgXcQ", "https://www.youtube.com/embed/dQw4w9WgXcQ"]) {
      expect(videoFrom(address)?.embed, address).toBe("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0");
    }
    expect(videoFrom("https://youtu.be/dQw4w9WgXcQ?t=1m30s")?.embed).toContain("start=90");
    expect(videoFrom("https://youtube.com/shorts/dQw4w9WgXcQ")?.ratio).toBeGreaterThan(100);
  });

  it("knows the other three", () => {
    expect(videoFrom("https://www.instagram.com/pgknma/reel/DhPd12dydy6/?igsh=1")?.embed).toBe("https://www.instagram.com/reel/DhPd12dydy6/embed/");
    expect(videoFrom("https://www.facebook.com/reel/980033087780609")?.embed).toBe("https://www.facebook.com/plugins/video.php?href=https%3A%2F%2Fwww.facebook.com%2Freel%2F980033087780609&show_text=false");
    expect(videoFrom("https://www.facebook.com/pgknma/posts/123")?.embed).toContain("plugins/post.php");
    expect(videoFrom("https://www.tiktok.com/@pgknma/video/7300000000000000000")?.embed).toContain("/player/v1/7300000000000000000");
  });

  it("refuses everything else", () => {
    for (const address of ["", "нещо", "javascript:alert(1)", "https://example.com/watch?v=dQw4w9WgXcQ", "https://youtube.com.evil.example/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/@pgknma", "https://vm.tiktok.com/ZM1/", "https://www.instagram.com/pgknma/", "https://www.facebook.com/"]) {
      expect(videoFrom(address), address).toBeNull();
    }
  });

  it("knows three kinds of boxes", () => {
    expect([calloutKind("[!TIP] Съвет"), calloutKind("[!deadline]"), calloutKind("[!NOTE]"), calloutKind("Текст [!TIP]")]).toEqual(["tip", "deadline", null, null]);
  });
});
