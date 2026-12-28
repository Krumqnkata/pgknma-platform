import React from 'react';
import { CalendarClock, CircleAlert, Lightbulb, type LucideIcon } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { LinkedVideo } from '@/components/LinkedVideo';
import { SiteLink } from '@/components/SiteLink';
import { Button } from '@/components/ui/button';
import hljs from '@/lib/syntax-highlighter';
import { cn } from '@/lib/utils';
import { BUTTON_LINK, calloutKind, CALLOUTS, VIDEO_LINK, videoFrom, type CalloutKind } from '@/lib/video-links';

interface HtmlNode { type: string; tagName?: string; value?: string; properties?: Record<string, unknown>; children?: HtmlNode[] }

/** Things that run, collect what is typed or change the whole page, and our own names from withThings. */
const FORBIDDEN = /^(script|style|link|meta|base|object|embed|template|form|input|button|select|textarea|linked-video|linked-button|coloured-box)$/i;
/** A frame shows its site, but cannot take the reader away from ours. */
const FRAME_RULES = 'allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox allow-forms allow-presentation';
const FRAME_NAMES: [RegExp, string][] = [[/youtu/, 'Видео от YouTube'], [/instagram/, 'Публикация от Instagram'], [/facebook/, 'Публикация от Facebook'], [/tiktok/, 'Видео от TikTok'], [/google\.[a-z]+\/maps|maps\.google/, 'Карта']];

/**
 * HTML inside a text may show things (a YouTube frame), but never run anything: a text is written by one
 * person and opened by another, also next to the forms of the admin.
 */
const withoutScripts = () => (tree: HtmlNode) => {
  const isWanted = ({ tagName, properties }: HtmlNode) => !FORBIDDEN.test(tagName ?? '') && (tagName !== 'iframe' || /^https:\/\//i.test(String(properties?.src ?? '')));
  const clean = (node: HtmlNode) => {
    node.children = node.children?.filter(isWanted);
    const { properties } = node;
    if (properties) {
      for (const name of Object.keys(properties)) if (/^(on|srcdoc$)/i.test(name)) delete properties[name];
      // Over the whole screen it could look like our own window.
      if (/position\s*:\s*(fixed|sticky)/i.test(String(properties.style ?? ''))) delete properties.style;
      if (node.tagName === 'iframe') {
        const src = String(properties.src);
        properties.sandbox = FRAME_RULES;
        properties.title ||= FRAME_NAMES.find(([site]) => site.test(src))?.[1] ?? 'Вградено съдържание';
        properties.loading ||= 'lazy';
      }
      // The code that Instagram gives needs its own script; the address inside is enough for our frame.
      const post = String(properties.dataInstgrmPermalink ?? '');
      if (node.tagName === 'blockquote' && videoFrom(post)) {
        Object.assign(node, { tagName: 'linked-video', properties: { url: post, text: '' }, children: [] });
      }
    }
    node.children?.forEach(clean);
  };
  clean(tree);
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
    <div className={cn(className, "[&_iframe]:max-w-full")}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeRaw, withoutScripts, withThings]}
        components={{
          ...(things as object),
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
