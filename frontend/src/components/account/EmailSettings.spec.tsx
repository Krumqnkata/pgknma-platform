import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AccountCredentialSettings from "@/components/account/AccountCredentialSettings";
import EmailSettings from "@/components/account/EmailSettings";
import { changeEmail, changeUsername, getEmailState, keepOldEmail, pressEmailLetter, updateUserPassword, type User } from "@/lib/api";
import EmailVerification from "@/pages/EmailVerification";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  changeEmail: vi.fn(), changeUsername: vi.fn(), getEmailState: vi.fn(), keepOldEmail: vi.fn(), pressEmailLetter: vi.fn(), updateUserPassword: vi.fn(),
}));
const auth = vi.hoisted(() => ({
  user: { id: 1, username: "ani", email: "ani@example.com", has_password: true } as { id: number; username: string; email: string; has_password: boolean } | null,
  updateUser: vi.fn(), renew: vi.fn(), leave: vi.fn(),
}));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => auth }));
vi.mock("@/hooks/use-credential-validation", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/hooks/use-credential-validation")>()),
  useUsernameValidation: () => ({ isValid: true, isChecking: false, errors: [] }), usePasswordValidation: (value: string) => ({ isValid: value.length > 3, isChecking: false, errors: [] }),
}));
vi.mock("@/components/auth/GoogleLoginButton", () => ({
  GoogleLoginButton: ({ onSuccess }: { onSuccess: (answer: { credential: string }) => void }) => <button type="button" onClick={() => onSuccess({ credential: "google-says-so" })}>Продължете с Google</button>,
}));

const state = { email: "ani@example.com", waits: "", until: null };

describe("the data for signing in", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    auth.user = { id: 1, username: "ani", email: "ani@example.com", has_password: true };
    vi.mocked(getEmailState).mockResolvedValue(state);
  });

  it("another e-mail waits for its letter and may be given up", async () => {
    vi.mocked(changeEmail).mockResolvedValue({ ...state, waits: "nov@example.com", until: "2026-12-28T10:00:00Z" });
    vi.mocked(keepOldEmail).mockResolvedValue(state);
    renderWithProviders(<EmailSettings />);
    await userEvent.type(await screen.findByLabelText("Нов имейл"), "nov@example");
    await userEvent.click(screen.getByRole("button", { name: "Пратете писмото" }));
    expect(screen.getByRole("alert")).toHaveTextContent("не прилича на имейл");
    await userEvent.type(screen.getByLabelText("Нов имейл"), ".com");
    await userEvent.type(screen.getByLabelText("Паролата ви"), "tayna");
    await userEvent.click(screen.getByRole("button", { name: "Пратете писмото" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Пратихме писмо на nov@example.com");
    expect(changeEmail).toHaveBeenCalledWith({ new_email: "nov@example.com", current_password: "tayna" });
    await userEvent.click(screen.getByRole("button", { name: "Оставям стария имейл" }));
    expect(await screen.findByLabelText("Нов имейл")).toHaveValue("");
  });

  it("who has no password shows with Google that it is them", async () => {
    auth.user!.has_password = false;
    vi.mocked(changeEmail).mockResolvedValue({ ...state, waits: "nov@example.com" });
    vi.mocked(updateUserPassword).mockResolvedValue({ status: "", access: "a", refresh: "r", user: { id: 1, username: "ani", has_password: true } as User });
    renderWithProviders(<><EmailSettings /><AccountCredentialSettings /></>);
    expect(screen.queryByRole("button", { name: "Продължете с Google" })).toBeNull(); // first the form is filled in
    await userEvent.type(await screen.findByLabelText("Нов имейл"), "nov@example.com");
    await userEvent.click(screen.getByRole("button", { name: "Продължете с Google" }));
    await waitFor(() => expect(changeEmail).toHaveBeenCalledWith({ new_email: "nov@example.com", google_credential: "google-says-so" }));
    await screen.findByRole("status");

    await userEvent.type(screen.getByLabelText("Нова парола"), "Tayna-77");
    await userEvent.type(screen.getByLabelText("Потвърдете новата парола"), "Tayna-77");
    await userEvent.click(screen.getByRole("button", { name: "Продължете с Google" }));
    await waitFor(() => expect(auth.renew).toHaveBeenCalledWith("a", "r", expect.objectContaining({ has_password: true })));
    expect(vi.mocked(updateUserPassword).mock.calls[0][0]).toEqual({ new_password: "Tayna-77", new_password_confirm: "Tayna-77", google_credential: "google-says-so" });
  });

  it("another name does not sign anybody out", async () => {
    vi.mocked(changeUsername).mockResolvedValue({ status: "", user: { id: 1, username: "aneta" } as User });
    renderWithProviders(<AccountCredentialSettings />);
    await userEvent.type(screen.getByLabelText("Ново потребителско име"), "aneta");
    await userEvent.type(screen.getAllByLabelText("Текуща парола")[0], "tayna");
    await userEvent.click(screen.getByRole("button", { name: "Сменете потребителското име" }));
    await waitFor(() => expect(auth.updateUser).toHaveBeenCalledWith({ id: 1, username: "aneta" }));
    expect(auth.leave).not.toHaveBeenCalled();
  });
});

describe("the page of the letters", () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it("changes the e-mail only after the button is pressed", async () => {
    vi.mocked(pressEmailLetter).mockResolvedValue("changed");
    renderWithProviders(<EmailVerification />, { route: "/verify-email#new=k-1_x" });
    expect(pressEmailLetter).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Да, това е моят имейл" }));
    expect(await screen.findByRole("heading", { name: "Имейлът е сменен" })).toBeInTheDocument();
    expect(pressEmailLetter).toHaveBeenCalledWith({ new: "k-1_x" });
  });

  it("brings the old one back and signs out here as well", async () => {
    vi.mocked(pressEmailLetter).mockResolvedValue("returned");
    renderWithProviders(<EmailVerification />, { route: "/verify-email#old=abc:def" });
    await userEvent.click(screen.getByRole("button", { name: "Върнете стария имейл" }));
    expect(await screen.findByText(/веднага сменете паролата си/)).toBeInTheDocument();
    expect(auth.leave).toHaveBeenCalledWith(true);
    expect(screen.getByRole("link", { name: "Вход в профила" })).toHaveAttribute("href", "/login");
  });

  it("says when the link is not for now, and stays the same after a registration", async () => {
    vi.mocked(pressEmailLetter).mockResolvedValue("invalid");
    const { unmount } = renderWithProviders(<EmailVerification />, { route: "/verify-email#new=x" });
    await userEvent.click(screen.getByRole("button", { name: "Да, това е моят имейл" }));
    expect(await screen.findByRole("heading", { name: "Връзката вече не важи" })).toBeInTheDocument();
    unmount();
    renderWithProviders(<EmailVerification />, { route: "/verify-email?status=verified" });
    expect(screen.getByRole("heading", { name: "Имейлът е потвърден" })).toBeInTheDocument();
  });
});
