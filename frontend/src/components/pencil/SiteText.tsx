import { Pencil } from "@/components/pencil/Pencil";
import { useSiteContent } from "@/hooks/use-site-content";
import { textAt, type SiteDocument, type TextPath } from "@/lib/site-content";

/** „Последни *новини*“: the words between the stars are in the colour of the site. */
export const Coloured = ({ text, className = "text-primary" }: { text: string; className?: string }) => (
  <>{text.split(/\*([^*]+)\*/).map((part, index) => (index % 2 ? <span key={index} className={className}>{part}</span> : part))}</>
);

interface SiteTextProps {
  doc: SiteDocument;
  /** The key of the text, or the way to it in a list: ["questions", 3, "answer"]. */
  at: string | TextPath;
  long?: boolean;
  /** The classes of the words between *stars*; without it the stars are shown as they are. */
  colour?: string;
}

/** A text from „Текстове на сайта“ in the admin. */
export const SiteText = ({ doc, at, long, colour }: SiteTextProps) => {
  const path = Array.isArray(at) ? at : [at];
  const text = textAt(useSiteContent(), doc, path);
  return (
    <Pencil target={`content:${doc}`} path={path} text={text} long={long} coloured={Boolean(colour)}>
      {colour ? <Coloured text={text} className={colour} /> : text}
    </Pencil>
  );
};
