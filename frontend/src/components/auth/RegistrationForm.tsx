import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { CredentialResponse } from "@react-oauth/google";
import { GoogleLoginButton } from "@/components/auth/GoogleLoginButton";
import { Turnstile, type TurnstileInstance } from "@marsidev/react-turnstile";
import { CheckCircle2, Eye, EyeOff, Loader2, XCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "@/components/ui/use-toast";
import { useAuth } from "@/hooks/use-auth";
import {
  getPasswordsMatch,
  usePasswordValidation,
  useUsernameValidation,
} from "@/hooks/use-credential-validation";
import type { RegisterCredentials, RegistrationResponse } from "@/lib/api";
import { markWelcomePending } from "@/lib/welcome";

interface RegistrationFormProps {
  onRegistered: (result: RegistrationResponse) => void;
}

export function RegistrationForm({
  onRegistered,
}: RegistrationFormProps) {
  const { register, loginWithGoogle, loading: authLoading } = useAuth();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [password2, setPassword2] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [localLoading, setLocalLoading] = useState(false);
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const turnstileRef = useRef<TurnstileInstance | null>(null);
  const googleContainerRef = useRef<HTMLDivElement>(null);
  const [googleButtonWidth, setGoogleButtonWidth] = useState("200");

  const usernameValidation = useUsernameValidation(username);
  const person = useMemo(() => ({ username, email, first_name: firstName, last_name: lastName }), [email, firstName, lastName, username]);
  const passwordValidation = usePasswordValidation(password, person);
  const passwordsMatch = getPasswordsMatch(password, password2);
  const isLoading = authLoading || localLoading;
  const canSubmit =
    !isLoading &&
    usernameValidation.isValid === true &&
    passwordValidation.isValid === true &&
    passwordsMatch === true &&
    turnstileToken !== null;

  useEffect(() => {
    const container = googleContainerRef.current;
    if (!container) return;

    const observer = new ResizeObserver(([entry]) => {
      if (!entry) return;
      const safeWidth = Math.min(entry.contentRect.width, window.innerWidth - 48);
      setGoogleButtonWidth(Math.floor(Math.min(Math.max(safeWidth, 200), 400)).toString());
    });

    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  const handleGoogleSuccess = async (response: CredentialResponse) => {
    setError("");
    setLocalLoading(true);
    try {
      if (!response.credential) throw new Error("Google не потвърди профила ви. Опитайте пак.");
      await loginWithGoogle(response.credential);
      markWelcomePending();
      toast({
        title: "Успешна регистрация / вход",
        description: "Добре дошли в платформата!",
      });
    } catch (caughtError: unknown) {
      console.error("Неуспешна регистрация с Google:", caughtError);
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Входът с Google не успя. Опитайте пак.",
      );
    } finally {
      setLocalLoading(false);
    }
  };

  const handleRegister = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");

    if (!email || !username || !password || !password2 || !firstName || !lastName) {
      setError("Пропуснахте някое поле. Попълнете всички, за да продължим.");
      return;
    }
    if (usernameValidation.isValid !== true) {
      setError("Това потребителско име не става. Опитайте с друго.");
      return;
    }
    if (passwordValidation.isValid !== true) {
      setError("Паролата още не покрива изискванията под полето.");
      return;
    }
    if (passwordsMatch !== true) {
      setError("Двете пароли се разминаха. Напишете ги еднакво.");
      return;
    }
    if (!turnstileToken) {
      setError("Изчакайте проверката, че не сте робот, и опитайте пак.");
      return;
    }

    setLocalLoading(true);
    try {
      const credentials: RegisterCredentials = {
        email,
        username,
        password,
        password2,
        first_name: firstName,
        last_name: lastName,
        captcha_answer: turnstileToken,
      };
      const result = await register(credentials);
      markWelcomePending();
      onRegistered(result);
      toast({
        title: result.verification_required ? "Проверете имейла си" : "Профилът е готов",
        description: result.detail,
      });
    } catch (caughtError: unknown) {
      const message =
        caughtError instanceof Error
          ? caughtError.message
          : "Регистрацията не успя. Опитайте пак.";
      setError(message);
      // A token works only once: ask the widget for a new one, or the button stays disabled.
      setTurnstileToken(null);
      turnstileRef.current?.reset();
      toast({ title: "Грешка при регистрация", description: message, variant: "destructive" });
    } finally {
      setLocalLoading(false);
    }
  };

  return (
    <form className="flex flex-col gap-5" onSubmit={handleRegister}>
      <div className="space-y-1">
        <Label htmlFor="reg-email">Имейл</Label>
        <Input
          id="reg-email"
          type="email"
          autoComplete="email"
          placeholder="example@school.bg"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          disabled={isLoading}
          required
          aria-describedby="registration-email-hint"
        />
        <p id="registration-email-hint" className="sr-only">Въведете валиден имейл адрес, който ще използвате за потвърждение.</p>
      </div>

      <div className="space-y-1">
        <Label htmlFor="reg-username">Потребителско име</Label>
        <div className="relative">
          <Input
            id="reg-username"
            autoComplete="username"
            placeholder="Вашето потребителско име..."
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            disabled={isLoading}
            className={
              usernameValidation.errors.length
                ? "pr-10"
                : usernameValidation.isValid === true
                  ? "border-emerald-500 pr-10 ring-emerald-500/10"
                  : "pr-10"
            }
            required
            aria-invalid={usernameValidation.isValid === false}
            aria-describedby={usernameValidation.errors[0] ? "registration-username-error" : undefined}
          />
          <div className="pointer-events-none absolute inset-y-0 right-3 flex items-center">
            {usernameValidation.isChecking && <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />}
            {usernameValidation.isValid === true && <CheckCircle2 className="h-4 w-4 text-green-500" />}
            {usernameValidation.isValid === false && username.length > 2 && <XCircle className="h-4 w-4 text-destructive" />}
          </div>
        </div>
        {usernameValidation.errors[0] && (
          <p id="registration-username-error" className="mt-1 text-xs text-destructive">{usernameValidation.errors[0]}</p>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor="reg-firstName">Име</Label>
          <Input id="reg-firstName" autoComplete="given-name" placeholder="Вашето име" value={firstName} onChange={(event) => setFirstName(event.target.value)} disabled={isLoading} required />
        </div>
        <div className="space-y-1">
          <Label htmlFor="reg-lastName">Фамилия</Label>
          <Input id="reg-lastName" autoComplete="family-name" placeholder="Вашата фамилия" value={lastName} onChange={(event) => setLastName(event.target.value)} disabled={isLoading} required />
        </div>
      </div>

      <div className="space-y-1">
        <Label htmlFor="reg-password">Парола</Label>
        <div className="relative">
          <Input
            id="reg-password"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            placeholder="••••••••"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            disabled={isLoading}
            className={`${passwordValidation.isValid === true ? "border-emerald-500 ring-emerald-500/10" : ""} pr-10`}
            required
            aria-invalid={passwordValidation.isValid === false}
            aria-describedby={passwordValidation.errors.length ? "registration-password-errors" : undefined}
          />
          <Button type="button" variant="ghost" size="icon" className="absolute right-1 top-1/2 h-7 w-7 -translate-y-1/2" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Скрийте паролата" : "Покажете паролата"}>
            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </Button>
        </div>
        {passwordValidation.errors.length > 0 && (
          <ul id="registration-password-errors" className="mt-1 list-inside list-disc text-xs text-destructive">
            {passwordValidation.errors.map((message) => <li key={message}>{message}</li>)}
          </ul>
        )}
      </div>

      <div className="space-y-1">
        <Label htmlFor="reg-password2">Потвърдете паролата</Label>
        <Input id="reg-password2" type={showPassword ? "text" : "password"} autoComplete="new-password" placeholder="••••••••" value={password2} onChange={(event) => setPassword2(event.target.value)} disabled={isLoading} className={passwordsMatch === true ? "border-emerald-500 ring-emerald-500/10" : ""} required aria-invalid={passwordsMatch === false} aria-describedby={passwordsMatch === false ? "registration-password-match-error" : undefined} />
        {passwordsMatch === false && <p id="registration-password-match-error" className="mt-1 text-xs text-destructive">Двете пароли се разминаха. Напишете ги еднакво.</p>}
      </div>

      <div className="flex max-w-full justify-center overflow-x-auto py-2">
        <Turnstile
          ref={turnstileRef}
          siteKey={import.meta.env.VITE_TURNSTILE_SITE_KEY || ""}
          onSuccess={setTurnstileToken}
          onExpire={() => setTurnstileToken(null)}
          onError={() => setError("Проверката, че не сте робот, не се зареди. Презаредете страницата и опитайте пак.")}
        />
      </div>

      {error && <div role="alert" className="flex items-start gap-2 rounded-xl border border-destructive/25 bg-destructive/5 p-3 text-sm font-semibold leading-relaxed text-destructive"><XCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />{error}</div>}

      <p className="mb-2 text-center text-xs text-muted-foreground">
        С натискането на бутона „Регистрация“, Вие се съгласявате с нашите{" "}
        <Link to="/terms-of-service" target="_blank" className="font-medium text-primary hover:underline">Общи условия</Link>{" "}
        и{" "}<Link to="/privacy-policy" target="_blank" className="font-medium text-primary hover:underline">Политика за поверителност</Link>.
      </p>

      <Button className="mt-1 w-full" type="submit" disabled={!canSubmit}>
        {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
        {isLoading ? "Регистрация..." : "Регистрация"}
      </Button>

      <div className="relative my-2 flex items-center justify-center">
        <div className="absolute inset-0 flex items-center"><span className="w-full border-t border-muted" /></div>
        <span className="relative bg-card px-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">или</span>
      </div>

      <div className="flex w-full max-w-full justify-center overflow-hidden" ref={googleContainerRef}>
        <GoogleLoginButton onSuccess={handleGoogleSuccess} onError={() => setError("Входът с Google не успя. Опитайте пак.")} theme="filled_blue" shape="rectangular" text="signup_with" width={googleButtonWidth} />
      </div>
    </form>
  );
}
