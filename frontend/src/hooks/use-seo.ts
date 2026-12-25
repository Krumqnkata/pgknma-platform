import { useEffect } from "react";

import { applySeo, type PageSeo } from "@/lib/seo";

/** For the pages that name themselves: a post, an album, a profile. The rest get their names in SEOManager. */
export const useSEO = ({ title, description, ogImage, ogType }: PageSeo) => {
  useEffect(() => applySeo({ title, description, ogImage, ogType }), [title, description, ogImage, ogType]);
};
