import { useId, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AtSign, Loader2, MailCheck } from "lucide-react";

import { ConfirmWithGoogle } from "@/components/account/ConfirmWithGoogle";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/use-auth";
import { changeEmail, getEmailState, keepOldEmail, type EmailState, type Proof } from "@/lib/api";
import { formatSiteDateTime } from "@/lib/date-time";

const LOOKS_RIGHT = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/** Another e-mail. It counts only after the letter to it is opened, so a mistake locks nobody out. */
const EmailSettings = () => {
  const id = useId();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const hasPassword = user?.has_password !== false;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const { data } = useQuery({ queryKey: ["email-state", user?.id], queryFn: getEmailState, staleTime: 0 });
  const keep = (state: EmailState) => queryClient.setQueryData(["email-state", user?.id], state);
  const changing = useMutation({
    mutationFn: (proof: Proof) => changeEmail({ new_email: email.trim(), ...proof }),
    onSuccess: (state) => { keep(state); setEmail(""); setPassword(""); setProblem(""); },
    onError: (error: Error) => setProblem(error.message),
  });
  const giving = useMutation({ mutationFn: keepOldEmail, onSuccess: keep, onError: (error: Error) => setProblem(error.message) });
  const isFilled = LOOKS_RIGHT.test(email.trim());

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setProblem("");
    if (!isFilled) setProblem("Това не прилича на имейл. Проверете дали има @ и точка.");
    else if (!hasPassword) return; // the button of Google sends it
    else if (!password) setProblem("Напишете паролата си, за да потвърдим, че сте вие.");
    else changing.mutate({ current_password: password });
  };

  return (
    <Card className="h-fit overflow-hidden transition-[box-shadow,border-color] duration-300 hover:border-primary/25 hover:shadow-lg">
      <CardHeader className="border-b border-border/60 bg-gradient-to-r from-amber-500/10 to-transparent">
        <div className="mb-1 flex h-10 w-10 items-center justify-center rounded-xl bg-amber-500/10 text-amber-700 dark:text-amber-300"><AtSign className="h-5 w-5" aria-hidden="true" /></div>
        <CardTitle>Имейл</CardTitle>
        <CardDescription>Сега е <strong className="text-foreground [overflow-wrap:anywhere]">{data?.email ?? user?.email}</strong>. Новият важи, щом отворите писмото, което ще ви пратим на него.</CardDescription>
      </CardHeader>
      <CardContent className="pt-6">
        {data?.waits ? (
          <div role="status" className="space-y-3 rounded-2xl border border-primary/25 bg-primary/5 p-4 text-sm leading-relaxed">
            <p className="flex items-start gap-2"><MailCheck className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" /><span>Пратихме писмо на <strong className="[overflow-wrap:anywhere]">{data.waits}</strong>. Отворете го и натиснете бутона{data.until && ` до ${formatSiteDateTime(data.until, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}`}. Вижте и в „Спам“.</span></p>
            <Button type="button" variant="outline" size="sm" onClick={() => giving.mutate()} disabled={giving.isPending}>Оставям стария имейл</Button>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-4" noValidate>
            <div className="space-y-2">
              <Label htmlFor={`${id}-email`}>Нов имейл</Label>
              <Input id={`${id}-email`} type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} disabled={changing.isPending} />
            </div>
            {hasPassword ? (
              <>
                <div className="space-y-2">
                  <Label htmlFor={`${id}-password`}>Паролата ви</Label>
                  <Input id={`${id}-password`} type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} disabled={changing.isPending} />
                </div>
                <Button type="submit" className="w-full sm:w-auto" disabled={changing.isPending || !email.trim()}>{changing.isPending && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}Пратете писмото</Button>
              </>
            ) : <ConfirmWithGoogle ready={isFilled && !changing.isPending} onConfirm={(google_credential) => changing.mutate({ google_credential })} onProblem={setProblem} />}
          </form>
        )}
        {problem && <p role="alert" className="mt-3 text-sm font-medium text-destructive">{problem}</p>}
      </CardContent>
    </Card>
  );
};

export default EmailSettings;
