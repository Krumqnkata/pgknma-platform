import { useEffect } from "react";
import { useLocation } from "react-router-dom";

import { useSiteContent } from "@/hooks/use-site-content";
import { applySeo } from "@/lib/seo";

/** Names the pages whose names are written in „Сайт“. The other ones name themselves with useSEO. */
const SEOManager = () => {
  const { pathname } = useLocation();
  const { pages } = useSiteContent();

  useEffect(() => {
    const page = pages[pathname];
    if (!page || pathname === "/games") return;
    applySeo({ title: pathname === "/" ? "ПГКНМА Блог" : page.name, description: page.description, ogImage: page.picture || undefined });
  }, [pathname, pages]);

  return null;
};

export default SEOManager;
