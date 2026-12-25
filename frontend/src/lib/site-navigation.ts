import { CalendarDays, CalendarRange, ChartNoAxesColumn, FileText, Gamepad2, HelpCircle, Home, Images, Link2, Mail, Music2, Newspaper, Smile, Trophy, type LucideIcon } from "lucide-react";

import type { MainMenuLink } from "@/lib/site-content";

// The menu itself is in „Менюта“ in the admin (useSiteContent().menus). These are only the thin
// icons of the bar on the phone; everywhere else a link has the drawing chosen in the admin.
const ICONS: Record<string, LucideIcon> = {
  "/news": Newspaper, "/events": CalendarDays, "/program": CalendarRange, "/gallery": Images, "/bell-suggest": Music2,
  "/weekly-poll": ChartNoAxesColumn, "/meme-of-the-week": Smile, "/games": Gamepad2, "/gamification": Trophy, "/faq": HelpCircle, "/contact": Mail,
};

export const HOME_ICON = Home;
export const menuIcon = ({ link }: Pick<MainMenuLink, "link">) => ICONS[link] ?? (isSitePath(link) ? FileText : Link2);

/** A page that React draws. The admin, the valentines and the files are other parts of the server. */
export const isSitePath = (link: string) => link.startsWith("/") && !/^\/(admin|api|files|static|valentines|sitemap|hqs)(\/|$)/.test(link);

export const isNavLinkActive = (path: string, pathname: string) => {
  if (path === "/") return pathname === "/";
  if (path === "/news" && pathname.startsWith("/post/")) return true;
  return pathname === path || pathname.startsWith(`${path}/`);
};
