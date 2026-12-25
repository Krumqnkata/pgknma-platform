import { Link } from "react-router-dom";

import { InteriorPage, InteriorSection } from "@/components/InteriorPage";
import { SiteArt } from "@/components/art/SiteArt";
import { SiteText } from "@/components/pencil/SiteText";
import { Button } from "@/components/ui/button";

const FeatureDisabledPage = () => (
  <InteriorPage>
    <InteriorSection className="flex min-h-[70vh] items-center">
      <div className="mx-auto max-w-xl rounded-3xl border border-border/70 bg-card p-8 text-center shadow-xl sm:p-12">
        <SiteArt name="lock" className="art-wiggle mx-auto mb-6 block h-20 w-20" />
        <h1 className="text-balance text-3xl font-black tracking-tight sm:text-4xl"><SiteText doc="closed" at="off_title" /></h1>
        <p className="mx-auto mb-8 mt-4 max-w-md leading-relaxed text-muted-foreground"><SiteText doc="closed" at="off_text" long /></p>
        <Button asChild><Link to="/">Към началната страница</Link></Button>
      </div>
    </InteriorSection>
  </InteriorPage>
);

export default FeatureDisabledPage;
