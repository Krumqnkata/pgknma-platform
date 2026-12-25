import { lazy, Suspense, useContext, useId, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Loader2, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "@/components/ui/use-toast";
import { SiteContentContext } from "@/contexts/site-content-context";
import type { PencilText } from "@/contexts/pencil-context";
import { changeWithPencil, PencilConflict } from "@/lib/api";
import { DEFAULT_CONTENT, textAt, type SiteDocument } from "@/lib/site-content";

const MarkdownField = lazy(() => import("@/components/pencil/MarkdownField"));

/** One text of the site, opened with the pencil. */
const PencilDialog = ({ text, onClose }: { text: PencilText; onClose: () => void }) => {
  const id = useId();
  const queryClient = useQueryClient();
  const { refresh } = useContext(SiteContentContext);
  const [before, setBefore] = useState(text.text);
  const [value, setValue] = useState(text.text);
  const [problem, setProblem] = useState("");
  const [saving, setSaving] = useState(false);

  const [kind, key] = text.target.split(":");
  // A row of a list can be a new one, so only the texts that stand alone go back to the first one.
  const first = kind === "content" && (text.path.length === 1 || key === "pages") ? textAt(DEFAULT_CONTENT, key as SiteDocument, text.path) : "";
  const { markdown } = text;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setProblem("");
    try {
      await changeWithPencil({ target: text.target, path: text.path, before, value });
      if (kind === "content") await refresh();
      else await queryClient.invalidateQueries({ predicate: ({ queryKey }) => ["post", "posts", "page", "page-around"].includes(String(queryKey[0])) });
      toast({ title: "Запазено", description: "Новият текст вече е на сайта." });
      onClose();
    } catch (error) {
      if (error instanceof PencilConflict) setBefore(error.value); // the next „Запази“ is a choice
      setProblem(error instanceof Error ? error.message : "Текстът не се запази. Опитай пак.");
      setSaving(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className={markdown ? "max-w-3xl" : undefined}>
        <DialogHeader>
          <DialogTitle>Промени текста</DialogTitle>
          <DialogDescription>
            {text.coloured ? "Думите между *звездички* са в цвета на сайта." : "Промяната се вижда веднага от всички."}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={save} className="grid gap-4">
          {markdown ? <Suspense fallback={<p role="status" className="flex h-48 items-center justify-center gap-2 text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" aria-hidden="true" />Отварям редактора…</p>}><MarkdownField value={text.text} onChange={setValue} /></Suspense> : <><label htmlFor={id} className="sr-only">Текст</label>
          <Textarea
            id={id}
            value={value}
            onChange={(event) => setValue(event.target.value)}
            onKeyDown={(event) => { if (event.key === "Enter" && !text.long) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }}
            rows={text.long ? 6 : 2}
            className="max-h-[55dvh] text-base"
            autoFocus
          /></>}
          {problem && <p role="alert" className="rounded-xl bg-destructive/10 px-3 py-2 text-sm font-semibold text-destructive">{problem}</p>}
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" disabled={saving || value === before}>
              {saving && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}
              {problem && saving === false && before !== text.text ? "Запази моя текст" : "Запази"}
            </Button>
            <Button type="button" variant="ghost" onClick={onClose}>Откажи</Button>
            {first && first !== value && (
              <Button type="button" variant="ghost" className="ml-auto" onClick={() => setValue(first)}>
                <RotateCcw className="h-4 w-4" aria-hidden="true" />Първоначалният текст
              </Button>
            )}
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
};

export default PencilDialog;
