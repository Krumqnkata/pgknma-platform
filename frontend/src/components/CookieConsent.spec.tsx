import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import CookieConsent from "./CookieConsent";
import { openCookieWindow, readConsentCookie, writeConsentCookie } from "@/lib/cookie-consent";
import { getLatestPrivacyPolicyVersion, recordConsent } from "@/lib/api";

vi.mock("@/lib/api", () => ({
  getLatestPrivacyPolicyVersion: vi.fn(),
  recordConsent: vi.fn(),
}));

const renderBanner = async () => {
  render(<MemoryRouter><CookieConsent /></MemoryRouter>);
  return screen.findByRole("region", { name: "Бисквитки" });
};

const DETAILS = "За какво са бисквитките?";
const VERSION = "2026-09-23";
const noBanner = async () => {
  render(<MemoryRouter><CookieConsent /></MemoryRouter>);
  await waitFor(() => expect(getLatestPrivacyPolicyVersion).toHaveBeenCalled());
  await act(async () => undefined);
  expect(screen.queryByRole("region", { name: "Бисквитки" })).not.toBeInTheDocument();
};

describe("CookieConsent", () => {
  beforeEach(() => {
    vi.mocked(getLatestPrivacyPolicyVersion).mockReset();
    vi.mocked(getLatestPrivacyPolicyVersion).mockResolvedValue(VERSION);
    vi.mocked(recordConsent).mockReset();
    vi.mocked(recordConsent).mockResolvedValue({});
    document.cookie = "cookieConsent=; Max-Age=0; Path=/";
  });

  it("explains both choices when asked", async () => {
    const user = userEvent.setup();
    await renderBanner();
    const details = screen.getByRole("button", { name: DETAILS });
    expect(details).toHaveAttribute("aria-expanded", "false");
    await user.click(details);

    expect(screen.getByRole("heading", { name: "Само нужните" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Приемам всички" })).toBeInTheDocument();
    expect(screen.getByText(/Нямаме бисквитки за аналитика/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Политика за поверителност" })).toHaveAttribute("href", "/privacy-policy");

    await user.click(details);
    expect(screen.queryByRole("heading", { name: "Само нужните" })).not.toBeInTheDocument();
  });

  it("refusing looks the same as accepting", async () => {
    await renderBanner();
    expect(screen.getByRole("button", { name: "Само нужните" }).className).toBe(screen.getByRole("button", { name: "Приемам всички" }).className);
  });

  it.each([
    ["Само нужните", "REJECTED"],
    ["Приемам всички", "ACCEPTED"],
  ])("keeps the %s choice and records it as %s", async (name, status) => {
    const user = userEvent.setup();
    await renderBanner();
    await user.click(screen.getByRole("button", { name }));

    await waitFor(() => expect(readConsentCookie()).toEqual({ status, policyVersion: VERSION, recorded: true }));
    expect(recordConsent).toHaveBeenCalledWith({ consent_status: status, policy_version: VERSION });
    expect(screen.queryByRole("region", { name: "Бисквитки" })).not.toBeInTheDocument();
  });

  it("offers to try again when the policy could not be loaded and nothing is chosen yet", async () => {
    vi.mocked(getLatestPrivacyPolicyVersion).mockResolvedValue(null);
    await renderBanner();
    expect(screen.queryByRole("button", { name: DETAILS })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Опитайте отново" })).toBeInTheDocument();
  });

  it("does not ask again because of a bad connection", async () => {
    writeConsentCookie({ status: "REJECTED", policyVersion: VERSION, recorded: true });
    vi.mocked(getLatestPrivacyPolicyVersion).mockResolvedValue(null);
    await noBanner();
    expect(readConsentCookie()?.status).toBe("REJECTED");
  });

  it("sends a choice again when the server did not get it", async () => {
    writeConsentCookie({ status: "ACCEPTED", policyVersion: VERSION, recorded: false });
    await noBanner();
    expect(recordConsent).toHaveBeenCalledWith({ consent_status: "ACCEPTED", policy_version: VERSION });
    await waitFor(() => expect(readConsentCookie()?.recorded).toBe(true));
  });

  it("asks again for a new policy and for a choice from the old window", async () => {
    writeConsentCookie({ status: "ACCEPTED", policyVersion: "2026-01-01", recorded: true });
    await renderBanner();
    expect(readConsentCookie()).toBeNull();

    document.cookie = `cookieConsent=${encodeURIComponent(JSON.stringify({ status: "ACCEPTED", policyVersion: VERSION }))}; Path=/`;
    expect(readConsentCookie()).toBeNull(); // then „Приемам“ did not say that other sites may load
  });

  it("opens again from the footer, shows the choice and lets it be taken back", async () => {
    const user = userEvent.setup();
    writeConsentCookie({ status: "ACCEPTED", policyVersion: VERSION, recorded: true });
    await noBanner();
    act(() => openCookieWindow());
    const banner = screen.getByRole("region", { name: "Бисквитки" });
    expect(banner).toHaveTextContent("Сега: Приемам всички");
    await waitFor(() => expect(banner).toHaveFocus());
    await user.click(screen.getByRole("button", { name: "Само нужните" }));
    expect(readConsentCookie()?.status).toBe("REJECTED");
    expect(banner).not.toBeInTheDocument();
  });
});
