import { useCallback } from "react";

import { useSettings } from "@/hooks/use-settings";
import { useSiteContent } from "@/hooks/use-site-content";
import type { SiteStatus } from "@/lib/api";
import { shownLinks, type MenuLink } from "@/lib/site-content";

/** The pages that have a switch in „Настройки“ in the admin. The others are switched off from „Страници“. */
const SWITCHES: Record<string, keyof SiteStatus> = {
  "/bell-suggest": "enable_bell_suggestions",
  "/weekly-poll": "enable_weekly_poll",
  "/meme-of-the-week": "enable_meme_of_the_week",
  "/program": "enable_program_page",
  "/register": "enable_user_registration",
};

export const useIsSwitchedOff = () => {
  const { settings } = useSettings();
  const { off } = useSiteContent();
  return useCallback((link: string) => {
    const page = link.split(/[?#]/)[0].replace(/^(\/(?:games|gallery))\/.*/, "$1");
    return settings[SWITCHES[page]] === false || off.pages.includes(page);
  }, [settings, off]);
};

/** A menu without what cannot be opened now: a hidden page, or a part of the site that is switched off. */
export const useShownLinks = <T extends MenuLink>(rows: T[]) => {
  const isOff = useIsSwitchedOff();
  return shownLinks(rows).filter(({ link }) => !isOff(link));
};
