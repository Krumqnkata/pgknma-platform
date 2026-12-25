import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SiteText } from "@/components/pencil/SiteText";
import { SiteContentProvider } from "@/contexts/SiteContentContext";
import { getSiteContent } from "@/lib/api";
import { DEFAULT_CONTENT } from "@/lib/site-content";
import { renderWithProviders } from "@/test/render";

const status = vi.hoisted(() => ({ settings: {} as { content_version?: string } }));
vi.mock("@/hooks/use-settings", () => ({ useSettings: () => status }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), getSiteContent: vi.fn() }));

const inPage = (version: string, address: string) => {
  const script = document.createElement("script");
  script.type = "application/json";
  script.id = "site-content";
  script.textContent = JSON.stringify({ version, changes: { contact: { address } } });
  document.head.append(script);
};
const show = () => renderWithProviders(<SiteContentProvider><p><SiteText doc="contact" at="address" /></p></SiteContentProvider>);

describe("the texts from the admin", () => {
  beforeEach(() => { localStorage.clear(); status.settings = {}; });
  afterEach(() => document.getElementById("site-content")?.remove());

  it("shows the first texts when nothing is changed", () => {
    show();
    expect(screen.getByText(DEFAULT_CONTENT.contact.address)).toBeInTheDocument();
    expect(getSiteContent).not.toHaveBeenCalled();
  });

  it("has the changed text at once, from the page itself", () => {
    inPage("5.000", "Нов адрес");
    status.settings = { content_version: "5.000" };
    show();
    expect(screen.getByText("Нов адрес")).toBeInTheDocument();
    expect(getSiteContent).not.toHaveBeenCalled();
  });

  it("takes the texts when the site says that they are changed", async () => {
    inPage("5.000", "Нов адрес");
    status.settings = { content_version: "6.000" };
    vi.mocked(getSiteContent).mockResolvedValue({ version: "6.000", changes: { contact: { address: "Още по-нов" } } });
    show();
    expect(await screen.findByText("Още по-нов")).toBeInTheDocument();
  });

  it("does not go back to an older saved page", () => {
    localStorage.setItem("pgknma-site-content-v1", JSON.stringify({ version: "9.000", changes: { contact: { address: "Най-нов" } } }));
    inPage("5.000", "Стар");
    show();
    expect(screen.getByText("Най-нов")).toBeInTheDocument();
  });
});
