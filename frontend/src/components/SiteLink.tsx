import { forwardRef, type AnchorHTMLAttributes } from "react";
import { Link } from "react-router-dom";

import { isSitePath } from "@/lib/site-navigation";

interface SiteLinkProps extends Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> {
  to: string;
}

/** A link that was typed in the admin: a page of the site or an address elsewhere. */
export const SiteLink = forwardRef<HTMLAnchorElement, SiteLinkProps>(({ to, children, ...props }, ref) => {
  if (isSitePath(to)) return <Link ref={ref} to={to} {...props}>{children}</Link>;
  const elsewhere = to.startsWith("https://");
  return <a ref={ref} href={to} {...(elsewhere && { target: "_blank", rel: "noopener noreferrer" })} {...props}>{children}</a>;
});
SiteLink.displayName = "SiteLink";
