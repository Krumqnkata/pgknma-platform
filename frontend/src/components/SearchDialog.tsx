import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Calendar, CircleHelp, FileText, Laugh, Loader2, Music2, Newspaper } from "lucide-react";

import { SiteArt } from "@/components/art/SiteArt";
import {
  CommandDialog,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { FittedImage } from "@/components/FittedImage";
import { globalSearch, type GlobalSearchResultKind } from "@/lib/api";
import { useIsSwitchedOff } from "@/hooks/use-shown-links";
import { useSiteContent } from "@/hooks/use-site-content";
import { HOME_ICON, menuIcon } from "@/lib/site-navigation";
import { recordAction } from "@/lib/visit-stats";

interface SearchDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** What the quick search offers besides the content; the names and the descriptions are in „Страници“. */
const PAGES = ["/", "/news", "/events", "/program", "/gallery", "/faq", "/bell-suggest", "/weekly-poll", "/meme-of-the-week", "/games", "/gamification", "/contact", "/privacy-policy", "/terms-of-service"];

const resultDetails: Record<GlobalSearchResultKind, { label: string; icon: typeof FileText }> = {
  page: { label: "Страница", icon: FileText },
  question: { label: "Въпрос", icon: CircleHelp },
  post: { label: "Публикация", icon: Newspaper },
  event: { label: "Събитие", icon: Calendar },
  song: { label: "Песен", icon: Music2 },
  meme: { label: "Меме", icon: Laugh },
};

const SearchDialog = ({ open, onOpenChange }: SearchDialogProps) => {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search.trim(), 250);
  const normalizedSearch = search.trim().toLocaleLowerCase("bg");
  const searchQuery = useQuery({
    queryKey: ["global-search", debouncedSearch],
    queryFn: () => globalSearch(debouncedSearch),
    enabled: open && debouncedSearch.length >= 2,
    staleTime: 60_000,
  });
  const { pages } = useSiteContent();
  const isOff = useIsSwitchedOff();
  const filteredPages = PAGES.filter((path) => !isOff(path)).map((path) => ({ path, name: pages[path].name, icon: path === "/" ? HOME_ICON : menuIcon({ link: path }) })).filter(({ path, name }) => (
    !normalizedSearch || `${name} ${pages[path].description} ${pages[path].text ?? ""}`.toLocaleLowerCase("bg").includes(normalizedSearch)
  ));

  // A word counts when the typing has stopped, not every letter on the way to it.
  const counted = useRef("");
  const found = (searchQuery.data?.results.length ?? 0) + filteredPages.length;
  const isSettled = open && searchQuery.isSuccess && search.trim() === debouncedSearch;
  const countSearch = useCallback(() => {
    if (!isSettled || counted.current === debouncedSearch) return;
    counted.current = debouncedSearch;
    recordAction({ kind: found ? "search" : "search_empty", detail: debouncedSearch });
  }, [isSettled, debouncedSearch, found]);
  useEffect(() => {
    const timer = window.setTimeout(countSearch, 1500);
    return () => window.clearTimeout(timer);
  }, [countSearch]);

  const handleOpenChange = (nextOpen: boolean) => {
    onOpenChange(nextOpen);
    if (!nextOpen) setSearch("");
  };

  const handleSelect = (path: string) => {
    countSearch(); // chosen before the pause was over
    const [base, hash] = path.split("#");
    navigate(base || "/");
    if (hash) requestAnimationFrame(() => { window.location.hash = `#${hash}`; });
    handleOpenChange(false);
  };

  const results = searchQuery.data?.results ?? [];
  // The server finds the pages of the site as well, also by the words inside them.
  const inResults = new Set(results.map(({ url }) => url.split("#")[0]));
  const quickPages = filteredPages.filter(({ path }) => !inResults.has(path));
  // When new results come, Enter opens the first of them, not a page that was chosen while typing.
  const rows = [...results.map((result) => `${result.kind}-${result.id}`), ...quickPages.map(({ path }) => path)];
  const [chosen, setChosen] = useState("");
  const rowsKey = rows.join("|");
  useEffect(() => { setChosen(rowsKey.split("|")[0] ?? ""); }, [rowsKey]);
  const awaitingQuery = search.trim() !== debouncedSearch;
  const showNoResults = !awaitingQuery && debouncedSearch.length >= 2
    && !searchQuery.isFetching
    && !searchQuery.isError
    && results.length === 0
    && filteredPages.length === 0;

  return (
    <CommandDialog
      open={open}
      onOpenChange={handleOpenChange}
      commandShouldFilter={false}
      commandValue={chosen}
      onCommandValueChange={setChosen}
      title="Глобално търсене"
      description="Търсене в публикации, събития, въпроси, песни, мемета и страници."
    >
      <CommandInput
        autoFocus
        placeholder="Потърсете новина, събитие, песен или страница..."
        value={search}
        onValueChange={setSearch}
      />
      <CommandList className="max-h-[min(64vh,34rem)] py-2">
        {(searchQuery.isFetching || awaitingQuery) && search.length >= 2 && (
          <div className="flex items-center gap-2 px-4 py-3 text-sm text-muted-foreground" role="status">
            <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
            Търсене в съдържанието...
          </div>
        )}

        {searchQuery.isError && (
          <div className="mx-3 my-2 rounded-xl border border-destructive/25 bg-destructive/5 px-4 py-3 text-sm text-destructive">
            Търсенето временно не е достъпно. Бързите връзки отдолу продължават да работят.
          </div>
        )}

        {showNoResults && (
          <div className="flex flex-col items-center gap-2 px-6 py-8 text-center text-sm text-muted-foreground">
            <SiteArt name="map" className="art-pop h-12 w-12" />
            <p className="font-semibold text-foreground [overflow-wrap:anywhere]">Претърсихме навсякъде за „{debouncedSearch}“, но не го намерихме.</p>
            <p>Опитайте с друга дума или по-кратко търсене.</p>
          </div>
        )}

        {!awaitingQuery && results.length > 0 && (
          <CommandGroup heading={searchQuery.data?.exact === false ? "Най-близкото, което намерихме" : "Намерено съдържание"}>
            {results.map((result) => {
              const details = resultDetails[result.kind];
              const Icon = details.icon;
              return (
                <CommandItem
                  key={`${result.kind}-${result.id}`}
                  value={`${result.kind}-${result.id}`}
                  onSelect={() => handleSelect(result.url)}
                  className="group cursor-pointer gap-3 rounded-xl py-3"
                >
                  {result.image_url ? (
                    <span className="relative h-11 w-14 shrink-0 overflow-hidden rounded-lg bg-muted">
                      <FittedImage src={result.image_url} alt="" />
                    </span>
                  ) : (
                    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="flex items-start gap-2">
                      <span className="line-clamp-2 font-semibold sm:line-clamp-1">{result.title}</span>
                      <span className="mt-px shrink-0 rounded-full bg-muted px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                        {details.label}
                      </span>
                    </span>
                    <span className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{result.description}</span>
                  </span>
                </CommandItem>
              );
            })}
          </CommandGroup>
        )}

        {quickPages.length > 0 && (
          <CommandGroup heading={normalizedSearch ? "Страници" : "Бърз достъп"}>
            {quickPages.map((page) => {
              const Icon = page.icon;
              return (
                <CommandItem
                  key={page.path}
                  value={page.path}
                  onSelect={() => handleSelect(page.path)}
                  className="cursor-pointer rounded-xl"
                >
                  <Icon className="mr-2 h-4 w-4 text-primary" aria-hidden="true" />
                  <span>{page.name}</span>
                </CommandItem>
              );
            })}
          </CommandGroup>
        )}
      </CommandList>
      <div className="flex items-center justify-between border-t bg-muted/35 px-4 py-2 text-[11px] text-muted-foreground">
        <span>Търсете в публичното съдържание</span>
        <span className="hidden sm:inline">↑↓ избор · Enter отваряне · Esc затваряне</span>
      </div>
    </CommandDialog>
  );
};

export default SearchDialog;
