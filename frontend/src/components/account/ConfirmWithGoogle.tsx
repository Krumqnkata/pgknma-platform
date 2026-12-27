import { GoogleLoginButton } from "@/components/auth/GoogleLoginButton";

interface ConfirmWithGoogleProps {
  /** The form is filled in: the button of Google comes and sends it. */
  ready: boolean;
  onConfirm: (credential: string) => void;
  onProblem: (message: string) => void;
}

const PROBLEM = "Google не потвърди, че сте вие. Опитайте пак.";

/** For somebody who signs in with Google and has no password: the window of Google shows that it is really them. */
export const ConfirmWithGoogle = ({ ready, onConfirm, onProblem }: ConfirmWithGoogleProps) => (
  <div className="space-y-2">
    <p className="text-sm text-muted-foreground">{ready ? "Накрая потвърдете с Google, че сте вие:" : "Попълнете полетата, после ще потвърдите с Google, че сте вие."}</p>
    {ready && (
      <div className="max-w-full overflow-hidden">
        <GoogleLoginButton
          onSuccess={({ credential }) => { if (credential) onConfirm(credential); else onProblem(PROBLEM); }}
          onError={() => onProblem(PROBLEM)} theme="filled_blue" shape="rectangular" text="continue_with" width="280"
        />
      </div>
    )}
  </div>
);
