import { useId, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Trash2 } from "lucide-react";
import { toast } from "sonner";

import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { deleteMyComment, editMyComment, type Comment } from "@/lib/api";

/** The same comment is on the page of the post and in the profile. */
const useCommentChange = <T,>(change: (value: T) => Promise<unknown>, onDone?: () => void) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: async () => {
      await Promise.all([queryClient.invalidateQueries({ queryKey: ["comments"] }), queryClient.invalidateQueries({ queryKey: ["my-comments"] })]);
      onDone?.();
    },
  });
};

/** The own comment as a field, in its own place. */
export const EditComment = ({ comment, onClose }: { comment: Comment; onClose: () => void }) => {
  const id = useId();
  const [text, setText] = useState(comment.content);
  const saving = useCommentChange((content: string) => editMyComment(comment.id, content), onClose);
  const canSave = Boolean(text.trim()) && text.trim() !== comment.content && !saving.isPending;
  return (
    <form className="mt-1" onSubmit={(event) => { event.preventDefault(); if (canSave) saving.mutate(text.trim()); }}>
      <label htmlFor={id} className="sr-only">Поправи коментара</label>
      <Textarea
        id={id} value={text} onChange={(event) => setText(event.target.value)} rows={3} maxLength={5000} autoFocus disabled={saving.isPending}
        onFocus={(event) => event.target.setSelectionRange(text.length, text.length)}
        onKeyDown={(event) => { if (event.key === "Escape") onClose(); }}
      />
      {saving.error && <p role="alert" className="mt-2 text-sm font-medium text-destructive">{saving.error.message}</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={!canSave}>{saving.isPending && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}Запазете</Button>
        <Button type="button" size="sm" variant="ghost" onClick={onClose} disabled={saving.isPending}>Отказ</Button>
      </div>
    </form>
  );
};

/** What happens with the place of the comment; an answer may have answers that the page does not know about. */
const AFTERWARDS = {
  yes: "На мястото му ще пише „Коментарът е изтрит“, а отговорите под него остават.",
  no: "Изчезва от публикацията и няма връщане.",
  maybe: "Няма връщане. Ако някой ви е отговорил, на мястото му ще пише „Коментарът е изтрит“.",
};

/** Asks once. Where somebody has answered, only an empty place stays (Comments.remove on the server). */
export const DeleteComment = ({ comment, answered = "maybe", small = false }: { comment: Comment; answered?: keyof typeof AFTERWARDS; small?: boolean }) => {
  const [open, setOpen] = useState(false);
  const deleting = useCommentChange(() => deleteMyComment(comment.id), () => { setOpen(false); toast.success("Коментарът е изтрит."); });
  return (
    <AlertDialog open={open} onOpenChange={(next) => { if (!deleting.isPending) { setOpen(next); deleting.reset(); } }}>
      <AlertDialogTrigger asChild>
        {small
          ? <Button variant="link" size="sm" className="mt-2 h-auto px-0 text-xs text-muted-foreground hover:text-destructive"><Trash2 className="h-3 w-3" aria-hidden="true" />Изтрийте</Button>
          : <Button variant="ghost" size="sm" className="text-destructive hover:text-destructive"><Trash2 className="h-4 w-4" aria-hidden="true" />Изтрийте</Button>}
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Да изтрием ли коментара?</AlertDialogTitle>
          <AlertDialogDescription>{AFTERWARDS[answered]}</AlertDialogDescription>
        </AlertDialogHeader>
        {deleting.error && <p role="alert" className="text-sm font-medium text-destructive">{deleting.error.message}</p>}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={deleting.isPending}>Отказ</AlertDialogCancel>
          <Button variant="destructive" onClick={() => deleting.mutate(undefined)} disabled={deleting.isPending}>
            {deleting.isPending && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}Изтрийте
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
};
