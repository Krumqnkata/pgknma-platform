import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test/render";
import { LoginForm } from "./LoginForm";

const login = vi.fn();
const reset = vi.fn();

vi.mock("@/hooks/use-auth", () => ({ useAuth: () => ({ login, loginWithGoogle: vi.fn() }) }));
vi.mock("@/components/auth/GoogleLoginButton", () => ({ GoogleLoginButton: () => null }));

// Behaves like the real widget: one token on load, and a new one only after reset().
vi.mock("@marsidev/react-turnstile", () => ({
  Turnstile: forwardRef<{ reset: () => void }, { onSuccess: (token: string) => void }>(({ onSuccess }, ref) => {
    const issued = useRef(0);
    const issue = () => onSuccess(`token-${++issued.current}`);
    useImperativeHandle(ref, () => ({ reset: () => { reset(); issue(); } }));
    useEffect(issue, []); // eslint-disable-line react-hooks/exhaustive-deps
    return null;
  }),
}));

describe("LoginForm", () => {
  beforeEach(() => vi.clearAllMocks());

  it("lets the visitor try again after a wrong password", async () => {
    login.mockRejectedValueOnce(new Error("Грешно потребителско име или парола")).mockResolvedValueOnce(undefined);
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    renderWithProviders(<LoginForm />);

    fireEvent.change(screen.getByLabelText("Потребителско име или имейл"), { target: { value: "ivan" } });
    fireEvent.change(screen.getByLabelText("Парола"), { target: { value: "грешна" } });
    fireEvent.click(screen.getByRole("button", { name: "Влезте" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Грешно потребителско име или парола");
    expect(reset).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.getByRole("button", { name: "Влезте" })).toBeEnabled());
    // The message must survive the new token.
    expect(screen.getByRole("alert")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Парола"), { target: { value: "вярна" } });
    fireEvent.click(screen.getByRole("button", { name: "Влезте" }));
    await waitFor(() => expect(login).toHaveBeenCalledTimes(2));
    expect(login.mock.calls[1][0]).toMatchObject({ password: "вярна", captcha_answer: "token-2" });
  });
});
