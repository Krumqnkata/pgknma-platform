import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { ThemeProvider } from "@/components/ThemeProvider";
import { lazy, Suspense } from "react";
import { AuthProvider } from "@/contexts/AuthContext";
import MaintenancePage from "./pages/MaintenancePage";
import { SettingsProvider } from "@/contexts/SettingsContext";
import { useSettings } from "@/hooks/use-settings";
import FeatureDisabledPage from "./pages/FeatureDisabledPage";
import ScrollToTop from "./components/ScrollToTop";
import PwaInstallBanner from "@/components/PwaInstallBanner";
import OfflineStatusToast from "@/components/OfflineStatusToast";
import SEOManager from "@/components/SEOManager";
import SiteLayout from "@/components/SiteLayout";
import PageErrorBoundary from "@/components/PageErrorBoundary";
import AppLoadingScreen from "@/components/AppLoadingScreen";
import { AccessibilityProvider } from "@/contexts/AccessibilityProvider";
import AccessibilityColorFilters from "@/components/accessibility/AccessibilityColorFilters";
import ReadingGuide from "@/components/accessibility/ReadingGuide";
import SelectionReader from "@/components/accessibility/SelectionReader";
import SkipToContent from "@/components/accessibility/SkipToContent";
import PageViewTracker from "@/components/PageViewTracker";
import { SiteContentProvider } from "@/contexts/SiteContentContext";
import { PencilProvider } from "@/components/pencil/PencilProvider";
import { isPreviewFrame } from "@/lib/preview-frame";
import { SITE_THEME_NAMES } from "@/lib/themes";

const Index = lazy(() => import("@/pages/Index"));
const News = lazy(() => import("@/pages/News"));
const Gallery = lazy(() => import("@/pages/Gallery"));
const GalleryAlbum = lazy(() => import("@/pages/GalleryAlbum"));
const SchoolCalendar = lazy(() => import("@/pages/SchoolCalendar"));
const BellSuggest = lazy(() => import("@/pages/BellSuggest"));
const WeeklyPoll = lazy(() => import("@/pages/WeeklyPoll"));
const MemeOfTheWeek = lazy(() => import("@/pages/MemeOfTheWeek"));
const NotFound = lazy(() => import("@/pages/NotFound"));
const Contact = lazy(() => import("@/pages/Contact"));
const PrivacyPolicy = lazy(() => import("@/pages/PrivacyPolicy"));
const TermsOfService = lazy(() => import("@/pages/TermsOfService"));
const Developers = lazy(() => import("@/pages/Developers"));
const Post = lazy(() => import("@/pages/Post"));
const Program = lazy(() => import("@/pages/Program"));
const MyProfilePage = lazy(() => import("@/pages/MyProfilePage"));
const PublicProfilePage = lazy(() => import("@/pages/PublicProfilePage"));
const ProtectedRoute = lazy(() => import("@/components/ProtectedRoute"));
const Changelog = lazy(() => import("@/pages/Changelog"));
const TVScreen = lazy(() => import("@/pages/TVScreen"));
const FAQ = lazy(() => import("@/pages/FAQ"));
const Gamification = lazy(() => import("@/pages/Gamification"));
const Games = lazy(() => import("@/pages/Games"));
const EmailVerification = lazy(() => import("@/pages/EmailVerification"));
const EasterEgg = lazy(() => import("@/pages/EasterEgg"));
const NotificationTarget = lazy(() => import("@/pages/NotificationTarget"));
const Login = lazy(() => import("@/pages/Login"));
const Register = lazy(() => import("@/pages/Register"));
const SitePage = lazy(() => import("@/pages/SitePage"));
const Preview = lazy(() => import("@/pages/Preview"));

const AppContent = () => {
  const { settings: settingsData, isLoading } = useSettings();
  const isTVRoute = window.location.pathname === "/tv";

  // Show loading screen if any critical data is still loading
  if (isLoading && !isTVRoute) {
    return <AppLoadingScreen />;
  }

  // A transient status request failure must never replace the whole site.
  // Maintenance is shown only when a successful or cached response explicitly enables it.
  if (!isTVRoute && settingsData?.maintenance_mode) {
    return <div id="main-content" tabIndex={-1} className="outline-none"><MaintenancePage isBackendError={false} /></div>;
  }

  return (
    <ThemeProvider
      attribute="data-theme"
      defaultTheme="system"
      enableSystem
      themes={[...SITE_THEME_NAMES]}
      disableTransitionOnChange
    >
      {!isPreviewFrame && <PwaInstallBanner />}
      <OfflineStatusToast />
      <AuthProvider>
          <TooltipProvider>
            <Toaster />
            <Sonner />
            <BrowserRouter>
                {!isPreviewFrame && <PageViewTracker />}
                <ScrollToTop />
                <SEOManager />
              <PencilProvider>
              <Suspense fallback={<AppLoadingScreen />}>
                <Routes>
                  <Route element={<SiteLayout />}>
                  <Route path="/" element={<Index />} />
                  <Route path="/news" element={<News />} />
                  <Route path="/gallery" element={<Gallery />} />
                  <Route path="/gallery/:id" element={<GalleryAlbum />} />
                  <Route path="/post/:id" element={<Post />} />
                  <Route path="/notification/:id" element={<NotificationTarget />} />
                  <Route path="/events" element={<SchoolCalendar />} />
                  <Route path="/program" element={<Program />} />
                  <Route path="/bell-suggest" element={settingsData?.enable_bell_suggestions ? <BellSuggest /> : <FeatureDisabledPage />} />
                  <Route path="/weekly-poll" element={settingsData?.enable_weekly_poll ? <WeeklyPoll /> : <FeatureDisabledPage />} />
                  <Route path="/meme-of-the-week" element={settingsData?.enable_meme_of_the_week ? <MemeOfTheWeek /> : <FeatureDisabledPage />} />
                  <Route path="/changelog" element={<Changelog />} />
                  <Route path="/profile" element={<ProtectedRoute><MyProfilePage /></ProtectedRoute>} />
                  <Route path="/users/:username" element={<PublicProfilePage />} />
                  <Route path="/login" element={<Login />} />
                  <Route path="/register" element={<Register />} />

                  <Route path="/contact" element={<Contact />} />
                  <Route path="/privacy-policy" element={<PrivacyPolicy />} />
                  <Route path="/terms-of-service" element={<TermsOfService />} />
                  <Route path="/developers" element={<Developers />} />
                  <Route path="/faq" element={<FAQ />} />
                  <Route path="/gamification" element={<Gamification />} />
                  <Route path="/games" element={<Games />} />
                  <Route path="/games/:slug" element={<Games />} />
                  <Route path="/verify-email" element={<EmailVerification />} />
                  <Route path="/easter-egg" element={<EasterEgg />} />
                  <Route path="/preview/:key" element={<Preview />} />
                  {/* The pages from „Страници“ in the admin. The addresses above come before them. */}
                  <Route path="/:slug" element={<SitePage />} />
                  <Route path="*" element={<NotFound />} />
                  </Route>
                  <Route path="/tv" element={<PageErrorBoundary resetKey="tv-screen" variant="tv"><TVScreen /></PageErrorBoundary>} />
                </Routes>
              </Suspense>
              </PencilProvider>
            </BrowserRouter>
          </TooltipProvider>
      </AuthProvider>
    </ThemeProvider>
  );
};

const App = () => {
  return (
    <SettingsProvider>
      <SiteContentProvider>
      <AccessibilityProvider>
        <SkipToContent />
        <AccessibilityColorFilters />
        <ReadingGuide />
        <SelectionReader />
        <AppContent />
      </AccessibilityProvider>
      </SiteContentProvider>
    </SettingsProvider>
  );
};

export default App;
