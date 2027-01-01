import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AccountCredentialSettings from "@/components/account/AccountCredentialSettings";
import { renderWithProviders } from "@/test/render";

const api = vi.hoisted(() => ({ changeUsername: vi.fn(), updateUserPassword: vi.fn() }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api")>()), ...api }));
const auth = vi.hoisted(() => ({ leave: vi.fn(), user: { id: 1, username: "ivan", has_password: true } }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => auth }));
vi.mock("@/hooks/use-credential-validation", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/hooks/use-credential-validation")>()),
  useUsernameValidation: () => ({ isValid: true, isChecking: false, errors: [] }),
  usePasswordValidation: () => ({ isValid: null, isChecking: false, errors: [] }),
}));

const send = () => {
  fireEvent.change(screen.getByLabelText("Ново потребителско име"), { target: { value: "ivan.novia" } });
  fireEvent.click(screen.getByRole("button", { name: "Сменете потребителското име" }));
};

describe("changing the username", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.changeUsername.mockResolvedValue({});
  });

  it("works for those who sign in with Google and have no password", async () => {
    auth.user.has_password = false;
    renderWithProviders(<AccountCredentialSettings />);
    expect(screen.queryByLabelText("Текуща парола")).toBeNull();
    send();
    await waitFor(() => expect(api.changeUsername).toHaveBeenCalled());
    expect(api.changeUsername.mock.calls[0][0]).toEqual({ current_password: "", new_username: "ivan.novia" });
  });

  it("asks the others for their password", async () => {
    auth.user.has_password = true;
    renderWithProviders(<AccountCredentialSettings />);
    send();
    expect(await screen.findByText(/Напишете сегашната си парола/)).toBeInTheDocument();
    expect(api.changeUsername).not.toHaveBeenCalled();
  });
});
