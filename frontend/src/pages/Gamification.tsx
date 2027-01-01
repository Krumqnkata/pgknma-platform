import { LogIn, Trophy } from 'lucide-react';
import { Link } from 'react-router-dom';

import { InteriorPage, InteriorSection, PageHero, SectionHeading } from '@/components/InteriorPage';
import GamificationStatistics from '@/components/GamificationStatistics';
import GamificationCatalog from '@/components/GamificationCatalog';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/hooks/use-auth';
import { useGoToLogin } from '@/hooks/use-go-to-login';
import { SiteText } from '@/components/pencil/SiteText';
import { useSiteContent } from '@/hooks/use-site-content';

export default function Gamification() {
  const { user, isLoading } = useAuth();
  const goToLogin = useGoToLogin();
  const { questions } = useSiteContent().points;

  return (
    <InteriorPage>
      <PageHero
        path="/gamification"
        art="trophy"
        actions={(
          <>
            {user ? (
              <Button asChild size="lg" className="gap-2"><a href="#leaderboard"><Trophy className="size-4" aria-hidden="true" />Вижте моето място</a></Button>
            ) : (
              <Button size="lg" className="gap-2" disabled={isLoading} onClick={goToLogin}><LogIn className="size-4" aria-hidden="true" />Влезте и се включете</Button>
            )}
            <Button asChild size="lg" variant="outline"><a href="#how-it-works">Как работи?</a></Button>
            <Button asChild size="lg" variant="outline"><Link to="/games">Играйте и печелете точки</Link></Button>
          </>
        )}
      >
        <p className="mt-5 text-sm text-muted-foreground">Вашето темпо. Вашите постижения. Класацията е по желание.</p>
      </PageHero>

      <InteriorSection>
        <div id="leaderboard" className="scroll-mt-24">
          <SectionHeading eyebrow="Общността в числа" title="Класация и статистика" description="Вижте кой води тази седмица, този месец и общо — и къде се нареждате вие." />
          <GamificationStatistics />
        </div>
      </InteriorSection>

      <GamificationCatalog />

      <InteriorSection className="border-t border-border/60" containerClassName="max-w-3xl">
        <SectionHeading title="Преди да започнете" description="Няколко полезни отговора за точките и наградите." />
        <Accordion type="single" collapsible>
          {questions.map((_, index) => (
            <AccordionItem key={index} value={`question-${index}`}>
              <AccordionTrigger className="text-left"><SiteText doc="points" at={["questions", index, "question"]} /></AccordionTrigger>
              <AccordionContent className="leading-relaxed text-muted-foreground"><SiteText doc="points" at={["questions", index, "answer"]} long /></AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </InteriorSection>
    </InteriorPage>
  );
}
