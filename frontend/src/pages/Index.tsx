import type { ComponentType } from "react";

import Events from "@/components/Events";
import Hero from "@/components/Hero";
import NewsGrid from "@/components/NewsGrid";
import RevealOnScroll from "@/components/RevealOnScroll";
import HomeBenefits from "@/components/home/HomeBenefits";
import HomeFinalCTA from "@/components/home/HomeFinalCTA";
import HomeGallery from "@/components/home/HomeGallery";
import HomeMemeWinner from "@/components/home/HomeMemeWinner";
import WelcomeCard from "@/components/home/WelcomeCard";
import { useSiteContent } from "@/hooks/use-site-content";
import type { HomeSection } from "@/lib/site-content";

const SECTIONS: Record<HomeSection, ComponentType> = {
  news: NewsGrid, events: Events, meme: HomeMemeWinner, gallery: HomeGallery, benefits: HomeBenefits, final: HomeFinalCTA,
};

/** The order of the parts, and which of them are shown, is chosen in „Начална страница“ in the admin. */
const Index = () => {
  const { sections } = useSiteContent().home;

  return (
    <main className="relative isolate overflow-hidden bg-background">
      <Hero />
      <WelcomeCard />
      <div id="home-parts" className="scroll-mt-[calc(var(--site-header-height)+var(--header-greeting-height))]" />
      {sections.filter(({ key, visible }) => visible && SECTIONS[key]).map(({ key }) => {
        const Section = SECTIONS[key];
        return <RevealOnScroll key={key}><Section /></RevealOnScroll>;
      })}
    </main>
  );
};

export default Index;
