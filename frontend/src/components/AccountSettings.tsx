import { useRef, useState } from "react";
import type { CredentialResponse } from "@react-oauth/google";
import { GoogleLoginButton } from "@/components/auth/GoogleLoginButton";
import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, Loader2, LockKeyhole, Palette, ShieldCheck, UserRound } from "lucide-react";
import { useSearchParams } from "react-router-dom";

import AccountCredentialSettings from "@/components/account/AccountCredentialSettings";
import EmailSettings from "@/components/account/EmailSettings";
import { LeaveAccount } from "@/components/account/LeaveAccount";
import PersonalDataExportCard from "@/components/PersonalDataExportCard";
import ProfileAvatarSettings from "@/components/ProfileAvatarSettings";
import PublicProfileSettingsCard from '@/components/PublicProfileSettingsCard';
import NotificationPreferencesCard from '@/components/NotificationPreferencesCard';
import ThemeSettingsCard from '@/components/ThemeSettingsCard';
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/use-auth";
import { useToast } from "@/hooks/use-toast";
import { linkGoogleAccount } from "@/lib/api";

const AccountSettings = () => {
  const { toast } = useToast();
  const { updateUser, user } = useAuth();
  const [googleLinkPassword, setGoogleLinkPassword] = useState("");
  const googleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedSection = searchParams.get('section');
  const settingsSection = ['profile', 'preferences', 'security'].includes(requestedSection ?? '') ? requestedSection! : 'profile';

  const openSection = (section: string) => {
    const next = new URLSearchParams(window.location.search);
    // One click calls this twice, on focus and on press; a second record would break "Back".
    if (next.get('section') === section) return;
    next.set('tab', 'settings');
    next.set('section', section);
    setSearchParams(next);
  };

  const googleLinkMutation = useMutation({
    mutationFn: ({ credential, currentPassword }: { credential: string; currentPassword: string }) => linkGoogleAccount(credential, currentPassword),
    onSuccess: (data) => {
      setGoogleLinkPassword("");
      if (user) updateUser({ ...user, has_google: true });
      toast({ title: "Google е свързан", description: data.detail || "Вече можете да влизате и с Google." });
    },
    onError: (error: Error) => toast({ title: "Грешка", description: error.message, variant: "destructive" }),
  });

  const handleGoogleLink = (response: CredentialResponse) => {
    if (!response.credential) {
      toast({ title: "Грешка", description: "Google не потвърди профила ви. Опитайте пак.", variant: "destructive" });
      return;
    }
    googleLinkMutation.mutate({ credential: response.credential, currentPassword: googleLinkPassword });
  };

  return (
    <Tabs value={settingsSection} onValueChange={openSection} className="space-y-5">
      <TabsList aria-label="Групи настройки" className="grid h-auto w-full grid-cols-3 gap-1 rounded-xl bg-muted/60 p-1">
        <TabsTrigger value="profile" className="min-h-12 flex-col gap-1 whitespace-normal px-1 text-xs sm:flex-row sm:gap-2 sm:text-sm"><UserRound className="size-4 shrink-0" aria-hidden="true" />Профил</TabsTrigger>
        <TabsTrigger value="preferences" className="min-h-12 flex-col gap-1 whitespace-normal px-1 text-xs sm:flex-row sm:gap-2 sm:text-sm"><Palette className="size-4 shrink-0" aria-hidden="true" />Предпочитания</TabsTrigger>
        <TabsTrigger value="security" className="min-h-12 flex-col gap-1 whitespace-normal px-1 text-xs sm:flex-row sm:gap-2 sm:text-sm"><LockKeyhole className="size-4 shrink-0" aria-hidden="true" />Вход и сигурност</TabsTrigger>
      </TabsList>
      <TabsContent value="profile" className="space-y-5">
        <ProfileAvatarSettings />
        <PublicProfileSettingsCard />
      </TabsContent>
      <TabsContent value="preferences" className="space-y-5">
        <ThemeSettingsCard />
        <NotificationPreferencesCard />
      </TabsContent>
      <TabsContent value="security" className="space-y-5">
        <div className="flex items-start gap-3 rounded-2xl border border-primary/20 bg-primary/5 p-4 text-sm leading-relaxed text-muted-foreground">
          <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          <p>Влиза се с потребителското име или с имейла. След нова парола всички други устройства се отписват.</p>
        </div>
        <AccountCredentialSettings />

        <div className="grid gap-6 xl:grid-cols-2">
          <EmailSettings />
          <Card className="h-fit overflow-hidden transition-[box-shadow,border-color] duration-300 hover:border-primary/25 hover:shadow-lg">
            <CardHeader className="border-b border-border/60 bg-gradient-to-r from-primary/10 to-transparent">
              <CardTitle>Вход с Google</CardTitle>
              <CardDescription>{user?.has_google ? "Свързан е. Влизате с един бутон." : "Свържете Google акаунт със същия имейл. При профили с парола се изисква текущата парола."}</CardDescription>
            </CardHeader>
            {!user?.has_google && <CardContent className="space-y-4 pt-6">
              <div className="max-w-sm space-y-2.5">
                <label htmlFor="google-link-password" className="text-sm font-medium">Текуща парола</label>
                <Input id="google-link-password" type="password" autoComplete="current-password" value={googleLinkPassword} onChange={(event) => setGoogleLinkPassword(event.target.value)} placeholder="••••••••" />
              </div>
              <div className="max-w-full overflow-hidden">
                {googleClientId ? (
                  <GoogleLoginButton onSuccess={handleGoogleLink} onError={() => toast({ title: "Грешка", description: "Връзката с Google не успя. Опитайте пак.", variant: "destructive" })} theme="filled_blue" shape="rectangular" text="continue_with" width="300" />
                ) : (
                  <p className="text-sm text-muted-foreground">Входът с Google още не е конфигуриран.</p>
                )}
              </div>
              {googleLinkMutation.isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />Свързване с Google…</p>}
            </CardContent>}
          </Card>

        </div>
        <PersonalDataExportCard />

        <LeaveAccount />
      </TabsContent>
    </Tabs>
  );
};

export default AccountSettings;
