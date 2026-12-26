import { lazy, Suspense, useContext, useId, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, History, Loader2, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { ToastAction } from "@/components/ui/toast";
import { toast } from "@/components/ui/use-toast";
import { SiteContentContext } from "@/contexts/site-content-context";
import type { PencilText } from "@/contexts/pencil-context";
import { changeWithPencil, getEarlierTexts, PencilConflict } from "@/lib/api";
import { formatSiteDateTime } from "@/lib/date-time";
import { DEFAULT_CONTENT, textAt, type SiteDocument } from "@/lib/site-content";

const MarkdownField = lazy(() => import("@/components/pencil/MarkdownField"));

/** The beginning of a longer text is the same every time, so the list shows what was changed in it. */
const LONG = 200;

/** What stood here before the last changes; a click puts it in the field, and „Запази“ brings it back. */
const EarlierTexts = ({ text, now, onChoose }: { text: PencilText; now: string; onChoose: (value: string) => void }) => {
  const [open, setOpen] = useState(false);
  const { data, error } = useQuery({
    queryKey: ["earlier-texts", text.target, text.path], queryFn: () => getEarlierTexts(text.target, text.path), enabled: open, staleTime: 0, gcTime: 0,
  });
  return (
    <details className="group rounded-xl border border-border" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-xl px-3 text-sm font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
        <History className="h-4 w-4" aria-hidden="true" />Предишни текстове
        <ChevronDown className="ml-auto h-4 w-4 transition-transform group-open:rotate-180 motion-reduce:transition-none" aria-hidden="true" />
      </summary>
      {error ? <p role="alert" className="px-3 pb-3 text-sm text-destructive">{error.message}</p> : !data ? <p role="status" className="px-3 pb-3 text-sm text-muted-foreground">Зареждам…</p> : data.length === 0 ? (
        <p className="px-3 pb-3 text-sm text-muted-foreground">Няма. Пазят се последните 10 промени, до 90 дни.</p>
      ) : (
        <ul className="max-h-56 divide-y divide-border overflow-y-auto border-t border-border">
          {data.map(({ when, who, text: earlier, gone, came }) => (
            <li key={when}>
              <button type="button" aria-pressed={now === earlier} onClick={() => onChoose(earlier)} className="block w-full px-3 py-2.5 text-left hover:bg-muted focus-visible:bg-muted focus-visible:outline-none aria-pressed:bg-primary/10">
                <span className="block text-xs text-muted-foreground">До {formatSiteDateTime(when)}{who && `, после го смени ${who}`}</span>
                {earlier.length > LONG && (gone || came) ? (
                  <span className="block break-words text-sm">
                    {gone && <del className="block text-destructive"><span className="sr-only">Махнато: </span>{gone}</del>}
                    {came && <ins className="block text-primary no-underline"><span className="sr-only">Добавено: </span>+ {came}</ins>}
                  </span>
                ) : <span className="line-clamp-3 whitespace-pre-line break-words text-sm">{earlier || "(празно)"}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
};

/** One text of the site, opened with the pencil. */
const PencilDialog = ({ text, waits = false, onClose }: { text: PencilText; waits?: boolean; onClose: () => void }) => {
  const id = useId();
  const queryClient = useQueryClient();
  const { refresh } = useContext(SiteContentContext);
  const [before, setBefore] = useState(text.text);
  const [value, setValue] = useState(text.text);
  const [start, setStart] = useState({ text: text.text, times: 0 }); // the big editor reads its text once, so an earlier one opens it again
  const [problem, setProblem] = useState("");
  const [saving, setSaving] = useState(false);

  const [kind, key] = text.target.split(":");
  // A row of a list can be a new one, so only the texts that stand alone go back to the first one.
  const first = kind === "content" && (text.path.length === 1 || key === "pages") ? textAt(DEFAULT_CONTENT, key as SiteDocument, text.path) : "";
  const { markdown } = text;

  const change = async (from: string, to: string) => {
    const kept = await changeWithPencil({ target: text.target, path: text.path, before: from, value: to });
    if (kind === "content") await refresh();
    else await queryClient.invalidateQueries({ predicate: ({ queryKey }) => ["post", "posts", "page", "page-around"].includes(String(queryKey[0])) });
    return kept;
  };

  const undo = async (now: string) => {
    try {
      await change(now, before);
      toast({ title: "Върнато", description: "На сайта пак е предишният текст." });
    } catch (error) {
      toast({ title: "Не се върна", description: error instanceof Error ? error.message : "Опитай пак.", variant: "destructive" });
    }
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setProblem("");
    try {
      const { value: now, waiting } = await change(before, value);
      if (waiting) toast({ title: "Чака одобрение", description: "Щом редактор го одобри, новият текст излиза на сайта. Дотогава остава старият.", duration: 10_000 });
      else toast({
        title: "Запазено", description: "Новият текст вече е на сайта.", duration: 10_000,
        action: <ToastAction altText="Върни предишния текст" onClick={() => void undo(now)}>Върни</ToastAction>,
      });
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
            {text.coloured ? "Думите между *звездички* са в цвета на сайта." : waits ? "Публикацията е одобрена, затова промяната първо чака редактор." : "Промяната се вижда веднага от всички."}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={save} className="grid min-w-0 grid-cols-1 gap-4">
          {markdown ? <Suspense fallback={<p role="status" className="flex h-48 items-center justify-center gap-2 text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" aria-hidden="true" />Отварям редактора…</p>}><MarkdownField key={start.times} value={start.text} onChange={setValue} /></Suspense> : <><label htmlFor={id} className="sr-only">Текст</label>
          <Textarea
            id={id}
            value={value}
            onChange={(event) => setValue(event.target.value)}
            onKeyDown={(event) => { if (event.key === "Enter" && !text.long) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }}
            rows={text.long ? 6 : 2}
            className="max-h-[55dvh] text-base"
            autoFocus
          /></>}
          <EarlierTexts text={text} now={value} onChoose={(earlier) => { setValue(earlier); setStart(({ times }) => ({ text: earlier, times: times + 1 })); }} />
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
