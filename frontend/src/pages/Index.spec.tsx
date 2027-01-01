import { screen } from "@testing-library/react";
import { axe } from "vitest-axe";
import { describe, expect, it, vi } from "vitest";

import Index from "@/pages/Index";
import { renderWithProviders } from "@/test/render";

vi.mock("@/hooks/use-accessibility", () => ({
  useAccessibility: () => ({ reduceMotion: true }),
}));

const auth = vi.hoisted(() => ({ user: null as null | { id: number; username: string } }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => auth }));
vi.mock("@/hooks/use-settings", () => ({ useSettings: () => ({ settings: { enable_meme_of_the_week: true } }) }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  getPosts: vi.fn().mockResolvedValue([]),
  getEvents: vi.fn().mockResolvedValue([]),
  getMemeWinner: vi.fn().mockResolvedValue(null),
}));

describe("home landing page", () => {
  it("renders the latest news before the platform pitch", async () => {
    const { container } = renderWithProviders(<Index />);
    const sectionIds = [
      "home-hero",
      "home-news",
      "home-benefits",
      "home-final-cta",
    ];
    const sections = sectionIds.map((id) => container.querySelector(`#${id}`));

    sections.forEach((section) => expect(section).toBeInTheDocument());
    for (let index = 0; index < sections.length - 1; index += 1) {
      expect(
        sections[index]?.compareDocumentPosition(sections[index + 1] as Node)
        ?? 0,
      ).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    }

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Не просто следвайте училищния живот. Бъдете част от него.",
    );
    expect(screen.getByRole("link", { name: /вижте какво е новото/i })).toHaveAttribute(
      "href",
      "/news",
    );
    expect(screen.queryByText(/партньорства и признание/i)).not.toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 3 })).toHaveLength(3);
    expect(screen.getByRole("heading", { name: /последни новини/i })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /училищен календар/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /отворете последните новини/i })).toHaveAttribute(
      "href",
      "/news",
    );
  });

  it("greets a signed-in visitor by name instead of the portal tagline", () => {
    auth.user = { id: 3, username: "maria_10b" };
    try {
      renderWithProviders(<Index />);
      expect(screen.getByText("maria_10b")).toBeInTheDocument();
      expect(screen.getByText(/^(Добро утро|Добър ден|Добър вечер|Още будувате),/)).toBeInTheDocument();
      expect(screen.queryByText("Официалният дигитален портал на ПГКНМА")).not.toBeInTheDocument();
    } finally {
      auth.user = null;
    }
  });

  it("shows the portal tagline to guests", () => {
    renderWithProviders(<Index />);
    expect(screen.getByText("Официалният дигитален портал на ПГКНМА")).toBeInTheDocument();
  });

  it("has no automatically detectable accessibility violations", async () => {
    const { container } = renderWithProviders(<Index />);
    const results = await axe(container, {
      rules: {
        // jsdom cannot calculate the real theme-dependent colors.
        "color-contrast": { enabled: false },
      },
    });

    expect(results.violations).toEqual([]);
  });
});
