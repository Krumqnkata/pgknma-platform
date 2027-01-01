import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Gift, Trophy } from 'lucide-react';

import { CatalogBadgeCard, CatalogRewardCard } from '@/components/game/CatalogCards';
import { InteriorSection, SectionHeading } from '@/components/InteriorPage';
import { ContentSkeleton, QueryErrorState } from '@/components/query/QueryStates';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { useAuth } from '@/hooks/use-auth';
import { useGoToLogin } from '@/hooks/use-go-to-login';
import { getGamificationCatalog } from '@/lib/api';
import { REWARD_KINDS } from '@/lib/digital-rewards';
import { gameIcon } from '@/lib/game-icons';

const activityLinks: Record<string, { path: string; label: string }> = {
  post_read: { path: '/news', label: 'Към новините' },
  comment: { path: '/news', label: 'Намерете тема' },
  calendar_visit: { path: '/events', label: 'Към календара' },
  poll_vote: { path: '/weekly-poll', label: 'Към анкетата' },
  song_approved: { path: '/bell-suggest', label: 'Предложете песен' },
  meme_approved: { path: '/meme-of-the-week', label: 'Към меметата' },
  game_quiz: { path: '/games/quiz', label: 'Към викторината' },
  game_word: { path: '/games/word', label: 'Познайте думата' },
  game_code: { path: '/games/code', label: 'Разбийте кода' },
  game_robot: { path: '/games/robot', label: 'Подредете алгоритъма' },
  game_memory: { path: '/games/memory', label: 'Открийте двойките' },
  game_hunt: { path: '/games/hunt', label: 'Лов на следи' },
};

export default function GamificationCatalog() {
  const { user } = useAuth();
  const goToLogin = useGoToLogin();
  const [filter, setFilter] = useState('all');
  const catalog = useQuery({
    queryKey: ['gamification-catalog'], queryFn: getGamificationCatalog, staleTime: 30_000,
  });
  const data = catalog.data;
  const filters = [
    { key: 'all', label: 'Всички' }, { key: 'badges', label: 'Значки' },
    ...Object.entries(REWARD_KINDS).map(([key, label]) => ({ key, label })),
  ];
  const rewards = data?.rewards.filter((reward) => filter === 'all' || filter === reward.kind) ?? [];
  const badges = filter === 'all' || filter === 'badges' ? data?.badges ?? [] : [];

  return (
    <>
      <InteriorSection className="border-y border-border/60 bg-muted/20">
        <div id="how-it-works" className="scroll-mt-24">
          <SectionHeading eyebrow="Всяко действие е от значение" title="Как се печелят точки?" description="Актуалните правила за участие. Дневният лимит е броят действия, за които се начисляват точки за един ден." />
          {catalog.isPending ? <ContentSkeleton variant="list" count={3} label="Зареждане на правилата" /> : catalog.isError ? (
            <QueryErrorState title="Правилата и наградите не могат да бъдат заредени" onRetry={() => void catalog.refetch()} />
          ) : data?.point_rules.length ? (
            <>
              <Table aria-label="Правила за печелене на точки" className="table-fixed">
                <TableHeader><TableRow>
                  <TableHead scope="col" className="w-[50%] px-2 text-[10px] tracking-normal sm:px-4 sm:text-xs">Действие и условия</TableHead>
                  <TableHead scope="col" className="w-[20%] px-2 text-[10px] tracking-normal sm:px-4 sm:text-xs">Точки</TableHead>
                  <TableHead scope="col" className="w-[30%] px-2 text-[10px] tracking-normal sm:px-4 sm:text-xs">Дневен лимит</TableHead>
                </TableRow></TableHeader>
                <TableBody>{data.point_rules.map((rule) => {
                  const link = activityLinks[rule.action];
                  return (
                    <TableRow key={rule.action}>
                      <TableCell className="p-2 sm:p-4">
                        <p className="font-semibold">{rule.title}</p>
                        <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{rule.note}</p>
                        {rule.active && link && <Link to={link.path} className="mt-1 inline-flex min-h-11 items-center rounded text-xs font-semibold text-primary underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">{link.label}</Link>}
                      </TableCell>
                      <TableCell className="p-2 font-bold tabular-nums sm:p-4">{rule.active ? `+${rule.points}` : <span className="text-xs font-normal text-muted-foreground">Неактивно</span>}</TableCell>
                      <TableCell className="p-2 text-xs sm:p-4 sm:text-sm">{!rule.active ? '—' : rule.daily_limit === null ? 'Без дневен лимит' : `${rule.daily_limit} на ден`}</TableCell>
                    </TableRow>
                  );
                })}</TableBody>
              </Table>
              <p className="mt-3 text-xs leading-relaxed text-muted-foreground">Точките се отчитат след вход в профила. Дневните лимити се прилагат по часовата зона на сайта. Повторение на вече отчетено действие не носи нови точки.</p>
            </>
          ) : <p className="text-sm text-muted-foreground">В момента няма публикувани правила за точки.</p>}
        </div>
      </InteriorSection>

      <InteriorSection>
        <div id="levels" className="scroll-mt-24">
          <SectionHeading
            eyebrow="Стъпка по стъпка"
            title="Нивата в блога"
            description="Всяко ниво се достига с определен общ брой точки. Вижте всички нива и точките, нужни за всяко от тях."
            action={!catalog.isError && data?.levels && <Badge variant="secondary" className="px-4 py-2 text-sm">Общо {data.levels.length} {data.levels.length === 1 ? 'ниво' : 'нива'}</Badge>}
          />
          {catalog.isPending ? <ContentSkeleton count={3} label="Зареждане на нивата" /> : catalog.isError || !data?.levels ? (
            <p className="text-sm text-muted-foreground">Информацията за нивата временно не е достъпна.</p>
          ) : data.levels.length ? (
            <ol className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="Всички нива">
              {data.levels.map((level, index) => {
                const Icon = gameIcon(level.icon, Trophy);
                return (
                  <li key={level.number} className="min-w-0 rounded-2xl border bg-card p-5 [overflow-wrap:anywhere]">
                    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                      <span className="flex size-12 items-center justify-center rounded-xl bg-primary/10 text-primary"><Icon className="size-6" aria-hidden="true" /></span>
                      {index === data.levels.length - 1 && <Badge variant="outline">Най-високо ниво</Badge>}
                    </div>
                    <p className="text-xs font-bold uppercase tracking-wide text-primary">Ниво {level.number}</p>
                    <h3 className="mt-1 text-lg font-bold">{level.title}</h3>
                    <p className="mt-3 text-sm tabular-nums text-muted-foreground">От {level.minimum_points.toLocaleString('bg-BG')} точки</p>
                  </li>
                );
              })}
            </ol>
          ) : <p className="text-sm text-muted-foreground">Все още няма добавени нива.</p>}
        </div>
      </InteriorSection>

      <InteriorSection>
        <div id="rewards" className="scroll-mt-24">
          <SectionHeading eyebrow="Намерете следващата си цел" title="Открийте наградите" description="Разгледайте наличните значки и дигитални награди и вижте как се отключват. Активирате спечелените награди от профила си." action={user ? <Button asChild variant="outline"><Link to="/profile?tab=progress">Към моите награди</Link></Button> : <Button variant="outline" onClick={goToLogin}>Влезте за своите награди</Button>} />
          {catalog.isPending ? <ContentSkeleton count={3} label="Зареждане на наградите" /> : catalog.isError ? (
            <p className="text-sm text-muted-foreground">Каталогът временно е недостъпен. Използвайте „Опитайте отново“ при правилата по-горе.</p>
          ) : (
            <>
              <div className="mb-6 flex flex-wrap gap-2" role="group" aria-label="Вид награда">
                {filters.map(({ key, label }) => <Button key={key} variant={filter === key ? 'default' : 'outline'} size="sm" aria-pressed={filter === key} onClick={() => setFilter(key)}>{label}</Button>)}
              </div>
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {badges.map((badge) => <CatalogBadgeCard key={badge.slug} badge={badge} />)}
                {rewards.map((reward) => <CatalogRewardCard key={reward.key} reward={reward} />)}
              </div>
              {!badges.length && !rewards.length && <div className="rounded-2xl border border-dashed p-8 text-center"><Gift className="mx-auto mb-3 size-8 text-muted-foreground" aria-hidden="true" /><p className="text-sm text-muted-foreground">В момента няма налични награди в тази категория.</p></div>}
            </>
          )}
        </div>
      </InteriorSection>
    </>
  );
}
