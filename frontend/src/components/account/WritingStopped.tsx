import { Link } from "react-router-dom";
import { PencilOff } from "lucide-react";

import type { User } from "@/lib/api";
import { formatSiteDate } from "@/lib/date-time";
import { cn } from "@/lib/utils";

/** In place of the forms for comments, memes and songs while the team has stopped the person from writing. */
export const WritingStopped = ({ stopped, className }: { stopped: NonNullable<User["writing_stopped"]>; className?: string }) => (
  <div className={cn("flex gap-3 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm leading-relaxed sm:p-5", className)}>
    <PencilOff className="mt-0.5 h-5 w-5 shrink-0 text-amber-700 dark:text-amber-300" aria-hidden="true" />
    <div>
      <p className="font-bold">До {formatSiteDate(stopped.until, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })} ч. можете само да четете и да гласувате.</p>
      <p className="mt-1">Причина: {stopped.reason}</p>
      <p className="mt-1 text-muted-foreground">Ако мислите, че е грешка, <Link to="/contact" className="font-semibold text-primary underline underline-offset-4">пишете на екипа</Link>.</p>
    </div>
  </div>
);
