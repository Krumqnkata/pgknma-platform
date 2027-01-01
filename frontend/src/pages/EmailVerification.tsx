import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { AtSign, CheckCircle2, CircleAlert, Loader2, MailCheck, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/use-auth";
import { pressEmailLetter, resendVerificationEmail } from "@/lib/api";
import { InteriorPage, InteriorSection } from "@/components/InteriorPage";

const LETTERS = {
  new: { title: "Това ли е новият ви имейл?", text: "Натиснете бутона и той става имейлът на профила ви. С него ще можете и да влизате.", button: "Да, това е моят имейл" },
  old: { title: "Връщане на стария имейл", text: "Имейлът на профила ви беше сменен. Ако не сте били вие, върнете стария. Всички устройства се отписват.", button: "Върнете стария имейл" },
};
const RESULTS = {
  changed: ["Имейлът е сменен", "Вече можете да влизате и с него. На стария пратихме писмо за всеки случай."],
  returned: ["Старият имейл е върнат", "Всички устройства са отписани. Влезте и веднага сменете паролата си."],
  taken: ["Имейлът вече е на друг профил", "Вашият профил остава със стария. Изберете друг имейл от настройките."],
  invalid: ["Връзката вече не важи", "Изтекла е или вече е използвана. Ако още искате друг имейл, започнете пак от настройките на профила."],
} as const;

/** From a letter about another e-mail: /verify-email#new=… and #old=…. There is a button, because mail programs open the links by themselves. */
const EmailLetter = ({ kind, secret }: { kind: keyof typeof LETTERS; secret: string }) => {
  const { user, updateUser, leave } = useAuth();
  const [result, setResult] = useState<keyof typeof RESULTS | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const press = async () => {
    setBusy(true);
    setProblem("");
    try {
      const answer = await pressEmailLetter(kind === "new" ? { new: secret } : { old: secret });
      setResult(answer);
      if (answer === "returned" && user) leave(true);
      if (answer === "changed" && user) updateUser({ ...user, email_verified: true });
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Не стана. Опитайте пак след малко.");
    } finally {
      setBusy(false);
    }
  };
  const isGood = result === "changed" || result === "returned";
  const [title, text] = result ? RESULTS[result] : [LETTERS[kind].title, LETTERS[kind].text];
  const Icon = !result ? AtSign : isGood ? CheckCircle2 : CircleAlert;
  return (
    <InteriorPage>
      <InteriorSection className="flex min-h-[70vh] items-center">
        <section aria-live="polite" className="relative mx-auto w-full max-w-lg overflow-hidden rounded-3xl border border-border/70 bg-card p-6 text-center shadow-2xl shadow-primary/5 sm:p-10">
          <div className={`mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl shadow-sm ${isGood ? "bg-emerald-500/10 text-emerald-600" : result ? "bg-amber-500/10 text-amber-600" : "bg-primary/10 text-primary"}`}><Icon className="h-9 w-9" aria-hidden="true" /></div>
          <h1 className="text-2xl font-black tracking-tight sm:text-3xl">{title}</h1>
          <p className="mt-3 leading-relaxed text-muted-foreground">{text}</p>
          {problem && <p role="alert" className="mt-4 text-sm font-medium text-destructive">{problem}</p>}
          <div className="mt-7">
            {result
              ? <Button asChild><Link to={user && result !== "returned" ? "/profile?tab=settings&section=security" : "/login"}>{user && result !== "returned" ? "Към настройките" : "Вход в профила"}</Link></Button>
              : <Button onClick={() => void press()} disabled={busy}>{busy && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}{LETTERS[kind].button}</Button>}
          </div>
        </section>
      </InteriorSection>
    </InteriorPage>
  );
};

const EmailVerification = () => {
  const letter = /^#(new|old)=(.+)$/.exec(useLocation().hash);
  return letter ? <EmailLetter kind={letter[1] as keyof typeof LETTERS} secret={letter[2]} /> : <Registration />;
};

/** After the letter of a new registration. */
const Registration = () => {
  const [searchParams] = useSearchParams();
  const status = searchParams.get("status") || "invalid";
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  const successful = status === "verified" || status === "already-verified";
  const title = status === "verified"
    ? "Имейлът е потвърден"
    : status === "already-verified"
      ? "Имейлът вече е потвърден"
      : status === "expired"
        ? "Линкът е изтекъл"
        : "Линкът не е валиден";
  const description = successful
    ? "Профилът ви е готов. Вече можете да влезете."
    : "Поискайте нов линк за потвърждение с имейла, използван при регистрацията.";

  const handleResend = async () => {
    if (!email.trim()) {
      setMessage("Въведете имейл адреса от регистрацията.");
      return;
    }
    setLoading(true);
    setMessage("");
    try {
      const result = await resendVerificationEmail(email.trim());
      setMessage(result.detail);
    } catch (err: unknown) {
      setMessage(err instanceof Error ? err.message : "Писмото не беше изпратено. Опитайте пак след малко.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <InteriorPage>
      <InteriorSection className="flex min-h-[70vh] items-center">
        <section className="relative mx-auto w-full max-w-lg overflow-hidden rounded-3xl border border-border/70 bg-card p-6 text-center shadow-2xl shadow-primary/5 sm:p-10">
          <div className={`absolute inset-x-0 top-0 h-1.5 ${successful ? "bg-emerald-500" : "bg-amber-500"}`} aria-hidden="true" />
          <div className={`mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl shadow-sm ${successful ? "bg-emerald-500/10 text-emerald-600" : "bg-amber-500/10 text-amber-600"}`}>
            {successful ? <CheckCircle2 className="h-9 w-9" /> : <CircleAlert className="h-9 w-9" />}
          </div>
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-muted-foreground">Потвърждение на профил</p>
          <h1 className="mt-2 text-2xl font-black tracking-tight sm:text-3xl">{title}</h1>
          <p className="mt-3 leading-relaxed text-muted-foreground">{description}</p>

          {successful ? (
            <div className="mt-7 flex flex-col gap-3 sm:flex-row sm:justify-center">
              <Button asChild>
                <Link to="/login">
                  <MailCheck className="mr-2 h-4 w-4" />
                  Вход в профила
                </Link>
              </Button>
              <Button variant="outline" asChild>
                <Link to="/">Към началната страница</Link>
              </Button>
            </div>
          ) : (
            <div className="mt-7 space-y-3 text-left">
              <Input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="example@school.bg"
                disabled={loading}
              />
              <Button className="w-full" onClick={handleResend} disabled={loading}>
                {loading ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <RefreshCw className="mr-2 h-4 w-4" />}
                Изпратете нов линк
              </Button>
              {message && <p role="status" className="rounded-xl bg-muted/60 p-3 text-center text-sm text-muted-foreground">{message}</p>}
            </div>
          )}
        </section>
      </InteriorSection>
    </InteriorPage>
  );
};

export default EmailVerification;
