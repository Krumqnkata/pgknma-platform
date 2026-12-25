import { useContext, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PencilRuler, ChartNoAxesColumn, ChevronDown, LayoutDashboard, PencilLine, Plus, type LucideIcon } from "lucide-react";
import { useLocation } from "react-router-dom";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { PencilContext, type PencilRights } from "@/contexts/pencil-context";
import { apiRequest } from "@/lib/api_auth";
import { cn } from "@/lib/utils";

interface TeamBarLinks {
  edit: { label: string; title: string; url: string } | null;
  statistics: string | null;
  new: { title: string; url: string }[];
  admin: string;
  pencil?: PencilRights;
}

const HIDDEN_KEY = "pgknma-team-bar-hidden";
const wasHidden = () => { try { return localStorage.getItem(HIDDEN_KEY) === "1"; } catch { return false; } };

const PLACE = "fixed bottom-[calc(var(--site-bottom-clearance)+1rem+var(--prompt-height,0px))] left-1/2 z-40 -translate-x-1/2 print:hidden";
const PART = "flex min-h-12 min-w-12 flex-col items-center justify-center gap-0.5 rounded-xl px-2 text-[0.7rem] font-semibold leading-none text-white transition-colors hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white sm:min-h-11 sm:flex-row sm:gap-2 sm:px-3 sm:text-sm";

const Part = ({ href, icon: Icon, label, title }: { href: string; icon: LucideIcon; label: string; title: string }) => (
  <a href={href} title={title} aria-label={title} className={PART}><Icon className="h-5 w-5" aria-hidden="true" />{label}</a>
);

/** Only for the staff: from the open page straight to its form, its analysis or a new record. */
const TeamBar = () => {
  const { pathname } = useLocation();
  const [hidden, setHidden] = useState(wasHidden);
  const { on, setOn, setRights } = useContext(PencilContext);
  const { data } = useQuery({
    queryKey: ["team-bar", pathname],
    queryFn: async () => {
      const response = await apiRequest(`/api/team-bar/?${new URLSearchParams({ path: pathname })}`);
      if (!response.ok) throw new Error("Лентата за екипа не се зареди.");
      return await response.json() as TeamBarLinks;
    },
    staleTime: 5 * 60 * 1000,
    retry: false,
    enabled: !hidden,
  });

  const rights = data?.pencil;
  const canWrite = Boolean(rights && (rights.content || rights.page || rights.post));
  useEffect(() => { setRights(rights ?? null); }, [rights, setRights]);
  useEffect(() => { if (hidden) setOn(false); }, [hidden, setOn]);

  const toggle = (value: boolean) => {
    setHidden(value);
    try { localStorage.setItem(HIDDEN_KEY, value ? "1" : "0"); } catch { /* until the next page */ }
  };

  if (hidden) {
    return (
      <button type="button" onClick={() => toggle(false)} title="Лента за екипа" aria-label="Покажи лентата за екипа"
        className={`${PLACE} grid h-11 w-11 place-items-center rounded-full bg-slate-950 text-white shadow-lg ring-1 ring-white/20`}>
        <PencilLine className="h-5 w-5" aria-hidden="true" />
      </button>
    );
  }
  if (!data) return null;

  return (
    <nav aria-label="Лента за екипа" className={`${PLACE} flex items-center gap-0.5 rounded-2xl bg-slate-950 p-1 shadow-2xl ring-1 ring-white/20`}>
      {canWrite && (
        <button type="button" onClick={() => setOn(!on)} aria-pressed={on} title={on ? "Прибери молива" : "Поправяй текстовете направо тук"} className={cn(PART, on && "bg-amber-400 text-slate-950 hover:bg-amber-300")}>
          <PencilRuler className="h-5 w-5" aria-hidden="true" />{on ? "Готово" : "Молив"}
        </button>
      )}
      {data.edit && <Part href={data.edit.url} icon={PencilLine} label={data.edit.label} title={data.edit.title} />}
      {data.statistics && <Part href={data.statistics} icon={ChartNoAxesColumn} label="Анализ" title="Анализ на тази страница" />}
      {data.new.length > 0 && (
        <DropdownMenu>
          <DropdownMenuTrigger className={PART}><Plus className="h-5 w-5" aria-hidden="true" />Ново</DropdownMenuTrigger>
          <DropdownMenuContent side="top" sideOffset={10}>
            <DropdownMenuLabel>Създай</DropdownMenuLabel>
            {data.new.map(({ title, url }) => <DropdownMenuItem key={url} asChild className="min-h-10"><a href={url}>{title}</a></DropdownMenuItem>)}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
      {!data.edit && <Part href={data.admin} icon={LayoutDashboard} label="Админ" title="Към админ панела" />}
      <button type="button" onClick={() => toggle(true)} title="Скрий лентата" aria-label="Скрий лентата за екипа" className={`${PART} !min-w-9 !px-1.5`}>
        <ChevronDown className="h-5 w-5" aria-hidden="true" />
      </button>
    </nav>
  );
};

export default TeamBar;
