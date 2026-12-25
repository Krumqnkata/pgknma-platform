/** What the tab, the search engines and the shared link show. The first page comes with it from the server. */
export interface PageSeo {
  title: string;
  description?: string;
  ogImage?: string;
  ogType?: string;
}

const SITE = "ПГКНМА Блог";
const DESCRIPTION = "Официалният блог на ПГКНМА с новини, събития и важна информация от училищния живот.";

const setMeta = (attribute: "name" | "property", key: string, content: string) => {
  let element = document.querySelector<HTMLMetaElement>(`meta[${attribute}="${key}"]`);
  if (!element) {
    element = document.createElement("meta");
    element.setAttribute(attribute, key);
    document.head.append(element);
  }
  element.content = content;
};

export const applySeo = ({ title, description = DESCRIPTION, ogImage, ogType = "website" }: PageSeo) => {
  const fullTitle = title.includes("ПГКНМА") ? title : `${title} | ${SITE}`;
  const address = new URL(window.location.pathname, window.location.origin).href;
  const image = new URL(ogImage || "/social-preview.jpg", window.location.origin).href;

  document.title = fullTitle;
  setMeta("name", "description", description);
  for (const [property, content] of [["title", fullTitle], ["description", description], ["type", ogType], ["url", address], ["image", image], ["image:secure_url", image]]) {
    setMeta("property", `og:${property}`, content);
  }
  for (const [name, content] of [["card", "summary_large_image"], ["title", fullTitle], ["description", description], ["image", image]]) {
    setMeta("name", `twitter:${name}`, content);
  }

  let canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!canonical) {
    canonical = document.createElement("link");
    canonical.rel = "canonical";
    document.head.append(canonical);
  }
  canonical.href = address;
};
