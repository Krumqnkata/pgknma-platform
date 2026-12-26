import { useMemo, useState } from "react";
import Lightbox from "yet-another-react-lightbox";
import Counter from "yet-another-react-lightbox/plugins/counter";
import Fullscreen from "yet-another-react-lightbox/plugins/fullscreen";
import Zoom from "yet-another-react-lightbox/plugins/zoom";
import "yet-another-react-lightbox/styles.css";
import "yet-another-react-lightbox/plugins/counter.css";
import { ArrowRight, FileArchive, FileSpreadsheet, FileText } from "lucide-react";

import { FittedImage } from "@/components/FittedImage";
import MarkdownRenderer from "@/components/MarkdownRenderer";
import { PostVideos } from "@/components/news/PostVideos";
import { PageForm } from "@/components/pages/PageForm";
import { Countdown, PlaceMap } from "@/components/pages/PageParts";
import { Pencil } from "@/components/pencil/Pencil";
import { SiteLink } from "@/components/SiteLink";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import type { PageBlock, SitePage } from "@/lib/api";
import { cn } from "@/lib/utils";

const fileSize = (bytes: number) => (bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`);

const fileIcon = (url: string) => {
  if (/\.(xlsx?|csv)$/i.test(url)) return <FileSpreadsheet className="h-6 w-6 text-green-500" aria-hidden="true" />;
  if (/\.(zip|rar|7z)$/i.test(url)) return <FileArchive className="h-6 w-6 text-gray-500" aria-hidden="true" />;
  return <FileText className={cn("h-6 w-6", /\.pdf$/i.test(url) ? "text-red-500" : "text-blue-500")} aria-hidden="true" />;
};

const Images = ({ items }: { items: Extract<PageBlock, { type: "images" }>["items"] }) => {
  const [open, setOpen] = useState(-1);
  const slides = useMemo(() => items.map(({ url, text }) => ({ src: url, alt: text })), [items]);
  const alone = items.length === 1;

  return (
    <>
      <div className={cn("grid gap-4", !alone && "sm:grid-cols-2", items.length > 2 && "md:grid-cols-3")}>
        {items.map(({ id, url, thumbnail, text }, index) => (
          <figure key={`${id}-${index}`}>
            <button
              type="button"
              onClick={() => setOpen(index)}
              aria-label={`Отвори снимка ${index + 1}${text ? `: ${text}` : ""}`}
              className={cn("group relative block w-full cursor-pointer overflow-hidden rounded-2xl border border-border/60 bg-muted shadow-sm transition-shadow hover:shadow-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring", !alone && "aspect-[4/3]")}
            >
              {alone
                ? <img src={url} alt={text} loading="lazy" decoding="async" className="mx-auto block max-h-[80svh] w-auto max-w-full" />
                : <FittedImage src={thumbnail} alt={text} loading="lazy" decoding="async" className="transition-transform duration-300 group-hover:scale-105 motion-reduce:transform-none" />}
            </button>
            {text && <figcaption className="mt-2 text-center text-sm text-muted-foreground">{text}</figcaption>}
          </figure>
        ))}
      </div>
      <Lightbox open={open >= 0} close={() => setOpen(-1)} index={Math.max(open, 0)} slides={slides} carousel={{ preload: 1 }} plugins={[Zoom, Fullscreen, Counter]} className="z-50" />
    </>
  );
};

/** A text inside a card: without the big gap above its first line. */
const INSIDE = "prose max-w-none break-words prose-a:text-primary dark:prose-invert [&>:first-child]:mt-0 [&>:last-child]:mb-0";

/** The blocks of a page from the admin (backend/blog/site_pages.py). */
export const PageBlocks = ({ page, preview = false, from = 0, to = page.blocks.length }: { page: SitePage; preview?: boolean; from?: number; to?: number }) => (
  <div className="space-y-10">
    {page.blocks.map((block, index) => {
      if (index < from || index >= to) return null; // the place in the whole list is what the pencil knows a text by
      // A text in a block or in one of its rows, for the pencil.
      const words = (text: string, ...path: (string | number)[]) => <Pencil target={`page:${page.id}`} path={["blocks", index, ...path]} text={text}>{text}</Pencil>;
      const lines = (text: string, ...path: (string | number)[]) => <Pencil target={`page:${page.id}`} path={["blocks", index, ...path]} text={text} long>{text}</Pencil>;
      const reading = (text: string, ...path: (string | number)[]) => <Pencil target={`page:${page.id}`} path={["blocks", index, ...path]} text={text} markdown block><MarkdownRenderer content={text} className={INSIDE} /></Pencil>;
      switch (block.type) {
        case "text":
          return (
            <div key={index} className="mx-auto max-w-[70ch] font-reading">
              <Pencil target={`page:${page.id}`} path={["blocks", index, "text"]} text={block.text} markdown block><MarkdownRenderer content={block.text} /></Pencil>
            </div>
          );
        case "images":
          return <Images key={index} items={block.items} />;
        case "video":
          return <div key={index} className="[&>section]:mt-0 [&>section>h2]:sr-only"><PostVideos videos={block.items} postTitle={page.title} /></div>;
        case "files":
          return (
            <ul key={index} className="mx-auto max-w-3xl space-y-3">
              {block.items.map(({ id, url, name, size }) => (
                <li key={id}>
                  <a href={url} target="_blank" rel="noopener noreferrer" className="flex min-w-0 items-center gap-3 rounded-2xl border border-border/70 bg-card p-4 shadow-sm transition-[border-color,box-shadow] hover:border-primary/40 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                    <span className="shrink-0">{fileIcon(url)}</span>
                    <span className="min-w-0 flex-1 font-semibold [overflow-wrap:anywhere]">{name}</span>
                    {size > 0 && <span className="shrink-0 text-sm text-muted-foreground">{fileSize(size)}</span>}
                  </a>
                </li>
              ))}
            </ul>
          );
        case "button":
          return (
            <div key={index} className="text-center">
              <Button asChild size="lg" className="h-auto min-h-14 whitespace-normal rounded-2xl px-8 py-3 text-lg font-bold">
                <SiteLink to={block.link}>
                  <Pencil target={`page:${page.id}`} path={["blocks", index, "label"]} text={block.label}>{block.label}</Pencil>
                  <ArrowRight className="h-5 w-5" aria-hidden="true" />
                </SiteLink>
              </Button>
            </div>
          );
        case "columns":
          return (
            <div key={index} className={cn("grid gap-5 sm:grid-cols-2", block.rows.length > 2 && "lg:grid-cols-3")}>
              {block.rows.map(({ title, picture, text }, place) => (
                <div key={place} className="min-w-0 overflow-hidden rounded-3xl border border-border/70 bg-card shadow-sm">
                  {picture && <span className="relative block aspect-[16/10] overflow-hidden bg-muted"><FittedImage src={picture} alt="" loading="lazy" decoding="async" /></span>}
                  <div className="p-5 sm:p-6">
                    {title && <h2 className="mb-2 text-xl font-bold">{words(title, "rows", place, "title")}</h2>}
                    {text && reading(text, "rows", place, "text")}
                  </div>
                </div>
              ))}
            </div>
          );
        case "questions":
          return (
            <section key={index} className="mx-auto max-w-3xl">
              {block.title && <h2 className="mb-4 text-2xl font-bold">{words(block.title, "title")}</h2>}
              <Accordion type="multiple" className="space-y-2">
                {block.rows.map(({ question, answer }, place) => (
                  <AccordionItem key={place} value={String(place)} className="rounded-2xl border border-border/70 bg-card px-5 shadow-sm">
                    <AccordionTrigger className="py-4 text-left text-base font-semibold hover:no-underline">{words(question, "rows", place, "question")}</AccordionTrigger>
                    <AccordionContent className="pb-5">{reading(answer, "rows", place, "answer")}</AccordionContent>
                  </AccordionItem>
                ))}
              </Accordion>
            </section>
          );
        case "timeline":
          return (
            <ol key={index} className="mx-auto max-w-3xl">
              {block.rows.map(({ when, title, text }, place) => (
                <li key={place} className="relative pb-8 pl-9 last:pb-0 before:absolute before:bottom-0 before:left-[0.6875rem] before:top-2 before:w-0.5 before:bg-border last:before:hidden">
                  <span className="absolute left-0 top-1 h-6 w-6 rounded-full border-4 border-background bg-primary ring-2 ring-primary/30" aria-hidden="true" />
                  <p className="text-sm font-bold text-primary">{words(when, "rows", place, "when")}</p>
                  <h3 className="mt-0.5 text-lg font-bold">{words(title, "rows", place, "title")}</h3>
                  {text && <p className="mt-1 whitespace-pre-line leading-relaxed text-muted-foreground">{lines(text, "rows", place, "text")}</p>}
                </li>
              ))}
            </ol>
          );
        case "people":
          return (
            <ul key={index} className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,13rem),1fr))] justify-center gap-5">
              {block.rows.map(({ name, role, picture, text }, place) => (
                <li key={place} className="mx-auto w-full max-w-sm rounded-3xl border border-border/70 bg-card p-6 text-center shadow-sm">
                  <span className="relative mx-auto mb-4 flex h-24 w-24 items-center justify-center overflow-hidden rounded-full bg-primary/10 text-3xl font-bold text-primary">
                    {picture ? <img src={picture} alt="" loading="lazy" decoding="async" className="h-full w-full object-cover" /> : <span aria-hidden="true">{name.trim()[0]?.toUpperCase()}</span>}
                  </span>
                  <h3 className="text-lg font-bold">{words(name, "rows", place, "name")}</h3>
                  {role && <p className="text-sm font-semibold text-primary">{words(role, "rows", place, "role")}</p>}
                  {text && <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-muted-foreground">{lines(text, "rows", place, "text")}</p>}
                </li>
              ))}
            </ul>
          );
        case "countdown":
          return <Countdown key={index} title={block.title} date={block.date} after={block.after} />;
        case "map":
          return block.place ? <PlaceMap key={index} place={block.place} /> : null;
        case "form":
          return <PageForm key={block.key} form={block} path={page.path} preview={preview} />;
        default:
          return null; // a kind from a newer version of the site
      }
    })}
  </div>
);
