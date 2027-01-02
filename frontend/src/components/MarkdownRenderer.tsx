import React from 'react';
import { CalendarClock, CircleAlert, Lightbulb, type LucideIcon } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { ExternalContent } from "@/components/ExternalContent";
import { LinkedVideo } from '@/components/LinkedVideo';
import { SiteLink } from '@/components/SiteLink';
import { Button } from '@/components/ui/button';
import hljs from '@/lib/syntax-highlighter';
import { cn } from '@/lib/utils';
import { BUTTON_LINK, calloutKind, CALLOUTS, VIDEO_LINK, videoFrom, type CalloutKind } from '@/lib/video-links';

interface HtmlNode { type: string; tagName?: string; value?: string; properties?: Record<string, unknown>; children?: HtmlNode[] }

/**
 * A text is written by one person and opened by another, also next to the forms of the admin, so it keeps only
 * what is on these lists: everything else is left out, not only what is known to be bad.
 */
const TAGS = new Set(("a abbr address article aside audio b bdi bdo blockquote br caption center cite code col colgroup data dd del "
  + "details dfn div dl dt em figcaption figure footer h1 h2 h3 h4 h5 h6 header hr i iframe img ins kbd li mark ol p pre q rp rt "
  + "ruby s samp section small source span strike strong sub summary sup table tbody td tfoot th thead time tr tt u ul var video wbr").split(" "));
/** Left out together with what is inside: it runs, collects what is typed, draws its own links, or is one of our names from withThings. */
const DROPPED = new Set(("script style link meta base object embed applet template form input button select textarea option optgroup "
  + "math noscript noembed frame frameset title head xmp plaintext portal dialog map area param canvas "
  + "linked-video linked-button coloured-box").split(" "));
const EVERYWHERE = new Set(["title", "lang", "dir", "align", "ariaLabel", "ariaHidden", "ariaDescribedBy"]);
const OWN: Record<string, string[]> = {
  a: ["href", "target", "dataFootnoteRef", "dataFootnoteBackref"],
  img: ["src", "alt", "width", "height", "loading", "decoding"],
  iframe: ["src", "width", "height", "allow", "allowFullScreen", "frameBorder", "scrolling", "referrerPolicy", "loading", "allowTransparency"],
  video: ["src", "poster", "controls", "width", "height", "preload", "loop", "muted", "playsInline"],
  audio: ["src", "controls", "preload", "loop", "muted"],
  source: ["src", "type", "media"],
  td: ["colSpan", "rowSpan"], th: ["colSpan", "rowSpan", "scope"], col: ["span", "width"], colgroup: ["span", "width"],
  table: ["width", "border", "cellPadding", "cellSpacing"], ol: ["start", "reversed", "type"], li: ["value"],
  time: ["dateTime"], data: ["value"], q: ["cite"], blockquote: ["cite"], del: ["cite", "dateTime"], ins: ["cite", "dateTime"],
  details: ["open"], section: ["dataFootnotes"],
};
/** The classes of code blocks and footnotes; a class like „fixed inset-0“ would put a text over the whole page. */
const CLASS = /^(language-[\w+#-]+|footnotes|sr-only|data-footnote-backref|contains-task-list|task-list-item)$/;
/** Footnotes of Markdown; an own id could take the name of something of the page. */
const ID = /^(user-content-|footnote-label$)/;
/**
 * So an id that a text gives gets a prefix, and the links to it follow (toOwnAnchor). Not the one of the footnotes:
 * an animation that starts on „plam.click“ reads a „-“ as „that much later“ and would never start.
 */
const ANCHOR = "[\\p{L}][\\p{L}\\p{N}_-]{0,60}";
const OWN_ID = new RegExp(`^${ANCHOR}$`, "u");
const ownId = (id: string) => `user_content_${id}`;
const keptId = (id: string) => (ID.test(id) ? id : OWN_ID.test(id) ? ownId(id) : null);
const toOwnAnchor = (address: unknown) => {
  const hash = /^#(.+)$/.exec(String(address))?.[1];
  if (!hash) return address;
  let anchor = hash;
  try { anchor = decodeURIComponent(hash); } catch { /* as written */ }
  return !ID.test(anchor) && OWN_ID.test(anchor) ? `#${ownId(anchor)}` : address;
};
/** A frame shows its site, but cannot take the reader away from ours. */
const FRAME_RULES = 'allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox allow-forms allow-presentation';
const FRAME_NAMES: [RegExp, string][] = [[/youtu/, 'Видео от YouTube'], [/instagram/, 'Публикация от Instagram'], [/facebook/, 'Публикация от Facebook'], [/tiktok/, 'Видео от TikTok'], [/google\.[a-z]+\/maps|maps\.google/, 'Карта']];

/** The scheme of an address as the browser reads it (it skips spaces and control characters), or null for an address on this site. */
const schemeOf = (address: unknown) => {
  const bare = [...String(address ?? "")].filter((character) => {
    const code = character.charCodeAt(0);
    return code > 0x20 && (code < 0x7f || code > 0x9f);
  }).join("");
  const colon = bare.indexOf(":");
  const end = bare.search(/[/?#]/);
  return colon > 0 && (end === -1 || colon < end) ? bare.slice(0, colon).toLowerCase() : null;
};
const isLink = (address: unknown) => ["http", "https", "mailto", "tel", null].includes(schemeOf(address));
const isPicture = (address: unknown) => ["https", null].includes(schemeOf(address));
const isHttps = (address: unknown) => schemeOf(address) === "https";
const SAFE_ADDRESS: Record<string, (address: unknown) => boolean> = { href: isLink, cite: isLink, src: isPicture, poster: isPicture };

/**
 * A style may colour and arrange a text, but not lift it over the rest of the page. Only a frame may sit on its
 * place in a box, as in the code YouTube gives („position: relative“ around, „absolute; top: 0“ on the frame).
 */
const OFFSETS = /^(top|right|bottom|left|inset(-[a-z-]+)?)$/;
const safeStyle = (style: unknown, tag: string) => String(style ?? "").split(";").map((part) => part.trim()).filter((part) => {
  const colon = part.indexOf(":");
  if (colon < 1) return false;
  const name = part.slice(0, colon).trim().toLowerCase();
  const value = part.slice(colon + 1).trim().toLowerCase();
  if (/url\s*\(|expression|javascript:|@import|\\|behavior|binding/.test(`${name}:${value}`)) return false;
  if (name === "position") return value === "relative" || value === "static" || (value === "absolute" && tag === "iframe");
  if (OFFSETS.test(name) || /^(transform|translate|rotate|scale)$/.test(name)) return tag === "iframe";
  if (name.startsWith("overflow")) return tag !== "svg"; // a drawing stays inside its own box
  return name !== "z-index";
}).join("; ");

const allowedProperties = (tag: string, properties: Record<string, unknown>) => {
  const kept: Record<string, unknown> = {};
  const own = OWN[tag] ?? [];
  for (const [name, value] of Object.entries(properties)) {
    if (name === "className") {
      const classes = (Array.isArray(value) ? value : String(value).split(/\s+/)).map(String).filter((one) => CLASS.test(one));
      if (classes.length) kept.className = classes;
    } else if (name === "id") {
      const id = keptId(String(value));
      if (id) kept.id = id;
    } else if (name === "style") {
      const style = safeStyle(value, tag);
      if (style) kept.style = style;
    } else if (EVERYWHERE.has(name) || own.includes(name)) {
      if (!SAFE_ADDRESS[name] || SAFE_ADDRESS[name](value)) kept[name] = name === "href" ? toOwnAnchor(value) : value;
    }
  }
  return kept;
};

/**
 * A drawing in a text, like the cake of „Блогът стана на 1 година“: shapes, words, pictures, links and animations of
 * how it looks. Left out with what is inside: HTML in it (foreignObject), scripts, styles and everything else.
 */
const SVG_TAGS = new Set(("svg g defs symbol use image a title desc path circle ellipse rect line polyline polygon text tspan textPath "
  + "linearGradient radialGradient stop clipPath mask pattern marker animate animateTransform animateMotion set mpath").toLowerCase().split(" "));
const SVG_PROPERTIES = new Set(("viewBox preserveAspectRatio width height x y x1 y1 x2 y2 cx cy r rx ry fx fy fr d points pathLength "
  + "transform fill fillOpacity fillRule clipRule stroke strokeWidth strokeOpacity strokeLineCap strokeLineJoin strokeDashArray "
  + "strokeDashOffset strokeMiterLimit opacity color visibility display vectorEffect paintOrder shapeRendering pointerEvents fontSize "
  + "fontWeight fontFamily fontStyle textAnchor dominantBaseline alignmentBaseline baselineShift letterSpacing wordSpacing textDecoration "
  + "dx dy rotate textLength lengthAdjust startOffset offset stopColor stopOpacity gradientUnits gradientTransform spreadMethod clipPath "
  + "mask markerStart markerMid markerEnd clipPathUnits maskUnits maskContentUnits patternUnits patternContentUnits patternTransform "
  + "markerWidth markerHeight refX refY orient markerUnits role tabIndex attributeType type keyTimes keySplines keyPoints calcMode dur "
  + "min max repeatCount repeatDur restart additive accumulate path").split(" "));
/** What an animation may change: how a part looks, never where a link leads or what runs on an event. */
const ANIMATED = new Set(("opacity fill-opacity stroke-opacity fill stroke stroke-width stroke-dasharray stroke-dashoffset transform "
  + "r rx ry cx cy x y width height d points offset stop-color stop-opacity visibility display font-size letter-spacing color").split(" "));
/** Classes of how a part looks (see-through, pulsing, a hand over a link), never of where it stands. */
const SVG_CLASS = /^((hover|focus|focus-visible|group-hover|motion-safe|motion-reduce):)*(opacity-\d{1,3}|transition(-[a-z]+)?|duration-\d+|ease-(linear|in|out|in-out)|delay-\d+|animate-(none|pulse|spin|ping|bounce)|cursor-(pointer|default|help)|group)$/;
const POINTS_INSIDE = new Set(["use", "mpath", "textpath"]);
const PAINT = new Set(["fill", "stroke", "clipPath", "mask", "markerStart", "markerMid", "markerEnd"]);

/** The properties a part of a drawing keeps, or null when the part itself has to go. */
const drawingProperties = (tag: string, properties: Record<string, unknown>) => {
  const kept: Record<string, unknown> = {};
  for (const [name, raw] of Object.entries(properties)) {
    const value = Array.isArray(raw) ? raw.join(" ") : String(raw);
    if (name === "id") {
      const id = keptId(value);
      if (id) kept.id = id;
    } else if (name === "className") {
      const classes = value.split(/\s+/).filter((one) => SVG_CLASS.test(one));
      if (classes.length) kept.className = classes;
    } else if (name === "style") {
      const style = safeStyle(value, "svg");
      if (style) kept.style = style;
    } else if (name === "href" || name === "xLinkHref") {
      if (POINTS_INSIDE.has(tag)) {
        const inside = new RegExp(`^#(${ANCHOR})$`, "u").exec(value);
        if (inside) kept[name] = `#${keptId(inside[1])}`;
      } else if (tag === "a" ? isLink(value) : tag === "image" && isPicture(value)) {
        kept[name] = toOwnAnchor(value);
      }
    } else if (name === "attributeName") {
      if (!ANIMATED.has(value.toLowerCase())) return null;
      kept.attributeName = value;
    } else if (["values", "from", "to", "by"].includes(name)) {
      if (/url\s*\(/i.test(value)) return null;
      kept[name] = value;
    } else if (name === "begin" || name === "end") {
      kept[name] = value.replace(/(^|[;\s])([\p{L}][\p{L}\p{N}_-]*)\./gu, (_, before: string, id: string) => `${before}${keptId(id) ?? id}.`);
    } else if (PAINT.has(name) && /url\s*\(/i.test(value)) {
      const paint = new RegExp(`^\\s*url\\(\\s*#(${ANCHOR})\\s*\\)(.*)$`, "iu").exec(value);
      if (paint) kept[name] = `url(#${keptId(paint[1])})${paint[2]}`;
    } else if (name === "target") {
      if (tag === "a") Object.assign(kept, { target: "_blank", rel: ["noopener", "noreferrer"] });
    } else if (EVERYWHERE.has(name) || SVG_PROPERTIES.has(name)) {
      kept[name] = raw;
    }
  }
  return ["animate", "set", "animatetransform"].includes(tag) && !kept.attributeName ? null : kept;
};

const cleanDrawing = (node: HtmlNode): HtmlNode[] => {
  if (node.type !== "element") return node.type === "text" ? [node] : [];
  const tag = node.tagName ?? ""; // as parsed: animateTransform and clipPath have capitals
  if (!SVG_TAGS.has(tag.toLowerCase())) return [];
  const properties = drawingProperties(tag.toLowerCase(), node.properties ?? {});
  return properties ? [{ ...node, tagName: tag, properties, children: (node.children ?? []).flatMap(cleanDrawing) }] : [];
};

const onlyWhatIsAllowed = () => (tree: HtmlNode) => {
  const clean = (node: HtmlNode): HtmlNode[] => {
    if (node.type !== "element") return node.type === "text" || node.type === "comment" ? [node] : [];
    const tag = (node.tagName ?? "").toLowerCase();
    if (tag === "svg") return cleanDrawing(node);
    // The code that Instagram gives needs its own script; the address inside is enough for our frame.
    const post = String(node.properties?.dataInstgrmPermalink ?? "");
    if (tag === "blockquote" && videoFrom(post)) return [{ type: "element", tagName: "linked-video", properties: { url: post, text: "" }, children: [] }];
    if (DROPPED.has(tag) || (tag === "iframe" && !isHttps(node.properties?.src))) return [];
    const children = (node.children ?? []).flatMap(clean);
    if (!TAGS.has(tag)) return children; // a name we do not know: only what is inside it
    const properties = allowedProperties(tag, node.properties ?? {});
    if (tag === "iframe") {
      const src = String(properties.src);
      properties.sandbox = FRAME_RULES;
      properties.title ||= FRAME_NAMES.find(([site]) => site.test(src))?.[1] ?? "Вградено съдържание";
      properties.loading ||= "lazy";
    }
    if (tag === "a" && properties.target) Object.assign(properties, { target: "_blank", rel: ["noopener", "noreferrer"] });
    return [{ ...node, tagName: tag, properties, children }];
  };
  tree.children = (tree.children ?? []).flatMap(clean);
};

const wordsOf = (node: HtmlNode): string => node.value ?? (node.children ?? []).map(wordsOf).join('');

/**
 * What the text editor of the admin puts between the paragraphs (src/admin-editor/): a video and a button are
 * links with the title „видео“ or „бутон“, a coloured box is a quote that starts with [!TIP].
 */
const withThings = () => (tree: HtmlNode) => {
  const change = (node: HtmlNode) => {
    if (node.tagName === 'p') {
      const parts = node.children?.filter((child) => child.type !== 'text' || child.value?.trim()) ?? [];
      const [only] = parts;
      const title = only?.properties?.title;
      const leads = /^(https?:|\/(?!\/)|#|mailto:|tel:)/i.test(String(only?.properties?.href ?? ''));
      if (parts.length !== 1) return;
      if (only.tagName === 'a' && title === VIDEO_LINK && leads) {
        const text = wordsOf(only);
        Object.assign(node, { tagName: 'linked-video', properties: { url: only.properties?.href, text: text === 'Видео' ? '' : text }, children: [] });
      } else if (only.tagName === 'a' && title === BUTTON_LINK && leads) {
        Object.assign(node, { tagName: 'linked-button', properties: { url: only.properties?.href }, children: only.children });
      } else if (only.tagName === 'img') {
        Object.assign(node, { tagName: 'figure', children: [only, ...(title ? [{ type: 'element', tagName: 'figcaption', properties: {}, children: [{ type: 'text', value: String(title) }] }] : [])] });
      }
      return;
    }
    if (node.tagName === 'blockquote') {
      const first = node.children?.find(({ tagName }) => tagName === 'p');
      const start = first?.children?.[0];
      const kind = start?.type === 'text' ? calloutKind(start.value ?? '') : null;
      if (kind && first && start) {
        start.value = start.value?.replace(/^\s*\[!\w+\]\s*/, '');
        if (!wordsOf(first).trim()) node.children = node.children?.filter((child) => child !== first);
        Object.assign(node, { tagName: 'coloured-box', properties: { kind } });
      }
    }
    node.children?.forEach(change);
  };
  change(tree);
};

const BOXES: Record<CalloutKind, { icon: LucideIcon; look: string }> = {
  important: { icon: CircleAlert, look: 'border-orange-600/40 border-l-orange-600 bg-orange-500/10 [&>:first-child]:text-orange-700 dark:[&>:first-child]:text-orange-300' },
  deadline: { icon: CalendarClock, look: 'border-violet-600/40 border-l-violet-600 bg-violet-500/10 [&>:first-child]:text-violet-700 dark:[&>:first-child]:text-violet-300' },
  tip: { icon: Lightbulb, look: 'border-cyan-700/40 border-l-cyan-700 bg-cyan-500/10 [&>:first-child]:text-cyan-800 dark:[&>:first-child]:text-cyan-300' },
};

const things = {
  'linked-video': ({ url, text }: { url: string; text?: string }) => <LinkedVideo url={url} text={text} />,
  'linked-button': ({ url, children }: { url: string; children: React.ReactNode }) => (
    <p className="not-prose my-6 text-center">
      <Button asChild size="lg" className="h-auto min-h-12 whitespace-normal rounded-2xl px-7 py-3 text-base font-bold"><SiteLink to={url}>{children}</SiteLink></Button>
    </p>
  ),
  'coloured-box': ({ kind, children }: { kind: CalloutKind; children: React.ReactNode }) => {
    const { icon: Icon, look } = BOXES[kind];
    return (
      <aside className={cn('my-6 rounded-xl border border-l-4 px-5 py-4 [&>:last-child]:mb-0', look)}>
        <div className="mb-1 flex items-center gap-2 font-sans text-sm font-bold"><Icon className="h-4 w-4 shrink-0" aria-hidden="true" />{CALLOUTS[kind]}</div>
        <div className="[&>*:first-child]:!mt-0 [&>*:last-child]:!mb-0">{children}</div>
      </aside>
    );
  },
};

/** A frame of this site is shown at once; one from another site waits for the visitor. */
const Frame = ({ node, ...props }: React.IframeHTMLAttributes<HTMLIFrameElement> & { node?: unknown }) => {
  const host = new URL(props.src ?? '', window.location.href).host;
  const frame = <iframe {...props} />;
  if (host === window.location.host) return frame;
  return <ExternalContent site={host.replace(/^www\./, '')} action={`Покажете: ${props.title}`} className={cn('rounded-xl', props.style?.position === 'absolute' ? 'absolute inset-0 overflow-y-auto py-2' : 'my-6')}>{frame}</ExternalContent>;
};

interface MarkdownRendererProps {
  content: string;
  className?: string;
  onPdfClick?: (url: string) => void;
  imageLoading?: 'lazy' | 'eager';
}

const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ 
  content, 
  className = "prose prose-lg max-w-none break-words prose-headings:mb-4 prose-headings:mt-6 prose-h1:text-3xl prose-h2:text-2xl prose-h3:text-xl prose-p:my-4 prose-ul:my-4 prose-ol:my-4 prose-li:my-1 prose-blockquote:my-4 prose-blockquote:border-l-4 prose-blockquote:border-primary prose-blockquote:pl-4 prose-blockquote:italic prose-blockquote:text-muted-foreground prose-code:px-1 prose-code:py-0.5 prose-code:rounded prose-code:bg-muted prose-pre:my-4 prose-pre:p-4 prose-pre:rounded-lg prose-pre:overflow-x-auto prose-img:my-4 prose-img:max-w-full prose-img:rounded-lg prose-table:my-4 prose-th:font-semibold prose-th:border prose-th:px-3 prose-th:py-2 prose-td:border prose-td:px-3 prose-td:py-2 prose-a:text-primary prose-a:underline hover:prose-a:no-underline prose-strong:font-semibold prose-em:italic dark:prose-invert",
  onPdfClick,
  imageLoading = 'lazy'
}) => {
  return (
    // A box of its own: whatever a text places, it places inside the text, never over the menu or a window.
    <div className={cn(className, "relative isolate [&_iframe]:max-w-full [&_svg]:max-w-full")}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeRaw, onlyWhatIsAllowed, withThings]}
        // The same lists as above; the usual one of react-markdown leaves out „tel:“, which the buttons use.
        urlTransform={(url, key) => ((key === "src" || key === "poster" ? isPicture : isLink)(url) ? url : "")}
        components={{
          ...(things as object),
          iframe: Frame,
          code({ node, className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || '');
            if (match) {
              const language = match[1].toLowerCase();
              const code = String(children).replace(/\n$/, '');
              const highlighted = hljs.getLanguage(language)
                ? hljs.highlight(code, { language }).value
                : hljs.highlightAuto(code).value;
              return (
                <code className={`${className} hljs`} dangerouslySetInnerHTML={{ __html: highlighted }} {...props} />
              );
            }
            return (
              <code className={`${className ?? ''} rounded bg-muted px-1.5 py-0.5 font-mono text-sm`} {...props}>
                {children}
              </code>
            );
          },
          pre({ node, className, children, ...props }) {
            return (
              <pre className={`${className} bg-secondary rounded-lg p-4 overflow-x-auto`} {...props}>
                {children}
              </pre>
            );
          },
          h1({ node, children, ...props }) {
            return <h1 className="text-3xl font-bold mt-8 mb-4 text-foreground" {...props}>{children}</h1>;
          },
          h2({ node, children, ...props }) {
            return <h2 className="text-2xl font-bold mt-7 mb-3 text-foreground" {...props}>{children}</h2>;
          },
          h3({ node, children, ...props }) {
            return <h3 className="text-xl font-bold mt-6 mb-2 text-foreground" {...props}>{children}</h3>;
          },
          p({ node, children, ...props }) {
            return <p className="my-4 text-foreground leading-relaxed" {...props}>{children}</p>;
          },
          blockquote({ node, children, ...props }) {
            return <blockquote className="border-l-4 border-primary pl-4 italic text-muted-foreground my-6" {...props}>{children}</blockquote>;
          },
          ul({ node, children, ...props }) {
            return <ul className="my-4 pl-6 list-disc space-y-2" {...props}>{children}</ul>;
          },
          ol({ node, children, ...props }) {
            return <ol className="my-4 pl-6 list-decimal space-y-2" {...props}>{children}</ol>;
          },
          li({ node, children, ...props }) {
            return <li className="leading-relaxed" {...props}>{children}</li>;
          },
          strong({ node, children, ...props }) {
            return <strong className="font-bold" {...props}>{children}</strong>;
          },
          em({ node, children, ...props }) {
            return <em className="italic" {...props}>{children}</em>;
          },
          table({ node, children, ...props }) {
            return (
              <div className="my-6 w-full overflow-x-auto border rounded-lg shadow-sm">
                <table className="w-full border-collapse" {...props}>
                  {children}
                </table>
              </div>
            );
          },
          th({ node, children, ...props }) {
            return <th className="border border-border px-3 py-2 font-semibold bg-muted" {...props}>{children}</th>;
          },
          td({ node, children, ...props }) {
            return <td className="border border-border px-3 py-2" {...props}>{children}</td>;
          },
          a({ node, children, href, ...props }) {
            const isPdf = href?.toLowerCase().endsWith('.pdf');
            if (href && isPdf && onPdfClick) {
              return (
                <a 
                  className="text-primary hover:underline underline-offset-4 cursor-pointer" 
                  onClick={(e) => {
                    e.preventDefault();
                    onPdfClick(href);
                  }}
                  {...props}
                >
                  {children}
                </a>
              );
            }
            return <a className="text-primary hover:underline underline-offset-4" href={href} {...props}>{children}</a>;
          },
          img({ node, children, ...props }) {
            return <img className="my-4 max-w-full rounded-lg border border-border" loading={imageLoading} {...props} />;
          },
          figure({ node, children, ...props }) {
            return <figure className="my-6 [&>img]:mx-auto [&>img]:my-0 [&>img]:max-h-[80svh] [&>img]:w-auto" {...props}>{children}</figure>;
          },
          figcaption({ node, children, ...props }) {
            return <figcaption className="mt-2 text-center text-sm text-muted-foreground" {...props}>{children}</figcaption>;
          },
          hr({ node, ...props }) {
            return <hr className="my-8 border-0 h-0.5 bg-gradient-to-r from-transparent via-border to-transparent" {...props} />;
          }
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
};

export default MarkdownRenderer;
