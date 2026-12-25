import { useLocation, Link, useNavigate } from "react-router-dom";
import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Dices, Home, MoveLeft } from "lucide-react";
import { InteriorPage, InteriorSection } from "@/components/InteriorPage";
import { SiteArt } from "@/components/art/SiteArt";
import { useJoke } from "@/hooks/use-joke";
import { useSEO } from "@/hooks/use-seo";
import { recordAction } from "@/lib/visit-stats";

const NotFound = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { joke, another } = useJoke("not_found");
  useSEO({ title: "Страницата не е намерена" });

  useEffect(() => {
    console.error(">[ERROR] SYSTEM FAILURE: ROUTE NOT FOUND:", location.pathname);
    recordAction({ kind: "not_found", detail: location.pathname });
  }, [location.pathname]);

  return (
    <InteriorPage>
      <InteriorSection className="flex min-h-[72vh] items-center">
        <div className="relative mx-auto w-full max-w-4xl overflow-hidden rounded-[2rem] border border-border/70 bg-card p-7 text-center shadow-2xl sm:p-12 lg:p-16">
          <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_0%,hsl(var(--primary)/0.18),transparent_45%),linear-gradient(to_right,hsl(var(--border)/0.18)_1px,transparent_1px),linear-gradient(to_bottom,hsl(var(--border)/0.18)_1px,transparent_1px)] bg-[size:auto,32px_32px,32px_32px]" aria-hidden="true" />
          <div className="relative">
            <SiteArt name="map" className="art-wiggle mx-auto block h-24 w-24 sm:h-28 sm:w-28" />
            <p className="mt-6 text-sm font-black uppercase tracking-[0.25em] text-primary">Грешка 404</p>
            <h1 className="mt-3 text-balance text-4xl font-black tracking-[-0.04em] sm:text-6xl">Тази страница отсъства</h1>
            <p aria-live="polite" className="mx-auto mt-5 max-w-xl text-pretty text-lg font-semibold leading-relaxed sm:text-xl">{joke}</p>
            <Button type="button" variant="ghost" size="sm" className="mt-2 gap-2 text-muted-foreground" onClick={another}>
              <Dices className="h-4 w-4" aria-hidden="true" />
              Друго оправдание
            </Button>
            <p className="mx-auto mt-4 max-w-xl text-pretty text-sm leading-relaxed text-muted-foreground">Адресът <span className="break-all font-semibold text-foreground">{location.pathname}</span> не води до активна страница.</p>
            <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
              <Button onClick={() => navigate(-1)} variant="outline" size="lg"><MoveLeft className="h-5 w-5" />Назад</Button>
              <Button asChild size="lg"><Link to="/"><Home className="h-5 w-5" />Към началото</Link></Button>
            </div>
          </div>
        </div>
      </InteriorSection>
    </InteriorPage>
  );
};

export default NotFound;
