import { ExternalContent } from "@/components/ExternalContent";
import { useEffect, useState } from "react";
import { MapPin, Navigation } from "lucide-react";

import { formatSiteDate } from "@/lib/date-time";
import { mapAddress, type Place } from "@/lib/maps";

const MINUTE = 60_000;
const named = (count: number, one: string, many: string) => ({ count, name: count === 1 ? one : many });

/** „Отброяване“: how long until a day. After it there is only the sentence for then. */
export const Countdown = ({ title, date, after }: { title: string; date: string; after: string }) => {
  const [now, setNow] = useState(() => Date.now());
  const left = new Date(date).getTime() - now;

  useEffect(() => {
    if (!(left > 0)) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 15_000);
    return () => window.clearInterval(timer);
  }, [left]);

  if (Number.isNaN(left)) return null;
  if (left <= 0) return after ? <p className="rounded-3xl bg-primary/10 px-6 py-7 text-center text-xl font-bold">{after}</p> : null;

  const minutes = Math.ceil(left / MINUTE);
  const parts = [named(Math.floor(minutes / 1440), "ден", "дни"), named(Math.floor(minutes / 60) % 24, "час", "часа"), named(minutes % 60, "минута", "минути")];
  return (
    <section className="rounded-3xl bg-gradient-to-br from-cyan-900 to-teal-800 px-5 py-8 text-center text-white shadow-lg">
      <h2 className="text-lg font-semibold text-white/85">{title}</h2>
      <p role="timer" aria-label={parts.map(({ count, name }) => `${count} ${name}`).join(", ")} className="mx-auto mt-4 grid max-w-md grid-cols-3 gap-2 sm:gap-4">
        {parts.map(({ count, name }) => (
          <span key={name} className="rounded-2xl bg-white/10 px-2 py-4">
            <strong className="block text-4xl font-extrabold tabular-nums sm:text-5xl">{count}</strong>
            <span className="text-sm text-white/80">{name}</span>
          </span>
        ))}
      </p>
      <p className="mt-4 text-sm text-white/80"><time dateTime={date}>{formatSiteDate(date)}, {new Date(date).toLocaleTimeString("bg-BG", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Sofia" })}</time></p>
    </section>
  );
};

/** „Карта“ from OpenStreetMap, as in „Контакти“. */
export const PlaceMap = ({ place: { address, lat, lon } }: { place: Place }) => (
  <figure className="overflow-hidden rounded-3xl border border-border/70 bg-card shadow-sm">
    <ExternalContent site="OpenStreetMap" action="Покажете картата" className="aspect-[4/3] sm:aspect-[21/9]">
    <iframe
      title={`Карта: ${address}`}
      src={mapAddress({ address, lat, lon })}
      loading="lazy"
      referrerPolicy="no-referrer-when-downgrade"
      className="block aspect-[4/3] w-full border-0 dark:invert-[90%] sm:aspect-[21/9]"
    />
    </ExternalContent>
    <figcaption className="flex flex-wrap items-center gap-x-5 gap-y-2 px-5 py-4">
      <span className="flex min-w-0 flex-1 basis-60 items-center gap-2 font-semibold"><MapPin className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />{address}</span>
      <a href={`https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}`} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center gap-2 font-semibold text-primary underline-offset-4 hover:underline"><Navigation className="h-4 w-4" aria-hidden="true" />Как да стигна</a>
    </figcaption>
  </figure>
);
