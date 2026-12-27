import { createContext } from "react";

import type { TextPath } from "@/lib/site-content";

/** What the person may change on the open page; from /api/team-bar/. `post_waits`: an editor has to approve it first. */
export interface PencilRights { content: boolean; page: boolean; post: boolean; post_waits?: boolean }

export interface PencilText {
  /** „content:faq“, „post:94“ or „page:3“. */
  target: string;
  path: TextPath;
  text: string;
  /** Several lines. */
  long?: boolean;
  /** Written with the text editor: headings, lists, bold words. */
  markdown?: boolean;
  /** Words between *stars* get the colour of the site. */
  coloured?: boolean;
}

export interface PencilValue {
  on: boolean;
  setOn: (on: boolean) => void;
  setRights: (rights: PencilRights | null) => void;
  may: (target: string) => boolean;
  open: (text: PencilText) => void;
}

export const PencilContext = createContext<PencilValue>({
  on: false, setOn: () => undefined, setRights: () => undefined, may: () => false, open: () => undefined,
});
