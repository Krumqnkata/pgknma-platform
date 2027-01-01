import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import SearchDialog from "@/components/SearchDialog";
import { globalSearch, type GlobalSearchResult } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/hooks/use-settings", () => ({ useSettings: () => ({ settings: {} }) }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), globalSearch: vi.fn() }));
const navigate = vi.hoisted(() => vi.fn());
vi.mock("react-router-dom", async (importOriginal) => ({ ...await importOriginal<typeof import("react-router-dom")>(), useNavigate: () => navigate }));

const result = (kind: GlobalSearchResult["kind"], title: string, url: string): GlobalSearchResult => ({ kind, id: url.length, title, description: "", url, image_url: "", meta: "" });

describe("the window of the search", () => {
  beforeAll(() => { Element.prototype.scrollIntoView = vi.fn(); });
  beforeEach(() => { vi.mocked(globalSearch).mockReset(); });

  it("shows a page once, when the server has found it as well", async () => {
    vi.mocked(globalSearch).mockResolvedValue({ query: "контакти", exact: true, results: [result("page", "Контакти", "/contact")] });
    renderWithProviders(<SearchDialog open onOpenChange={vi.fn()} />);
    const quick = within(screen.getByRole("dialog"));
    expect(quick.getAllByRole("option").length).toBeGreaterThan(5); // all the pages, before anything is written
    await userEvent.type(screen.getByRole("combobox"), "контакт");
    await screen.findByText("Намерено съдържание");
    await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(1));
  });

  it("opens the first result with Enter, not a page that matched while typing", async () => {
    vi.mocked(globalSearch).mockResolvedValue({ query: "игри", exact: true, results: [result("post", "Игри на роботите в час", "/post/8")] });
    renderWithProviders(<SearchDialog open onOpenChange={vi.fn()} />);
    await userEvent.type(screen.getByRole("combobox"), "игри");
    await screen.findByText("Намерено съдържание");
    await waitFor(() => expect(screen.getByRole("option", { name: /Игри на роботите/ })).toHaveAttribute("aria-selected", "true"));
    await userEvent.keyboard("{Enter}");
    expect(navigate).toHaveBeenCalledWith("/post/8");
  });

  it("says when this is only the nearest, and names a question", async () => {
    vi.mocked(globalSearch).mockResolvedValue({ query: "забравена парола", exact: false, results: [result("question", "Забравих си паролата. Какво да направя?", "/faq#faq-05")] });
    renderWithProviders(<SearchDialog open onOpenChange={vi.fn()} />);
    await userEvent.type(screen.getByRole("combobox"), "забравена парола");
    expect(await screen.findByText("Най-близкото, което намерихме")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Забравих си паролата/ })).toHaveTextContent("Въпрос");
  });
});
