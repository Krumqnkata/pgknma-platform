/**
 * The texts, menus and page titles of the site. What is on the site when nobody has changed anything
 * is in backend/blog/site_content.json; the admin („Сайт“) keeps only the changes and the server
 * sends them. Read them with `useSiteContent()`, and show them with `<SiteText>`, so that the pencil
 * of the staff works on them.
 */
import type { SiteArtName } from "@/components/art/SiteArt";
import file from "@site-content";

/** `hidden`: the page behind it is a draft now, or its day has not come or has passed. */
export interface MenuLink { label: string; link: string; hidden?: boolean }
export interface MainMenuLink extends MenuLink { art: SiteArtName; place: "top" | "more"; phone: boolean }
export interface TeamMember { name: string; role: string; picture: string; github: string; skills: string[] }
export interface FaqEntry { id?: string; question: string; answer: string }
export interface PageTexts {
  /** In the browser tab, in Google and on the map of the site. */
  name: string;
  description: string;
  picture: string;
  /** What the page itself shows on top; not every page has it. */
  label?: string;
  title?: string;
  text?: string;
}
export type NoticeTone = "info" | "good" | "warn" | "urgent";
export type HomeSection = "news" | "events" | "meme" | "gallery" | "benefits" | "final";
export type TVSection = "songs" | "memes" | "poll" | "events";
export type JokeKind = keyof File["jokes"];

type File = typeof file;
type WithArt<T> = Omit<T, "art"> & { art: SiteArtName };

export interface SiteContent extends Omit<File, "notice" | "home" | "menus" | "faq" | "team" | "lessons" | "tv" | "pages" | "off"> {
  notice: Omit<File["notice"], "tone"> & { tone: NoticeTone };
  home: Omit<File["home"], "sections" | "benefits" | "welcome_steps"> & {
    sections: { key: HomeSection; visible: boolean }[];
    benefits: WithArt<File["home"]["benefits"][number]>[];
    welcome_steps: WithArt<File["home"]["welcome_steps"][number]>[];
  };
  menus: { main: MainMenuLink[]; quick: MenuLink[]; resources: MenuLink[] };
  faq: Omit<File["faq"], "questions"> & { questions: FaqEntry[] };
  team: Omit<File["team"], "members"> & { members: TeamMember[] };
  /** When each lesson is: „08:00“. The shortened ones are only for their days („2027-02-05“). */
  lessons: Omit<File["lessons"], "short" | "short_days"> & { short: File["lessons"]["times"]; short_days: { day: string; until: string }[] };
  tv: Omit<File["tv"], "sections"> & { sections: { key: TVSection; visible: boolean }[] };
  pages: Record<string, PageTexts>;
  /** The pages that are switched off from „Страници“. */
  off: { pages: string[] };
}

export type SiteDocument = keyof SiteContent;
export type SiteChanges = Partial<Record<SiteDocument, Record<string, unknown>>>;
export type TextPath = (string | number)[];

export const DEFAULT_CONTENT = file as unknown as SiteContent;
export const SITE_DOCUMENTS = Object.keys(DEFAULT_CONTENT) as SiteDocument[];

/** The file with the changes over it. A list is changed as a whole, the texts one by one. */
export const mergeContent = (changes: SiteChanges, hidden: string[] = []): SiteContent => {
  const merged = { ...DEFAULT_CONTENT } as Record<SiteDocument, unknown>;
  for (const name of SITE_DOCUMENTS) { // something from a newer version of the site is left out
    const change = changes[name];
    if (!change) continue;
    const whole = DEFAULT_CONTENT[name] as Record<string, unknown>;
    merged[name] = name === "pages"
      ? Object.fromEntries(Object.entries(DEFAULT_CONTENT.pages).map(([path, page]) => [path, { ...page, ...(change[path] as object) }]))
      : { ...whole, ...change };
  }
  if (hidden.length) {
    merged.menus = Object.fromEntries(Object.entries(merged.menus as SiteContent["menus"]).map(([name, rows]) => (
      [name, (rows as MenuLink[]).map((row) => (hidden.includes(row.link) ? { ...row, hidden: true } : row))]
    )));
  }
  return merged as unknown as SiteContent;
};

/** The links of a menu that lead somewhere now, with their place in it for the pencil. */
export const shownLinks = <T extends MenuLink>(rows: T[]) => rows.map((row, index) => ({ ...row, index })).filter((row) => !row.hidden);

export const textAt = (content: SiteContent, name: SiteDocument, path: TextPath): string => {
  let part: unknown = content[name];
  for (const step of path) part = (part as Record<string | number, unknown> | undefined)?.[step];
  return typeof part === "string" ? part : "";
};

/** „Последни *новини*“ without the marks for the colour. */
export const withoutColour = (text: string) => text.replace(/\*([^*]+)\*/g, "$1");

export const phoneLink = (phone: string) => `tel:${phone.replace(/[^\d+]/g, "")}`;
