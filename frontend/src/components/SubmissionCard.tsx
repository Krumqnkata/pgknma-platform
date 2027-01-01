import { useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { BellRing, Loader2, Trash2 } from "lucide-react";
import { toast } from "sonner";

import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatSiteDate } from "@/lib/date-time";

const STATES: Record<string, [string, string]> = {
  approved: ["Одобрено", "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"],
  rejected: ["Отхвърлено", "bg-destructive/10 text-destructive"],
  pending: ["Чака одобрение", "bg-amber-500/10 text-amber-700 dark:text-amber-300"],
};

interface SubmissionCardProps {
  title: string;
  /** „песен“ or „меме“ in the words of the question before a deletion. */
  kind: { it: string; gone: string };
  status: string;
  refusal?: string;
  playingSince?: string | null;
  sentAt: string | null;
  votes: number;
  onDelete: () => Promise<unknown>;
  children: ReactNode;
}

/** An own song or meme in the profile: what has happened with it and why. It is deleted by its person at any time. */
export const SubmissionCard = ({ title, kind, status, refusal, playingSince, sentAt, votes, onDelete, children }: SubmissionCardProps) => {
  const [open, setOpen] = useState(false);
  const deleting = useMutation({ mutationFn: onDelete, onSuccess: () => { setOpen(false); toast.success(kind.gone); } });
  const [state, look] = STATES[status] ?? STATES.pending;
  return (
    <Card className="transition-[box-shadow,border-color] hover:border-primary/25 hover:shadow-md">
      <CardHeader>
        <div className="flex flex-col items-start gap-3 sm:flex-row sm:justify-between">
          <div className="min-w-0 flex-1">
            <CardTitle className="break-words [overflow-wrap:anywhere]">{title}</CardTitle>
            <CardDescription className="mt-1">{sentAt && `${formatSiteDate(sentAt)} · `}{votes === 1 ? "1 глас" : `${votes} гласа`}</CardDescription>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${look}`}>{state}</span>
            <AlertDialog open={open} onOpenChange={(next) => { if (!deleting.isPending) { setOpen(next); deleting.reset(); } }}>
              <AlertDialogTrigger asChild>
                <Button variant="ghost" size="icon" className="text-destructive hover:text-destructive" aria-label={`Изтрийте „${title}“`}><Trash2 className="h-4 w-4" aria-hidden="true" /></Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Да изтрием ли {kind.it}?</AlertDialogTitle>
                  <AlertDialogDescription>
                    {status === "approved" ? "Изчезва от сайта заедно с гласовете и с точките за одобрението. Няма връщане." : "Няма връщане."}
                  </AlertDialogDescription>
                </AlertDialogHeader>
                {deleting.error && <p role="alert" className="text-sm font-medium text-destructive">{deleting.error.message}</p>}
                <AlertDialogFooter>
                  <AlertDialogCancel disabled={deleting.isPending}>Отказ</AlertDialogCancel>
                  <Button variant="destructive" onClick={() => deleting.mutate()} disabled={deleting.isPending}>
                    {deleting.isPending && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}Изтрийте
                  </Button>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </div>
        </div>
        {refusal && <p className="mt-3 rounded-xl bg-destructive/5 px-4 py-3 text-sm"><span className="font-semibold">Защо е отказано:</span> {refusal}</p>}
        {playingSince && <p className="mt-3 flex items-center gap-2 rounded-xl bg-primary/10 px-4 py-3 text-sm font-semibold"><BellRing className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />Звучи в училище от {formatSiteDate(playingSince, { day: "numeric", month: "long" })}</p>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
};
