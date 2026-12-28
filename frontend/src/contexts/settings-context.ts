import { createContext } from "react";

import type { SiteStatus } from "@/lib/api";

export interface SettingsContextValue {
  /** Never empty: until the answer comes there are safe values. */
  settings: SiteStatus;
  isLoading: boolean;
  error: string | null;
}

export const SettingsContext = createContext<SettingsContextValue | undefined>(undefined);
