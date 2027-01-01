import { lazy, Suspense, useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { SiteText } from "@/components/pencil/SiteText";
import { SiteLink } from "@/components/SiteLink";
import { useSiteContent } from "@/hooks/use-site-content";
import { Button } from "@/components/ui/button";
import { NavLink } from "@/components/NavLink";
import { useAuth } from "@/hooks/use-auth";
import { useAccessibility } from "@/hooks/use-accessibility";
import { useSettings } from "@/hooks/use-settings";
import SafePart from "@/components/SafePart";
import SeasonalLogo from "@/components/SeasonalLogo";
import { UserDropdown } from "@/components/UserDropdown";
import AccessibilityWidget from "@/components/AccessibilityWidget";
import ThemeSelector from "@/components/ThemeSelector";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { loginPath } from "@/lib/auth-paths";
import { useShownLinks } from "@/hooks/use-shown-links";
import { isNavLinkActive } from "@/lib/site-navigation";
import { cn } from "@/lib/utils";
import { SiteArt } from "@/components/art/SiteArt";

const desktopLinkClass = "relative inline-flex h-10 items-center rounded-full px-3.5 text-sm font-semibold text-white transition-colors hover:bg-[hsl(var(--header-hover))] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/70";
const chosenLinkClass = "bg-[hsl(var(--header-pill))]";

const DesktopNavigation = () => {
  const { pathname } = useLocation();
  const links = useShownLinks(useSiteContent().menus.main);
  const headerLinks = links.filter(({ place }) => place === "top");
  const headerMoreLinks = links.filter(({ place }) => place !== "top");
  const moreActive = headerMoreLinks.some(({ link }) => isNavLinkActive(link, pathname));

  return (
    <ul className="hidden min-w-0 items-center gap-0.5 lg:flex">
      {headerLinks.map(({ link, index }) => {
        const active = isNavLinkActive(link, pathname);
        return (
          <li key={link}>
            <SiteLink
              to={link}
              aria-current={active ? "page" : undefined}
              className={cn(desktopLinkClass, active && chosenLinkClass)}
            >
              <SiteText doc="menus" at={["main", index, "label"]} />
            </SiteLink>
          </li>
        );
      })}
      {headerMoreLinks.length > 0 && <li>
        <DropdownMenu>
          <DropdownMenuTrigger className={cn(desktopLinkClass, "gap-1 data-[state=open]:bg-[hsl(var(--header-pill))]", moreActive && chosenLinkClass)}>
            Още
            <ChevronDown className="h-4 w-4 opacity-80" aria-hidden="true" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" sideOffset={10} className="grid w-[30rem] grid-cols-2 gap-1 rounded-2xl p-2">
            {headerMoreLinks.map(({ label, link, art }) => (
              <DropdownMenuItem key={link} asChild className="cursor-pointer rounded-xl p-0">
                <SiteLink
                  to={link}
                  aria-current={isNavLinkActive(link, pathname) ? "page" : undefined}
                  className={cn("flex items-center gap-3 px-3 py-2.5 text-sm font-medium", isNavLinkActive(link, pathname) && "bg-accent text-primary")}
                >
                  <SiteArt name={art} className="h-9 w-9" />
                  {label}
                </SiteLink>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </li>}
    </ul>
  );
};

const Header = () => {
  const [searchOpen, setSearchOpen] = useState(false);
  const { isAuthenticated, sessionExpired, dismissSessionExpired } = useAuth();
  const { pathname, search, hash } = useLocation();
  const isAuthPage = pathname === "/login" || pathname === "/register";
  const { settings } = useSettings();
  const { reduceMotion } = useAccessibility();
  const headerLogo = settings?.header_logo ?? null;
  const greeting = headerLogo?.greeting ?? "";
  const effect = !reduceMotion && headerLogo && headerLogo.effect !== "none" ? headerLogo.effect : null;

  useEffect(() => {
    const openSearch = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener("keydown", openSearch);
    return () => window.removeEventListener("keydown", openSearch);
  }, []);

  // A protected page sends the visitor to /login, which already asks them to sign in again.
  useEffect(() => {
    if (sessionExpired && isAuthPage) dismissSessionExpired();
  }, [dismissSessionExpired, isAuthPage, sessionExpired]);

  return (
    <header className="sticky top-0 z-40 w-full border-b border-white/10 bg-[hsl(var(--header-background)/0.96)] pt-[env(safe-area-inset-top,0px)] text-[hsl(var(--header-foreground))] shadow-sm backdrop-blur-md">
      {effect && (
        <SafePart>
          <Suspense fallback={null}>
            <SeasonalEffect effect={effect} />
          </Suspense>
        </SafePart>
      )}
      <nav aria-label="Горна навигация" className="container relative mx-auto flex h-[var(--site-header-height)] items-center justify-between gap-2 px-2 sm:px-4">
        <div className="flex min-w-0 items-center gap-4 xl:gap-8">
          <NavLink
            to="/"
            className="flex shrink-0 items-center gap-3 transition-opacity hover:opacity-80"
            aria-label={greeting ? `ПГКНМА Блог — начало. ${greeting}` : "ПГКНМА Блог — начало"}
            title={greeting || undefined}
          >
            <SeasonalLogo logo={headerLogo} />
          </NavLink>
          <DesktopNavigation />
        </div>

        <div className="site-header-actions flex shrink-0 items-center gap-0 sm:gap-1 md:gap-2">
          <Button type="button" variant="ghost" className="w-10 gap-2 rounded-full px-0 text-white hover:bg-[hsl(var(--header-hover))] hover:text-white md:w-auto md:border md:border-white/10 md:px-3 lg:w-10 lg:px-0 xl:w-auto xl:px-3" onClick={() => setSearchOpen(true)} aria-label="Отворете глобалното търсене">
            <SiteArt name="magnifier" className="!size-6 drop-shadow-sm" />
            <span className="hidden text-sm md:inline lg:hidden xl:inline">Търсене</span>
            <kbd className="hidden rounded border border-white/15 bg-white/10 px-1.5 py-0.5 text-[10px] font-medium text-white xl:inline">Ctrl K</kbd>
          </Button>
          <AccessibilityWidget />
          <ThemeSelector />
          <SafePart>
            <Suspense fallback={<div className="h-10 w-10" aria-hidden="true" />}>
              <NotificationBell />
            </Suspense>
          </SafePart>
          {isAuthenticated ? (
            <UserDropdown />
          ) : (
            <Button asChild variant="ghost" size="icon" className="rounded-full transition-transform hover:scale-105 hover:bg-white/10">
              <Link to={loginPath(`${pathname}${search}${hash}`)} aria-label="Вход в профила">
                <SiteArt name="person" className="!size-7 drop-shadow-sm" />
              </Link>
            </Button>
          )}
        </div>
      </nav>
      {greeting && (
        // On wide screens the greeting sits under the logo; narrower screens get this slim strip.
        <p aria-hidden="true" className="site-header-greeting relative flex h-[var(--header-greeting-height)] items-center justify-center border-t border-white/10 px-4 text-xs font-semibold tracking-wide text-white xl:hidden">
          <span className="truncate">{greeting}</span>
        </p>
      )}

      <Suspense fallback={null}>
        {searchOpen && <SafePart><SearchDialog open onOpenChange={setSearchOpen} /></SafePart>}
        {sessionExpired && !isAuthPage && <SafePart><SessionExpiredDialog /></SafePart>}
      </Suspense>
    </header>
  );
};

export default Header;

const NotificationBell = lazy(() => import("@/components/NotificationBell"));
const SessionExpiredDialog = lazy(() => import("@/components/auth/SessionExpiredDialog"));
const SearchDialog = lazy(() => import("@/components/SearchDialog"));
const SeasonalEffect = lazy(() => import("@/components/SeasonalEffect"));
