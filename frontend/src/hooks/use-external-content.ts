import { useState } from "react";

import { useCookieChoice } from "@/lib/cookie-consent";

/** Whether something from another site may load by itself, or after a press on its own button. */
export const useExternalContent = () => {
  const allowed = useCookieChoice() === "ACCEPTED";
  const [asked, setAsked] = useState(false);
  return { open: allowed || asked, show: () => setAsked(true) };
};
