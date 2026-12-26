import type { ReactNode } from "react";

import EventCard, { EventDetails } from "@/components/events/EventCard";
import { CatalogBadgeCard, CatalogRewardCard } from "@/components/game/CatalogCards";
import MissionCard from "@/components/game/MissionCard";
import { InteriorPage, InteriorSection } from "@/components/InteriorPage";
import NotificationItem from "@/components/NotificationItem";
import PollCard, { PollRules } from "@/components/PollCard";
import type { CatalogBadge, CatalogReward, Event, GamificationMission, Notification, PollQuestion } from "@/lib/api";
import type { PreviewRecord } from "@/lib/preview-frame";

const nothing = () => undefined;

const Part = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="mb-8 last:mb-0">
    <h2 className="mb-3 text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">{title}</h2>
    {children}
  </section>
);

const Record = ({ type, record }: PreviewRecord) => {
  switch (type) {
    case "event": {
      const event = record as unknown as Event;
      return (
        <>
          <Part title="В календара"><EventCard event={event} onOpen={nothing} /></Part>
          <Part title="Като се отвори">
            <article className="rounded-2xl border bg-card p-6 text-card-foreground shadow-sm">
              <h3 className="text-xl font-bold [overflow-wrap:anywhere]">{event.title}</h3>
              <div className="mt-4"><EventDetails event={event} preview /></div>
            </article>
          </Part>
        </>
      );
    }
    case "poll":
      return <PollCard question={record as unknown as PollQuestion} onSelect={nothing} onSubmit={nothing}><PollRules /></PollCard>;
    case "notification":
      return (
        <div className="mx-auto max-w-96 overflow-hidden rounded-xl border border-border bg-popover text-popover-foreground shadow-2xl">
          <p className="border-b border-border bg-muted/30 px-4 py-3 text-sm font-semibold tracking-wide">Известия</p>
          <NotificationItem notification={record as unknown as Notification} isUnread onOpen={nothing} onRead={nothing} onArchive={nothing} />
        </div>
      );
    case "mission":
      return <MissionCard mission={record as unknown as GamificationMission} />;
    case "badge":
      return <div className="mx-auto max-w-sm"><CatalogBadgeCard badge={record as unknown as CatalogBadge} /></div>;
    case "reward":
      return <div className="mx-auto max-w-sm"><CatalogRewardCard reward={record as unknown as CatalogReward} /></div>;
  }
};

/** What is being written in a form of the admin, drawn with the same parts as on the site. */
const RecordPreview = (shown: PreviewRecord) => (
  <InteriorPage>
    <InteriorSection containerClassName="max-w-3xl"><Record {...shown} /></InteriorSection>
  </InteriorPage>
);

export default RecordPreview;
