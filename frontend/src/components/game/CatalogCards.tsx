import { Award, Sparkles } from 'lucide-react';

import { Badge } from '@/components/ui/badge';
import type { CatalogBadge, CatalogReward } from '@/lib/api';
import { formatSiteDate } from '@/lib/date-time';
import { avatarFrameStyle, profileBorderStyle, profileThemeStyle, REWARD_KINDS, rewardIcon, rewardTitles, safeRewardColor } from '@/lib/digital-rewards';
import { gameIcon } from '@/lib/game-icons';

const rarityLabels = { common: 'Обикновена', rare: 'Рядка', epic: 'Епична', seasonal: 'Сезонна' };

function RewardPreview({ reward }: { reward: CatalogReward }) {
  const visuals = [{ ...reward, selected: true }];
  const Icon = gameIcon(rewardIcon(visuals), Sparkles);
  const color = safeRewardColor(reward.config.color, '#8b5cf6');
  return (
    <div className="flex min-h-36 items-center justify-center rounded-xl border bg-background p-5" aria-label={`Преглед: ${reward.title}`}>
      {reward.kind === 'avatar_frame' ? (
        <div style={avatarFrameStyle(visuals)} className="flex size-20 items-center justify-center rounded-full bg-muted text-2xl font-bold text-muted-foreground">А</div>
      ) : reward.kind === 'user_title' ? (
        <span className="max-w-full rounded-full border px-4 py-2 text-center text-sm font-bold [overflow-wrap:anywhere]" style={{ borderColor: color, color }}>{rewardTitles(visuals)[0]}</span>
      ) : reward.kind === 'special_icon' ? (
        <Icon className="size-12" style={{ color }} aria-hidden="true" />
      ) : (
        <div className="w-full max-w-56 rounded-xl border-2 bg-card p-4" style={{ ...profileBorderStyle(visuals), ...profileThemeStyle(visuals) }}>
          <div className="mb-3 size-8 rounded-full bg-muted" />
          <div className="h-2 w-2/3 rounded bg-foreground/20" />
          <div className="mt-2 h-2 w-full rounded bg-foreground/10" />
        </div>
      )}
    </div>
  );
}

function UnlockCondition({ badge }: { badge: CatalogBadge }) {
  return (
    <>
      <p className="text-sm leading-relaxed text-muted-foreground">{badge.condition}</p>
      {badge.ends_at && <p className="mt-1 text-xs text-muted-foreground">Налично до {formatSiteDate(badge.ends_at)}</p>}
    </>
  );
}

/** A badge in „Открий наградите“, and next to its form in the admin. */
export function CatalogBadgeCard({ badge }: { badge: CatalogBadge }) {
  const Icon = gameIcon(badge.icon, Award);
  return (
    <article className="min-w-0 rounded-2xl border bg-card p-5 [overflow-wrap:anywhere]">
      <div className="mb-4 flex min-h-36 items-center justify-center rounded-xl border border-primary/15 bg-primary/5"><Icon className="size-16 text-primary" aria-hidden="true" /></div>
      <div className="mb-3 flex flex-wrap gap-2"><Badge variant="secondary">Значка</Badge><Badge variant="outline">{rarityLabels[badge.rarity]}</Badge>{badge.points_reward > 0 && <Badge variant="outline">+{badge.points_reward} точки</Badge>}</div>
      <h3 className="text-lg font-bold">{badge.title}</h3>
      <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{badge.description}</p>
      <div className="mt-4 border-t pt-3"><p className="mb-1 text-xs font-bold uppercase tracking-wide">Как се отключва</p><UnlockCondition badge={badge} /></div>
    </article>
  );
}

export function CatalogRewardCard({ reward }: { reward: CatalogReward }) {
  return (
    <article className="min-w-0 rounded-2xl border bg-card p-5 [overflow-wrap:anywhere]">
      <RewardPreview reward={reward} />
      <Badge variant="secondary" className="mb-3 mt-4">{REWARD_KINDS[reward.kind]}</Badge>
      <h3 className="text-lg font-bold">{reward.title}</h3>
      {reward.badges.length > 0 && (
        <div className="mt-4 border-t pt-3">
          <p className="mb-3 text-xs font-bold uppercase tracking-wide">{reward.badges.length > 1 ? 'Отключи с една от значките' : 'Отключи със значката'}</p>
          <ul className="space-y-3">{reward.badges.map((badge) => <li key={badge.slug}><p className="mb-1 text-sm font-semibold">{badge.title}</p><UnlockCondition badge={badge} /></li>)}</ul>
        </div>
      )}
    </article>
  );
}
