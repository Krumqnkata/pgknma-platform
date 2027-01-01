import { useEffect, useState } from "react";
import { Ban, Calendar, CalendarPlus, Clock, Images, MapPin, Share2, Users } from "lucide-react";
import { Link } from "react-router-dom";

import MarkdownRenderer from "@/components/MarkdownRenderer";
import { ShareDropdown } from "@/components/ShareDropdown";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Event } from "@/lib/api";
import { apiUrl } from "@/lib/api_auth";
import { formatSiteDate, shortMonth } from "@/lib/date-time";
import { eventDates, eventHours, googleCalendarUrl, isCurrentOrUpcoming } from "@/lib/event-dates";
import { plainText } from "@/lib/plain-text";
import { getEventCategoryStyle, getEventCategoryLabel } from "@/lib/event-categories";
import { getEventShareUrl } from "@/lib/share";

const Cancelled = ({ className = "" }: { className?: string }) => (
  <Badge className={`gap-1 border-transparent bg-red-600 text-white hover:bg-red-600 ${className}`}><Ban className="h-3 w-3" aria-hidden="true" />Отменено</Badge>
);

/** „Добави в календара“, „Сподели“ and, when it is over, the news about it. */
const EventActions = ({ event }: { event: Event }) => (
  <div className="flex flex-wrap gap-2 border-t pt-4">
    {event.post && <Button asChild><Link to={`/post/${event.post.id}`}><Images className="h-4 w-4" aria-hidden="true" />Вижте как мина</Link></Button>}
    {!event.cancelled && isCurrentOrUpcoming(event) && (
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild><Button variant={event.post ? "outline" : "default"}><CalendarPlus className="h-4 w-4" aria-hidden="true" />Добавете в календара</Button></DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-64">
          <DropdownMenuItem asChild className="min-h-11 cursor-pointer"><a href={googleCalendarUrl(event, plainText(event.description), getEventShareUrl(event.id))} target="_blank" rel="noopener noreferrer">Google Календар</a></DropdownMenuItem>
          <DropdownMenuItem asChild className="min-h-11 cursor-pointer"><a href={apiUrl(`/api/events/${event.id}/calendar.ics`)}>iPhone, Outlook и други</a></DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    )}
    <ShareDropdown url={getEventShareUrl(event.id)} title={event.title}>
      <Button variant="outline"><Share2 className="h-4 w-4" aria-hidden="true" />Споделете</Button>
    </ShareDropdown>
  </div>
);

/** What opens with a press on the card, and next to the form of the event in the admin. */
export const EventDetails = ({ event, preview = false }: { event: Event; preview?: boolean }) => {
  return (
    <div className="space-y-4">
      {event.cancelled && (
        <p className="flex items-center gap-2 rounded-xl bg-red-600/10 px-4 py-3 font-semibold text-red-700 dark:text-red-300"><Ban className="h-5 w-5 shrink-0" aria-hidden="true" />Събитието е отменено и няма да се проведе.</p>
      )}
      <Badge className={getEventCategoryStyle(event.category)}>{getEventCategoryLabel(event.category)}</Badge>
      <dl className="space-y-2 text-sm">
        <DetailRow icon={Calendar} label="Дата">
          {eventDates(event)}
        </DetailRow>
        <DetailRow icon={Clock} label="Час">
          {eventHours(event)}
        </DetailRow>
        <DetailRow icon={MapPin} label="Място">{event.location}</DetailRow>
        {event.attendees_text && <DetailRow icon={Users} label="Участници">{event.attendees_text}</DetailRow>}
      </dl>
      <div className="border-t pt-4">
        <MarkdownRenderer content={event.description} className="max-w-full overflow-hidden" />
      </div>
      {!preview && <EventActions event={event} />}
    </div>
  );
};

interface DetailRowProps {
  icon: typeof Calendar;
  label: string;
  children: React.ReactNode;
}

const DetailRow = ({ icon: Icon, label, children }: DetailRowProps) => (
  <div className="flex min-w-0 items-start gap-2">
    <Icon className="mt-0.5 h-4 w-4 flex-shrink-0 text-primary" aria-hidden="true" />
    <dt className="sr-only">{label}</dt>
    <dd className="break-words">{children}</dd>
  </div>
);

interface EventCardProps {
  event: Event;
  compact?: boolean;
  onOpen: (event: Event) => void;
}

const EventCard = ({ event, compact = false, onOpen }: EventCardProps) => {
  const startDate = event.start_datetime;
  const badgeSize = "text-[10px] sm:text-xs";
  const badge = event.cancelled ? <Cancelled className={badgeSize} /> : <Badge className={`${badgeSize} ${getEventCategoryStyle(event.category)}`}>{getEventCategoryLabel(event.category)}</Badge>;

  return (
    <Card className={`group h-full overflow-hidden transition-[transform,box-shadow,border-color] duration-300 hover:-translate-y-1 hover:border-primary/35 hover:shadow-xl hover:shadow-primary/10 motion-reduce:hover:translate-y-0 ${event.cancelled ? "opacity-75" : ""}`}>
      <button type="button" onClick={() => onOpen(event)} className="h-full w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring" aria-haspopup="dialog">
        <CardContent className="p-3 sm:p-4">
          <div className="flex gap-3">
            <div className="flex h-16 w-16 flex-shrink-0 flex-col items-center justify-center rounded-2xl bg-gradient-to-br from-primary/20 to-primary/5 ring-1 ring-primary/15 transition-transform duration-300 group-hover:scale-105">
              <span className="text-xl font-black text-primary">{formatSiteDate(startDate, { day: "numeric" })}</span>
              <span className="text-xs font-bold uppercase text-muted-foreground">{shortMonth(startDate)}</span>
            </div>
            <div className="min-w-0 flex-1 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <h3 className={`line-clamp-2 text-base font-bold leading-snug sm:text-lg ${event.cancelled ? "line-through decoration-2" : ""}`}>{event.title}</h3>
                {!compact && <span className="flex-shrink-0">{badge}</span>}
              </div>
              {compact && badge}
              <div className="space-y-1 text-xs text-muted-foreground">
                <p className="flex items-center gap-1.5"><Calendar className="h-3.5 w-3.5 flex-shrink-0" />{eventDates(event)}</p>
                <p className="flex items-center gap-1.5"><Clock className="h-3.5 w-3.5 flex-shrink-0" />{eventHours(event)}</p>
                {!compact && <p className="flex items-center gap-1.5 truncate"><MapPin className="h-3.5 w-3.5 flex-shrink-0" />{event.location}</p>}
              </div>
              <p className="line-clamp-2 text-xs text-muted-foreground">{plainText(event.description)}</p>
            </div>
          </div>
        </CardContent>
      </button>
    </Card>
  );
};

// The window itself takes the focus, so it does not open with a ring around „Сподели“.
const focusWindow = (opened: globalThis.Event) => {
  opened.preventDefault();
  (opened.currentTarget as HTMLElement).focus();
};

interface EventWindowProps {
  open: boolean;
  onClose: () => void;
  isMobile: boolean;
  title: string;
  about: string;
  /** Said only by a screen reader: what is inside says it, too. */
  aboutIsHidden?: boolean;
  children: React.ReactNode;
}

/** From the bottom of a phone, and in the middle of a computer. */
export const EventWindow = ({ open, onClose, isMobile, title, about, aboutIsHidden = false, children }: EventWindowProps) => {
  const change = (opened: boolean) => { if (!opened) onClose(); };
  const aboutClass = aboutIsHidden ? "sr-only" : "leading-relaxed";
  return isMobile ? (
    <Sheet open={open} onOpenChange={change}>
      <SheetContent side="bottom" className="max-h-[88dvh] overflow-y-auto rounded-t-2xl focus:outline-none" onOpenAutoFocus={focusWindow}>
        <SheetHeader className="text-left">
          <SheetTitle className="pr-8">{title}</SheetTitle>
          <SheetDescription className={aboutClass}>{about}</SheetDescription>
        </SheetHeader>
        <div className="mt-5">{children}</div>
      </SheetContent>
    </Sheet>
  ) : (
    <Dialog open={open} onOpenChange={change}>
      <DialogContent className="max-h-[85vh] overflow-y-auto focus:outline-none sm:max-w-xl" onOpenAutoFocus={focusWindow}>
        <DialogHeader>
          <DialogTitle className="pr-10">{title}</DialogTitle>
          <DialogDescription className={aboutClass}>{about}</DialogDescription>
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
};

/** The opened event. It has an address of its own (/events?event=12), so it can be shared and „Назад“ closes it. */
export const EventDialog = ({ event, isMobile, onClose }: { event: Event | undefined; isMobile: boolean; onClose: () => void }) => {
  const [last, setLast] = useState(event); // stays on the screen while the window goes away
  useEffect(() => { if (event) setLast(event); }, [event]);
  const shown = event ?? last;
  if (!shown) return null;
  return (
    <EventWindow open={Boolean(event)} onClose={onClose} isMobile={isMobile} title={shown.title} about={`${eventDates(shown)} • ${eventHours(shown)}`} aboutIsHidden>
      <EventDetails event={shown} />
    </EventWindow>
  );
};

export default EventCard;
