import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2, Pause, Trash2 } from "lucide-react";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/use-auth";
import { useToast } from "@/hooks/use-toast";
import { deactivateMyAccount, deleteMyAccount, downloadMyPersonalData, getLeaving, type Leaving } from "@/lib/api";
import { formatSiteDate } from "@/lib/date-time";

const WORD = "ИЗТРИЙ"; // a word to type, the same for everybody
const NAMES: Record<string, [string, string]> = {
  points: ["точка", "точки"], badges: ["значка", "значки"], rewards: ["награда", "награди"], conversations: ["разговор с асистента", "разговора с асистента"],
  comments: ["коментар", "коментара"], memes: ["меме", "мемета"], songs: ["песен", "песни"], posts: ["публикация", "публикации"],
};
/** „240 точки, 6 значки и 1 награда“; what there is none of is left out. */
const listed = (counts: Record<string, number>) => {
  const parts = Object.entries(counts).filter(([, count]) => count > 0).map(([key, count]) => `${count} ${NAMES[key][count === 1 ? 0 : 1]}`);
  return parts.length > 1 ? `${parts.slice(0, -1).join(", ")} и ${parts[parts.length - 1]}` : parts[0] ?? "";
};

interface LeaveDialogProps {
  trigger: ReactNode;
  title: string;
  /** What the person types to show that it is them: a password, or a word for those who sign in with Google. */
  asks: "password" | "word" | null;
  action: string;
  onLeave: (typed: string) => Promise<unknown>;
  onOpen?: () => void;
  ready?: boolean;
  children: ReactNode;
}

const LeaveDialog = ({ trigger, title, asks, action, onLeave, onOpen, ready = true, children }: LeaveDialogProps) => {
  const id = useId();
  const cancel = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const leaving = useMutation({ mutationFn: onLeave });
  const busy = leaving.isPending || leaving.isSuccess; // after success the page is about to change
  const enough = asks === "word" ? typed.trim().toUpperCase() === WORD : !asks || Boolean(typed);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (enough && ready && !busy) leaving.mutate(typed);
  };

  return (
    <AlertDialog open={open} onOpenChange={(next) => {
      if (busy) return;
      setOpen(next);
      setTyped("");
      leaving.reset();
      if (next) onOpen?.();
    }}>
      <AlertDialogTrigger asChild>{trigger}</AlertDialogTrigger>
      <AlertDialogContent onOpenAutoFocus={(event) => { event.preventDefault(); cancel.current?.focus(); }} className="max-h-[92dvh] overflow-y-auto">
        <form onSubmit={submit} className="grid gap-4">
          <AlertDialogHeader className="text-left">
            <AlertDialogTitle>{title}</AlertDialogTitle>
            <AlertDialogDescription asChild><div className="space-y-3 text-left">{children}</div></AlertDialogDescription>
          </AlertDialogHeader>
          {asks && ready && (
            <div className="space-y-2">
              <Label htmlFor={id}>{asks === "word" ? `Напишете ${WORD}, за да сме сигурни` : "Паролата ви, за да сме сигурни, че сте вие"}</Label>
              <Input
                id={id} type={asks === "word" ? "text" : "password"} autoComplete={asks === "word" ? "off" : "current-password"}
                value={typed} onChange={(event) => setTyped(event.target.value)} disabled={busy}
              />
            </div>
          )}
          {leaving.error && <p role="alert" className="text-sm font-medium text-destructive">{leaving.error.message}</p>}
          <AlertDialogFooter>
            <AlertDialogCancel ref={cancel} disabled={busy}>{ready ? "Отказ" : "Затворете"}</AlertDialogCancel>
            {ready && <Button type="submit" variant="destructive" disabled={busy || !enough}>{busy && <Loader2 className="mr-2 h-4 w-4 animate-spin motion-reduce:animate-none" />}{action}</Button>}
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
};

/** What is lost for good and what stays without a name. */
const WhatGoes = ({ leaving, onDownload }: { leaving: Leaving; onDownload: () => void }) => {
  const goes = listed(leaving.goes), stays = listed(leaving.stays);
  return (
    <>
      <p>Профилът се скрива веднага. Имате {leaving.days} дни да размислите: щом влезете, всичко се връща. После се изтрива завинаги.</p>
      <dl className="space-y-3 rounded-xl bg-muted/60 p-4 text-foreground">
        <div><dt className="font-bold">Изчезват</dt><dd>профилът, снимката и известията{goes && `, ${goes}`}</dd></div>
        {stays && <div><dt className="font-bold">Остават без името ви</dt><dd>{stays}</dd></div>}
      </dl>
      <p>
        {stays && "Ако не искате нещо от това да остане, първо го изтрийте от профила си. "}За спомен <button type="button" onClick={onDownload} className="font-semibold text-primary underline underline-offset-4">изтеглете данните си</button>.
      </p>
    </>
  );
};

/** Stopping the account for a while, or deleting it (blog/accounts.py on the server). */
export const LeaveAccount = () => {
  const { leave, user } = useAuth();
  const { toast } = useToast();
  const [asked, setAsked] = useState(false);
  const { data: leaving, error } = useQuery({ queryKey: ["leaving-account"], queryFn: getLeaving, enabled: asked, staleTime: 0, gcTime: 0 });
  const letter = (sent: boolean) => (sent ? " Пратихме ви и писмо." : "");

  const goodbye = (title: string, description: string) => {
    toast({ title, description, duration: 12_000 });
    window.setTimeout(() => leave(true), 1500);
  };
  const stop = async (typed: string) => {
    const answer = await deactivateMyAccount(typed);
    goodbye("Профилът е спрян", `Връща се, щом влезете пак.${letter(answer.letter)}`);
  };
  const remove = async (typed: string) => {
    const answer = await deleteMyAccount(leaving?.needs_password ? { current_password: typed } : { word: typed });
    goodbye("Профилът е скрит", `Изтрива се на ${formatSiteDate(answer.delete_on, { day: "numeric", month: "long" })}. Дотогава се връща, щом влезете.${letter(answer.letter)}`);
  };
  const download = () => {
    downloadMyPersonalData()
      .then(({ filename }) => toast({ title: "Готово", description: `Файлът ${filename} е изтеглен.` }))
      .catch((problem: Error) => toast({ title: "Не се изтегли", description: problem.message, variant: "destructive" }));
  };

  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-border/60">
        <CardTitle>Спиране или изтриване</CardTitle>
        <CardDescription>Спреният профил се връща с обикновен вход. Изтритият се връща само през първите 30 дни.</CardDescription>
      </CardHeader>
      <CardContent className="divide-y divide-border pb-0">
        <div className="flex flex-col gap-4 py-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="font-bold">Спрете профила си за малко</h3>
            <p className="mt-1 text-sm leading-relaxed text-muted-foreground">Името и снимката ви изчезват от сайта и известията спират. Нищо не се изтрива.</p>
          </div>
          <LeaveDialog
            title="Да спрем ли профила ви?" action="Спрете профила" asks={user?.has_password === false ? null : "password"} onLeave={stop}
            trigger={<Button variant="outline" className="shrink-0"><Pause className="mr-2 h-4 w-4" aria-hidden="true" />Спрете профила</Button>}
          >
            <p>Ще ви отпишем от всички устройства. Коментарите ви остават, но без името ви. Щом влезете пак, всичко се връща.</p>
          </LeaveDialog>
        </div>
        <div className="flex flex-col gap-4 py-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="font-bold">Изтрийте профила си</h3>
            <p className="mt-1 text-sm leading-relaxed text-muted-foreground">Първо ще видите какво губите. Имате 30 дни да размислите, после няма връщане.</p>
          </div>
          <LeaveDialog
            title="Да изтрием ли профила ви?" action="Изтрийте профила" onOpen={() => setAsked(true)} ready={Boolean(leaving?.may)}
            asks={!leaving ? null : leaving.needs_password ? "password" : "word"} onLeave={remove}
            trigger={<Button variant="outline" className="shrink-0 border-destructive/40 text-destructive hover:bg-destructive hover:text-destructive-foreground"><Trash2 className="mr-2 h-4 w-4" aria-hidden="true" />Изтрийте профила</Button>}
          >
            {error ? <p role="alert">{error.message}</p> : !leaving ? <p role="status">Гледам какво има в профила…</p> : leaving.may ? <WhatGoes leaving={leaving} onDownload={download} /> : (
              <p>Работили сте в админ панела и журналът му пази вашите записи. Затова профила ви може да изтрие само друг администратор. Можете обаче да го спрете.</p>
            )}
          </LeaveDialog>
        </div>
      </CardContent>
    </Card>
  );
};
