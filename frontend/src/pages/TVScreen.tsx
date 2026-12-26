import { useEffect, useState, type ReactNode } from "react";

import { TVBackground, TVScreenFooter, TVScreenHeader } from "@/components/tv/TVChrome";
import {
  EventsSection,
  MemesSection,
  PollUsersSection,
  SongsSection,
  TVDataNotice,
  TVModulePlaceholder,
  TVModuleUnavailable,
} from "@/components/tv/TVSections";
import type {
  ApprovedSong,
  LeaderboardEntry,
  Meme,
  TVEvent,
} from "@/components/tv/TVSections";
import {
  getApprovedSongs,
  getEvents,
  getMemes,
  getMemeWinner,
  getPollStatistics,
} from "@/lib/api";
import { useResilientTVQuery } from "@/hooks/use-resilient-tv-query";
import { useIsSwitchedOff } from "@/hooks/use-shown-links";
import { useSiteContent } from "@/hooks/use-site-content";
import { isCurrentOrUpcoming } from "@/lib/event-dates";
import type { TVSection } from "@/lib/site-content";

interface PollStatistics {
  leaderboard: LeaderboardEntry[];
}

/** One part of the screen: what it shows, or why it has nothing to show. */
const Part = ({ query, name, waiting, children }: { query: { data?: unknown; isPending: boolean; isRefetchError: boolean }; name: string; waiting: string; children: ReactNode }) => {
  if (query.data === undefined) return query.isPending ? <TVModulePlaceholder title={`Зареждане на ${waiting}`} /> : <TVModuleUnavailable title={name} />;
  return <div className="relative">{children}{query.isRefetchError && <TVDataNotice>Няма връзка. Показваме последно запазеното.</TVDataNotice>}</div>;
};

/** The pages whose switch in „Настройки“ also takes the part off the screen. */
const PAGES: Partial<Record<TVSection, string>> = { songs: "/bell-suggest", memes: "/meme-of-the-week", poll: "/weekly-poll" };
const most = <T,>(rows: T[] | undefined, count: (row: T) => number) => [...(rows ?? [])].sort((a, b) => count(b) - count(a)).slice(0, 3);

const TVScreen = () => {
  const { tv } = useSiteContent();
  const isOff = useIsSwitchedOff();
  const shown = tv.sections.filter(({ key, visible }) => visible && !isOff(PAGES[key] ?? "")).map(({ key }) => key);
  const has = (part: TVSection) => shown.includes(part);
  const [turn, setTurn] = useState(0);

  const songs = useResilientTVQuery<ApprovedSong[]>("songs", getApprovedSongs, 30_000, has("songs"));
  // This week's memes (voting is weekly) plus last week's winner.
  const memes = useResilientTVQuery<Meme[]>("memes", () => getMemes(), 30_000, has("memes"));
  const winner = useResilientTVQuery("meme-winner", getMemeWinner, 5 * 60_000, has("memes"));
  const poll = useResilientTVQuery<PollStatistics>("polls", getPollStatistics, 30_000, has("poll"));
  const events = useResilientTVQuery<TVEvent[]>("events", getEvents, 60_000, has("events"));

  useEffect(() => {
    const interval = window.setInterval(() => setTurn((now) => now + 1), Math.max(5, tv.seconds) * 1000);
    return () => window.clearInterval(interval);
  }, [tv.seconds]);

  // Counted again with every turn: the screen stays on for days and events end meanwhile.
  const upcoming = (events.data ?? [])
    .filter((event) => !event.cancelled && isCurrentOrUpcoming(event))
    .sort((a, b) => new Date(a.start_datetime).getTime() - new Date(b.start_datetime).getTime())
    .slice(0, 3);
  const parts: Record<TVSection, ReactNode> = {
    songs: <Part key="songs" query={songs} name={tv.songs_title} waiting="песните"><SongsSection songs={most(songs.data?.filter(({ status }) => status === "approved"), ({ votes }) => votes)} /></Part>,
    memes: <Part key="memes" query={memes} name={tv.memes_title} waiting="меметата"><MemesSection memes={most(memes.data?.filter(({ status }) => status === "approved"), ({ votes }) => votes)} winner={winner.data ?? null} /></Part>,
    poll: <Part key="poll" query={poll} name={tv.poll_title} waiting="класацията"><PollUsersSection users={most(poll.data?.leaderboard, (user) => user.correct_answers)} /></Part>,
    events: <Part key="events" query={events} name={tv.events_title} waiting="събитията"><EventsSection events={upcoming} /></Part>,
  };

  return (
    <div id="main-content" tabIndex={-1} className="relative min-h-screen overflow-hidden bg-gray-900 outline-none">
      <TVBackground />
      <div className="relative z-10">
        <TVScreenHeader />
        {shown.length > 0 && parts[shown[turn % shown.length]]}
        <TVScreenFooter />
      </div>
    </div>
  );
};

export default TVScreen;
