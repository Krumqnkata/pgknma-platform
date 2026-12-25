import { useCallback } from "react";

import { useSettings } from "@/hooks/use-settings";
import type { SiteStatus } from "@/lib/api";
import { shownLinks, type MenuLink } from "@/lib/site-content";

/** The pages that have a switch in „Настройки“ in the admin. */
const SWITCHES: Record<string, keyof SiteStatus> = {
  "/bell-suggest": "enable_bell_suggestions",
  "/weekly-poll": "enable_weekly_poll",
  "/meme-of-the-week": "enable_meme_of_the_week",
  "/program": "enable_program_page",
  "/register": "enable_user_registration",
};

export const useIsSwitchedOff = () => {
  const { settings } = useSettings();
  return useCallback((link: string) => settings[SWITCHES[link.split(/[?#]/)[0]]] === false, [settings]);
};

/** A menu without what cannot be opened now: a hidden page, or a part of the site that is switched off. */
export const useShownLinks = <T extends MenuLink>(rows: T[]) => {
  const isOff = useIsSwitchedOff();
  return shownLinks(rows).filter(({ link }) => !isOff(link));
};
