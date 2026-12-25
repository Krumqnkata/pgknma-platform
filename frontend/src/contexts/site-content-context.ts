import { createContext } from "react";

import { DEFAULT_CONTENT, type SiteContent } from "@/lib/site-content";

export interface SiteContentValue {
  content: SiteContent;
  /** After the pencil has changed something. */
  refresh: () => Promise<void>;
}

export const SiteContentContext = createContext<SiteContentValue>({ content: DEFAULT_CONTENT, refresh: async () => undefined });
