import { Facebook, Instagram, Youtube, Mail, Phone, MapPin, Globe, Code, Cookie, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import type React from "react";
import PageLoadStats from "./PageLoadStats";
import DevicePushSettingsDialog from "@/components/DevicePushSettingsDialog";
import { SiteText } from "@/components/pencil/SiteText";
import { SiteLink } from "@/components/SiteLink";
import { useSiteContent } from "@/hooks/use-site-content";
import { useShownLinks } from "@/hooks/use-shown-links";
import { openCookieWindow } from "@/lib/cookie-consent";
import { phoneLink } from "@/lib/site-content";

const TikTokIcon = (props: React.SVGProps<SVGSVGElement>) => (
    <svg
        xmlns="http://www.w3.org/2000/svg"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        strokeWidth="2"
        stroke="currentColor"
        fill="none"
        strokeLinecap="round"
        strokeLinejoin="round"
        {...props}
    >
        <path d="M21 7.917v4.034a9.948 9.948 0 0 1 -5 -1.951v4.5a6.5 6.5 0 1 1 -8 -6.326v4.326a2.5 2.5 0 1 0 4 2v-11.5h4.083a6.005 6.005 0 0 0 4.917 4.917z"></path>
    </svg>
);

const Footer: React.FC = () => {
  const { contact, menus } = useSiteContent();
  const quick = useShownLinks(menus.quick);
  const resources = useShownLinks(menus.resources);
  const socialLinks = [
    { label: "Facebook", href: contact.facebook, icon: Facebook },
    { label: "TikTok", href: contact.tiktok, icon: TikTokIcon },
    { label: "Instagram", href: contact.instagram, icon: Instagram },
    { label: "YouTube", href: contact.youtube, icon: Youtube },
    { label: "Сайт на гимназията", href: contact.school_site, icon: Globe },
  ].filter(({ href }) => href);
  const textClass = "text-sm text-[hsl(var(--footer-foreground))]/80";

  return (
    <footer className="relative z-10 border-t border-border bg-[hsl(var(--footer-background))] text-[hsl(var(--footer-foreground))]">
      <div className="container mx-auto px-4 py-12">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          {/* About Column */}
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <img src="/logo-dark.png" alt="ПГКНМА Блог лого" className="h-8 w-8 object-contain" />
              <span className="text-xl font-bold">ПГКНМА Блог</span>
            </div>
            <p className="text-sm text-[hsl(var(--footer-foreground))]/80 leading-relaxed">
              <SiteText doc="contact" at="footer_text" long />
            </p>
          </div>

          {/* Quick Links Column */}
          <div className="space-y-4">
            <h3 className="text-lg font-semibold">Бързи връзки</h3>
            <ul className="space-y-2">
              {quick.map(({ link, index }) => (
                <li key={`${link}-${index}`}><SiteLink to={link} className={`${textClass} transition-colors hover:text-white`}><SiteText doc="menus" at={["quick", index, "label"]} /></SiteLink></li>
              ))}
            </ul>
            <DevicePushSettingsDialog />
          </div>

          {/* Resources Column */}
          <div className="space-y-4">
            <h3 className="text-lg font-semibold">Ресурси</h3>
            <ul className="space-y-2">
              {resources.map(({ link, index }) => (
                <li key={`${link}-${index}`}><SiteLink to={link} className={`${textClass} transition-colors hover:text-white`}><SiteText doc="menus" at={["resources", index, "label"]} /></SiteLink></li>
              ))}
            </ul>
          </div>

          {/* Contact Column */}
          <div className="space-y-4">
            <h3 className="text-lg font-semibold">Контактна информация</h3>
            <ul className="space-y-3">
              <li className="flex items-start gap-3 text-sm text-[hsl(var(--footer-foreground))]/80">
                <MapPin className="mt-0.5 h-5 w-5 flex-shrink-0 text-teal-300" />
                <span><SiteText doc="contact" at="address" /></span>
              </li>
              <li><a href={phoneLink(contact.phone)} className="flex min-h-6 items-center gap-3 text-sm text-[hsl(var(--footer-foreground))]/80 transition-colors hover:text-white hover:underline cursor-pointer">
                <Phone className="h-5 w-5 flex-shrink-0 text-teal-300" />
                <span><SiteText doc="contact" at="phone" /></span>
              </a></li>
              <li><a href={`mailto:${contact.school_email}`} className="flex min-h-6 items-center gap-3 text-sm text-[hsl(var(--footer-foreground))]/80 transition-colors hover:text-white hover:underline cursor-pointer">
                <Mail className="h-5 w-5 flex-shrink-0 text-teal-300" />
                <span className="break-all"><SiteText doc="contact" at="school_email" /></span>
              </a></li>
              <li><a href={`mailto:${contact.support_email}`} className="flex min-h-6 items-center gap-3 text-sm text-[hsl(var(--footer-foreground))]/80 transition-colors hover:text-white hover:underline cursor-pointer">
                <Mail className="h-5 w-5 flex-shrink-0 text-teal-300" />
                <span className="break-all"><SiteText doc="contact" at="support_email" /></span>
              </a></li>
            </ul>
          </div>
        </div>

        <div className="mt-8 lg:col-span-4">
          <div className="flex flex-col sm:flex-row items-center justify-center gap-6">
            {contact.logos.map(({ name, picture, link }) => {
              const logo = <img src={picture} alt={name} loading="lazy" className="h-16 w-auto max-w-[14rem] rounded-xl bg-white px-3 py-2 object-contain" />;
              return link ? <SiteLink key={picture} to={link} aria-label={name}>{logo}</SiteLink> : <span key={picture}>{logo}</span>;
            })}
          </div>
        </div>

        {/* Bottom Section */}
        <div className="mt-12 flex flex-col items-center justify-between gap-4 border-t border-border pt-8 sm:flex-row">
          <div className="flex flex-col items-center gap-2 text-center sm:flex-row sm:gap-4 sm:text-left">
            <p className="text-sm text-[hsl(var(--footer-foreground))]/80">
            © {new Date().getFullYear()} <SiteText doc="contact" at="rights" />
            </p>
            <span className="hidden sm:inline text-[hsl(var(--footer-foreground))]/80">|</span>
            <Link to="/developers" className="flex min-h-6 items-center gap-2 text-sm text-[hsl(var(--footer-foreground))]/80 transition-colors hover:text-white">
              <Code className="h-4 w-4" />
              <span><SiteText doc="contact" at="made_by" /></span>
            </Link>
            <span className="hidden sm:inline text-[hsl(var(--footer-foreground))]/80">|</span>
            <button type="button" onClick={openCookieWindow} className="flex min-h-6 items-center gap-2 text-sm text-[hsl(var(--footer-foreground))]/80 transition-colors hover:text-white">
              <Cookie className="h-4 w-4" aria-hidden="true" />
              <span>Бисквитки</span>
            </button>
            {/* Even more discrete Easter Egg Button */}
            <span className="hidden sm:inline text-[hsl(var(--footer-foreground))]/80">|</span> {/* Separator */}                                            
          {/* Easter Egg Button */}                                                                                                                        
              <Link to="/easter-egg" className="flex min-h-6 items-center gap-1 text-sm text-[hsl(var(--footer-foreground))]/80 transition-colors hover:text-white" aria-label="Easter Egg"> 
              <Sparkles className="h-4 w-4" />
              <span>Тайна функция</span>
            </Link>
          </div>

          {/* Social Links */}
          <div className="flex items-center gap-4">
            {socialLinks.map((social) => (
              <a
                key={social.label}
                href={social.href}
                aria-label={social.label}
              className="rounded-lg p-2 text-[hsl(var(--footer-foreground))]/80 transition-all hover:bg-white/10 hover:text-white"
            >
              <social.icon className="h-5 w-5" />
            </a>
            ))}
          </div>
          </div>
        
        <div className="mt-6 border-t pt-4 ">
          <PageLoadStats />
        </div>
      </div>
    </footer>
  );
};

export default Footer;
