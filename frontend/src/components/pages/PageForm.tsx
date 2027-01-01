import { useId, useRef, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { Loader2 } from "lucide-react";

import { SuccessMoment } from "@/components/art/SuccessMoment";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/hooks/use-auth";
import { PageFormError, sendPageForm, type PageFormAnswers, type PageFormBlock, type PageFormQuestion } from "@/lib/api";
import { loginPath } from "@/lib/auth-paths";
import { formatSiteDate } from "@/lib/date-time";

const EMPTY = { many: [] as string[], yes: false };
const LONGEST = { short: 200, long: 2000, email: 120, phone: 30 };

interface QuestionProps {
  question: PageFormQuestion;
  value: PageFormAnswers[string];
  problem?: string;
  onChange: (value: PageFormAnswers[string]) => void;
}

const Question = ({ question: { kind, label, options, required }, value, problem, onChange }: QuestionProps) => {
  const id = useId();
  const shared = { "aria-invalid": Boolean(problem), "aria-describedby": problem ? `${id}-problem` : undefined };
  const mark = required && <span aria-hidden="true" className="text-destructive"> *</span>;
  const box = "h-5 w-5 shrink-0 accent-primary";
  const row = "flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-border px-3 py-2 text-base transition-colors hover:border-primary/50 has-[:checked]:border-primary has-[:checked]:bg-primary/5 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring";

  return (
    <div>
      {kind === "choice" || kind === "many" ? (
        <fieldset {...(kind === "choice" && { role: "radiogroup" })} {...shared}>
          <legend className="mb-2 font-semibold">{label}{mark}</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {options.map((option) => {
              const chosen = kind === "choice" ? value === option : (value as string[]).includes(option);
              return (
                <label key={option} className={row}>
                  <input
                    type={kind === "choice" ? "radio" : "checkbox"}
                    name={id}
                    checked={chosen}
                    onChange={() => onChange(kind === "choice" ? option : chosen ? (value as string[]).filter((one) => one !== option) : [...(value as string[]), option])}
                    className={box}
                  />
                  <span className="min-w-0 [overflow-wrap:anywhere]">{option}</span>
                </label>
              );
            })}
          </div>
        </fieldset>
      ) : kind === "yes" ? (
        <label className={row}>
          <input type="checkbox" checked={value === true} onChange={(event) => onChange(event.target.checked)} className={box} {...shared} />
          <span className="min-w-0">{label}{mark}</span>
        </label>
      ) : (
        <>
          <label htmlFor={id} className="mb-2 block font-semibold">{label}{mark}</label>
          {kind === "long"
            ? <Textarea id={id} value={value as string} onChange={(event) => onChange(event.target.value)} maxLength={LONGEST.long} rows={4} required={required} {...shared} />
            : <Input id={id} type={{ email: "email", phone: "tel", short: "text" }[kind]} autoComplete={{ email: "email", phone: "tel", short: undefined }[kind]} value={value as string} onChange={(event) => onChange(event.target.value)} maxLength={LONGEST[kind]} required={required} className="h-12 text-base" {...shared} />}
        </>
      )}
      {problem && <p id={`${id}-problem`} className="mt-1.5 text-sm font-semibold text-destructive">{problem}</p>}
    </div>
  );
};

/** „Форма за записване“ in a page. What is sent is seen only in the admin („Отговори от форми“). */
export const PageForm = ({ form, path, preview = false }: { form: PageFormBlock; path: string; preview?: boolean }) => {
  const { isAuthenticated } = useAuth();
  const { pathname } = useLocation();
  const first = () => Object.fromEntries(form.questions.map(({ key, kind }) => [key, EMPTY[kind as keyof typeof EMPTY] ?? ""])) as PageFormAnswers;
  const [answers, setAnswers] = useState(first);
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [state, setState] = useState<"writing" | "sending" | "sent">("writing");
  const trap = useRef<HTMLInputElement>(null);
  const element = useRef<HTMLFormElement>(null);

  const send = async (event: FormEvent) => {
    event.preventDefault();
    if (preview) { setMessage("Това е преглед и нищо не се изпраща."); return; }
    setState("sending");
    setMessage("");
    try {
      await sendPageForm(path, form.key, answers, trap.current?.value ?? "");
      setState("sent");
      setProblems({});
    } catch (error) {
      setState("writing");
      setMessage(error instanceof Error ? error.message : "Отговорите не се изпратиха. Опитайте пак.");
      if (error instanceof PageFormError) {
        setProblems(error.fields);
        requestAnimationFrame(() => element.current?.querySelector<HTMLElement>("[aria-invalid=true]:is(input, textarea), [aria-invalid=true] input")?.focus());
      }
    }
  };

  if (state === "sent") {
    return <SuccessMoment art="envelope" title="Готово!" actionLabel="Попълнете още веднъж" onAction={() => { setAnswers(first()); setState("writing"); }}>{form.thanks}</SuccessMoment>;
  }

  const closed = form.state === "closed" ? "Записването приключи." : form.state === "full" ? "Всички места са заети." : "";
  const mustSignIn = form.who === "members" && !isAuthenticated && !preview;

  return (
    <section className="mx-auto max-w-2xl rounded-3xl border border-border/70 bg-card p-5 shadow-sm sm:p-8">
      <h2 className="text-2xl font-bold">{form.title}</h2>
      {form.text && <p className="mt-2 whitespace-pre-line leading-relaxed text-muted-foreground">{form.text}</p>}
      {closed ? <p role="status" className="mt-5 rounded-2xl bg-muted px-4 py-3 font-semibold">{closed}</p> : mustSignIn ? (
        <div className="mt-5 rounded-2xl bg-muted px-4 py-4">
          <p className="mb-3">Формата е за хора с профил в сайта.</p>
          <Button asChild><Link to={loginPath(pathname)}>Влезте и попълнете</Link></Button>
        </div>
      ) : (
        <form ref={element} onSubmit={send} noValidate className="mt-6 space-y-6">
          {form.questions.map((question) => (
            <Question
              key={question.key}
              question={question}
              value={answers[question.key] ?? EMPTY[question.kind as keyof typeof EMPTY] ?? ""}
              problem={problems[question.key]}
              onChange={(value) => {
                setAnswers((now) => Object.fromEntries(form.questions.map(({ key }) => [key, key === question.key ? value : now[key]])));
                setProblems(({ [question.key]: _, ...rest }) => rest);
              }}
            />
          ))}
          {/* Programs that fill in every field are recognised by this one. */}
          <div className="absolute -left-[9999px]" aria-hidden="true"><label>Не попълвайте<input ref={trap} name="website" tabIndex={-1} autoComplete="off" /></label></div>
          {message && <p role="alert" className="rounded-xl bg-destructive/10 px-4 py-3 font-semibold text-destructive">{message}</p>}
          <Button type="submit" size="lg" disabled={state === "sending"} className="h-auto min-h-12 w-full whitespace-normal rounded-2xl text-base font-bold sm:w-auto sm:px-8">
            {state === "sending" && <Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" aria-hidden="true" />}{form.button}
          </Button>
          <p className="text-sm leading-relaxed text-muted-foreground">
            Отговорите вижда само екипът, който отговаря за това. Пазят се {form.keep} и после се изтриват сами. <Link to="/privacy-policy" className="text-primary underline underline-offset-4">Как пазим данните</Link>
            {form.closes && <><br />Приемаме отговори до {formatSiteDate(form.closes)}</>}
          </p>
        </form>
      )}
    </section>
  );
};
