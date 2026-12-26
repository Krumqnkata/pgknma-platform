import { CheckCircle2, Circle, Target } from 'lucide-react';

import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import type { GamificationMission } from '@/lib/api';
import { formatSiteDateTime } from '@/lib/date-time';
import { cn } from '@/lib/utils';

/** A mission in „Активни мисии“, and next to its form in the admin. */
const MissionCard = ({ mission }: { mission: GamificationMission }) => (
  <Card className="overflow-hidden">
    <CardHeader className="border-b border-border/60 bg-gradient-to-r from-violet-500/10 to-transparent">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <CardTitle className="flex items-start gap-2 break-words text-xl [overflow-wrap:anywhere]">
            <Target className="mt-0.5 h-5 w-5 shrink-0 text-violet-500" aria-hidden="true" />
            <span>{mission.title}</span>
          </CardTitle>
          <CardDescription className="mt-1">{mission.description}</CardDescription>
        </div>
        <Badge className="shrink-0 bg-violet-600 text-white hover:bg-violet-600">
          +{mission.reward_points}
        </Badge>
      </div>
    </CardHeader>
    <CardContent className="pt-5 sm:pt-6">
      <div className="mb-4 flex items-center gap-3">
        <Progress value={mission.progress_percent} className="h-2.5" />
        <span className="text-sm font-bold tabular-nums">{mission.progress_percent}%</span>
      </div>
      <ul className="space-y-3">
        {mission.requirements.map((requirement) => (
          <li key={requirement.key} className="flex items-start gap-2.5 text-sm">
            {requirement.complete
              ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" aria-hidden="true" />
              : <Circle className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />}
            <span className={cn('min-w-0 flex-1', requirement.complete && 'text-muted-foreground line-through')}>
              {requirement.label}
            </span>
            <span className="shrink-0 tabular-nums text-muted-foreground">
              {requirement.current}/{requirement.target}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-4 border-t border-border/60 pt-3 text-xs text-muted-foreground">
        До {formatSiteDateTime(mission.end_date, { dateStyle: 'medium', timeStyle: 'short' })}
      </p>
    </CardContent>
  </Card>
);

export default MissionCard;
