import { SiteArt } from "@/components/art/SiteArt";
import { SiteLink } from "@/components/SiteLink";
import { useBell } from "@/hooks/use-bell";
import { useSettings } from "@/hooks/use-settings";
import { useIsSwitchedOff } from "@/hooks/use-shown-links";
import { useSiteContent } from "@/hooks/use-site-content";

const EARLY = 30; // minutes before the first lesson

/** The bell on the home page: only while the school works. */
const HomeBell = () => {
  const isSwitchedOff = useIsSwitchedOff();
  const { on_home: isWanted } = useSiteContent().lessons;
  const found = useBell(useSettings().settings.school_day);
  if (!found?.hasLessons || !isWanted || isSwitchedOff("/program")) return null;
  const { bell } = found;
  if (bell.now === "over" || (bell.now === "before" && bell.left > EARLY)) return null;

  const { lesson, left } = bell;
  return (
    <SiteLink
      to="/program"
      className="home-hero-enter inline-flex max-w-full items-center gap-2 rounded-full border border-primary/25 bg-card/80 py-1.5 pl-2 pr-4 text-base font-semibold shadow-sm backdrop-blur-sm transition-colors hover:border-primary/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 sm:text-lg"
    >
      <SiteArt name="bell" className="h-8 w-8" />
      <span className="min-w-0">
        {{ lesson: `${lesson.number}. час, до звънеца`, break: `${lesson.number}. час почва след`, before: "Часовете почват след" }[bell.now]} <strong className="whitespace-nowrap font-black text-primary">{left} мин</strong>
      </span>
    </SiteLink>
  );
};

export default HomeBell;
