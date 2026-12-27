import { useState } from "react";
import { CalendarSync, Copy, ExternalLink } from "lucide-react";
import { toast } from "sonner";

import { EventWindow } from "@/components/events/EventCard";
import { Button } from "@/components/ui/button";
import { useBackToClose } from "@/hooks/use-back-to-close";
import { apiUrl } from "@/lib/api_auth";

const isTablet = () => navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1; // an iPad says that it is a Mac
const isApple = () => /iPhone|iPad|iPod|Macintosh/.test(navigator.userAgent);
const isPhone = () => /Android|iPhone|iPad|iPod/.test(navigator.userAgent) || isTablet();

/** All events under one address (backend/blog/event_calendar.py). „webcal:“ asks whether to subscribe, „https:“ would only download a file. */
const addresses = () => {
  const plain = new URL(apiUrl("/api/events/calendar.ics"), window.location.origin).href;
  const subscribe = plain.replace(/^https?:/, "webcal:");
  return { plain, subscribe, google: `https://www.google.com/calendar/render?${new URLSearchParams({ cid: subscribe })}` };
};

const Way = ({ name, children, action }: { name: string; children: React.ReactNode; action?: React.ReactNode }) => (
  <li className="flex flex-col gap-3 rounded-2xl border border-border/70 p-4 sm:flex-row sm:items-center">
    <div className="min-w-0 flex-1">
      <h3 className="font-bold">{name}</h3>
      <div className="mt-1 text-sm leading-relaxed text-muted-foreground">{children}</div>
    </div>
    {action}
  </li>
);

/** „Добави целия календар“: every event and vacation in the calendar of the person, and they move there when they move here. */
const SubscribeCalendar = ({ isMobile }: { isMobile: boolean }) => {
  const [open, setOpen] = useState(false);
  useBackToClose(open, () => setOpen(false));
  const { plain, subscribe, google } = addresses();

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(plain);
      toast.success("Адресът на календара е копиран.");
    } catch {
      toast.error("Не се копира. Маркирай адреса и го копирай на ръка.");
    }
  };

  // A button only where it works. Elsewhere the row says where to go.
  const forApple = (
    <Way key="apple" name="iPhone, iPad и Mac" action={isApple() && <Button asChild className="shrink-0"><a href={subscribe}><CalendarSync className="h-4 w-4" aria-hidden="true" />Абонирай се</a></Button>}>
      {isApple() ? "Календарът ще те попита дали да се абонираш." : "Отвори тази страница от iPhone, iPad или Mac и натисни същия бутон."}
    </Way>
  );
  const forGoogle = (
    // Google takes such an address only in a browser on a computer: https://support.google.com/calendar/answer/37100
    <Way key="google" name="Google Календар" action={!isPhone() && <Button asChild className="shrink-0"><a href={google} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-4 w-4" aria-hidden="true" />Отвори Google</a></Button>}>
      {!isPhone() ? "После събитията се виждат и в телефона ти." : "Google го позволява само от компютър. Отвори там тази страница и натисни същия бутон. После събитията се виждат и в телефона ти."}
      {" "}Google обновява бавно, понякога чак на другия ден.
    </Way>
  );

  return (
    <>
      <Button variant="outline" className="mt-3 min-h-11 w-full" aria-haspopup="dialog" onClick={() => setOpen(true)}><CalendarSync className="h-4 w-4" aria-hidden="true" />Добави целия календар</Button>
      <EventWindow open={open} onClose={() => setOpen(false)} isMobile={isMobile} title="Училищният календар при теб" about="Всички събития и ваканции влизат в твоя календар и сами се сменят, когато ги сменим тук.">
        <ul className="space-y-3">
          {isApple() ? [forApple, forGoogle] : [forGoogle, forApple]}
          <Way name="Outlook и други" action={<Button variant="outline" className="shrink-0" onClick={() => void copy()}><Copy className="h-4 w-4" aria-hidden="true" />Копирай адреса</Button>}>
            Сложи този адрес, където календарът ти предлага абонамент:
            <span className="mt-1 block select-all break-all font-mono text-xs text-foreground">{plain}</span>
          </Way>
        </ul>
      </EventWindow>
    </>
  );
};

export default SubscribeCalendar;
