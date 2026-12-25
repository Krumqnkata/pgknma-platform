import { createContext } from "react";

import { DEFAULT_CONTENT, type SiteContent } from "@/lib/site-content";

export interface SiteContentValue {
  content: SiteContent;
  /** The pages of the site with blocks from the team above or below them, and when they last changed. */
  around: string[];
  version: string;
  /** After the pencil has changed something. */
  refresh: () => Promise<void>;
}

export const SiteContentContext = createContext<SiteContentValue>({ content: DEFAULT_CONTENT, around: [], version: "", refresh: async () => undefined });
