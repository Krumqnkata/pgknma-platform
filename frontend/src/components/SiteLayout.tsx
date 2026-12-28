import { Suspense } from "react";
import { Outlet, useLocation } from "react-router-dom";

import AIAssistant from "@/components/AIAssistant";
import AppLoadingScreen from "@/components/AppLoadingScreen";
import BackToTop from "@/components/BackToTop";
import CookieConsent from "@/components/CookieConsent";
import Footer from "@/components/Footer";
import Header from "@/components/Header";
import BottomNavigation from "@/components/BottomNavigation";
import PageErrorBoundary from "@/components/PageErrorBoundary";
import { PageAround } from "@/components/pages/PageAround";
import SiteNotice from "@/components/SiteNotice";
import PushOptInPrompt from "@/components/PushOptInPrompt";
import TeamBar from "@/components/TeamBar";
import { useAuth } from "@/hooks/use-auth";
import { useSettings } from "@/hooks/use-settings";
import { useIsSwitchedOff } from "@/hooks/use-shown-links";
import { isPreviewFrame } from "@/lib/preview-frame";
import FeatureDisabledPage from "@/pages/FeatureDisabledPage";

const SiteLayout = () => {
  const location = useLocation();
  const { settings } = useSettings();
  const { user } = useAuth();
  const isOff = useIsSwitchedOff();
  // „Регистрация“ says by itself that it is closed. Next to its form in the admin a page is always seen.
  const isClosed = !isPreviewFrame && location.pathname !== "/register" && isOff(location.pathname);

  return (
    <div className="flex min-h-screen flex-col bg-background pb-[var(--site-bottom-clearance)]">
      <SiteNotice />
      <Header />
      <BottomNavigation />
      {/* As high as the screen from the start: the footer must not be seen while the page comes and then jump away. */}
      <div id="main-content" tabIndex={-1} className="min-h-[calc(100svh-var(--site-header-height))] flex-1 outline-none">
        <PageErrorBoundary resetKey={location.pathname}>
          {/* Keep the header and navigation on screen while a page's code downloads. */}
          <Suspense fallback={<AppLoadingScreen fullScreen={false} />}>
            <div key={location.pathname} className="animate-in fade-in duration-300 motion-reduce:animate-none">
              {isClosed ? <FeatureDisabledPage /> : <PageAround><Outlet /></PageAround>}
            </div>
          </Suspense>
        </PageErrorBoundary>
      </div>
      <Footer />
      {!isPreviewFrame && (
        <>
          <BackToTop />
          {/* It would lie over the fields of the two small forms. */}
          {settings?.ai_assistant_enabled && !["/login", "/register"].includes(location.pathname) ? <AIAssistant /> : null}
          {user?.can_access_admin ? <TeamBar /> : null}
          <CookieConsent />
          <PushOptInPrompt />
        </>
      )}
    </div>
  );
};

export default SiteLayout;
