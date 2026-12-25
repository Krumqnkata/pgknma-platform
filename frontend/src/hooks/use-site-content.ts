import { useContext } from "react";

import { SiteContentContext } from "@/contexts/site-content-context";

export const useSiteContent = () => useContext(SiteContentContext).content;
