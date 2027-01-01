import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Eye, EyeOff, KeyRound, Loader2, UserRoundPen, XCircle } from "lucide-react";
import { useForm } from "react-hook-form";
import * as z from "zod";

import { ConfirmWithGoogle } from "@/components/account/ConfirmWithGoogle";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/use-auth";
import { getPasswordsMatch, usePasswordValidation, useUsernameValidation } from "@/hooks/use-credential-validation";
import { useToast } from "@/hooks/use-toast";
import { changeUsername, updateUserPassword, type PasswordChangeData, type UsernameChangeData } from "@/lib/api";

const passwordSchema = (hasPassword: boolean) => z.object({
  current_password: hasPassword ? z.string().min(1, "Напишете сегашната си парола, за да потвърдим, че сте вие.") : z.string(),
  new_password: z.string().min(1, "Напишете новата парола."),
  new_password_confirm: z.string(),
});

/** Who signs in with Google has no password, so nothing may wait for it: the field is not even shown. */
const usernameSchema = (hasPassword: boolean) => z.object({
  current_password: hasPassword ? z.string().min(1, "Напишете сегашната си парола, за да потвърдим, че сте вие.") : z.string(),
  new_username: z.string().min(3, "Името е твърде кратко. Нужни са поне 3 символа."),
});

const AccountCredentialSettings = () => {
  const { toast } = useToast();
  const { user, updateUser, renew } = useAuth();
  const [showNewPassword, setShowNewPassword] = useState(false);
  const hasPassword = user?.has_password !== false;

  const passwordForm = useForm<z.infer<ReturnType<typeof passwordSchema>>>({
    resolver: zodResolver(passwordSchema(hasPassword)),
    defaultValues: { current_password: "", new_password: "", new_password_confirm: "" },
    mode: "onChange",
  });
  const usernameForm = useForm<z.infer<ReturnType<typeof usernameSchema>>>({
    resolver: zodResolver(usernameSchema(hasPassword)),
    defaultValues: { current_password: "", new_username: "" },
    mode: "onChange",
  });

  const newUsername = usernameForm.watch("new_username");
  const newPassword = passwordForm.watch("new_password");
  const passwordConfirmation = passwordForm.watch("new_password_confirm");
  const usernameValidation = useUsernameValidation(newUsername, user?.username);
  const passwordValidation = usePasswordValidation(newPassword);
  const passwordsMatch = getPasswordsMatch(newPassword, passwordConfirmation);
  const canChangeUsername = usernameValidation.isValid === true && !usernameValidation.isChecking;
  const canChangePassword = passwordValidation.isValid === true && passwordsMatch === true && !passwordValidation.isChecking;

  const usernameMutation = useMutation({
    mutationFn: changeUsername,
    onSuccess: ({ user: renamed }) => {
      toast({ title: "Готово", description: `Вече сте ${renamed.username}.` });
      usernameForm.reset();
      updateUser(renamed);
    },
    onError: (error: Error) => toast({ title: "Грешка", description: error.message, variant: "destructive" }),
  });
  const passwordMutation = useMutation({
    mutationFn: updateUserPassword,
    onSuccess: ({ access, refresh, user: same }) => {
      toast({ title: "Готово", description: hasPassword ? "Паролата е сменена. Другите ви устройства са отписани, това остава." : "Вече можете да влизате и с парола." });
      passwordForm.reset();
      renew(access, refresh, same);
    },
    onError: (error: Error) => toast({ title: "Грешка", description: error.message, variant: "destructive" }),
  });

  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <Card className="h-fit overflow-hidden transition-[box-shadow,border-color] duration-300 hover:border-primary/25 hover:shadow-lg">
        <CardHeader className="border-b border-border/60 bg-gradient-to-r from-blue-500/10 to-transparent">
          <div className="mb-1 flex h-10 w-10 items-center justify-center rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-300"><UserRoundPen className="h-5 w-5" aria-hidden="true" /></div>
          <CardTitle>Смяна на потребителско име</CardTitle>
          <CardDescription>Сега сте <strong className="text-foreground">{user?.username}</strong>. Името се вижда от всички.</CardDescription>
        </CardHeader>
        <Form {...usernameForm}>
          <form onSubmit={usernameForm.handleSubmit((values) => usernameMutation.mutate(values as UsernameChangeData))}>
            <CardContent className="space-y-4 pt-6">
              <FormField control={usernameForm.control} name="new_username" render={({ field }) => (
                <FormItem>
                  <FormLabel>Ново потребителско име</FormLabel>
                  <div className="relative">
                    <FormControl><Input {...field} autoComplete="username" aria-invalid={usernameValidation.isValid === false} className={usernameValidation.isValid === true ? "border-emerald-500 pr-10 ring-emerald-500/10" : "pr-10"} /></FormControl>
                    <ValidationIcon isChecking={usernameValidation.isChecking} isValid={usernameValidation.isValid} />
                  </div>
                  <FormMessage>{usernameValidation.errors[0]}</FormMessage>
                </FormItem>
              )} />
              {hasPassword && <FormField control={usernameForm.control} name="current_password" render={({ field }) => (
                <FormItem>
                  <FormLabel>Текуща парола</FormLabel>
                  <FormControl><Input type="password" autoComplete="current-password" placeholder="••••••••" {...field} /></FormControl>
                  <FormMessage />
                </FormItem>
              )} />}
            </CardContent>
            <CardFooter>
              <Button className="w-full sm:w-auto" type="submit" disabled={usernameMutation.isPending || !canChangeUsername}>
                {usernameMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}Сменете потребителското име
              </Button>
            </CardFooter>
          </form>
        </Form>
      </Card>

      <Card className="h-fit overflow-hidden transition-[box-shadow,border-color] duration-300 hover:border-primary/25 hover:shadow-lg">
        <CardHeader className="border-b border-border/60 bg-gradient-to-r from-violet-500/10 to-transparent">
          <div className="mb-1 flex h-10 w-10 items-center justify-center rounded-xl bg-violet-500/10 text-violet-600 dark:text-violet-300"><KeyRound className="h-5 w-5" aria-hidden="true" /></div>
          <CardTitle>{hasPassword ? "Смяна на парола" : "Парола за сайта"}</CardTitle>
          <CardDescription>{hasPassword ? "Другите ви устройства се отписват. На това оставате вътре." : "Влизате с Google. С парола ще можете да влизате и без него, а входът с Google остава."}</CardDescription>
        </CardHeader>
        <Form {...passwordForm}>
          <form onSubmit={passwordForm.handleSubmit((values) => { if (hasPassword) passwordMutation.mutate(values as PasswordChangeData); })}>
            <CardContent className="space-y-4 pt-6">
              {hasPassword && <FormField control={passwordForm.control} name="current_password" render={({ field }) => (
                <FormItem>
                  <FormLabel>Текуща парола</FormLabel>
                  <FormControl><Input type="password" autoComplete="current-password" placeholder="••••••••" {...field} /></FormControl>
                  <FormMessage />
                </FormItem>
              )} />}
              <FormField control={passwordForm.control} name="new_password" render={({ field }) => (
                <FormItem>
                  <FormLabel>Нова парола</FormLabel>
                  <div className="relative">
                    <FormControl><Input type={showNewPassword ? "text" : "password"} autoComplete="new-password" placeholder="••••••••" aria-invalid={passwordValidation.isValid === false} className={passwordValidation.isValid === true ? "border-emerald-500 pr-20 ring-emerald-500/10" : "pr-20"} {...field} /></FormControl>
                    <ValidationIcon isChecking={passwordValidation.isChecking} isValid={passwordValidation.isValid} className="right-10" />
                    <Button type="button" variant="ghost" size="icon" className="absolute right-1 top-1/2 h-8 w-8 -translate-y-1/2" onClick={() => setShowNewPassword((visible) => !visible)} aria-label={showNewPassword ? "Скрийте паролата" : "Покажете паролата"}>
                      {showNewPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </Button>
                  </div>
                  <FormMessage>{passwordValidation.errors.length > 0 && <span>{passwordValidation.errors.join(" ")}</span>}</FormMessage>
                </FormItem>
              )} />
              <FormField control={passwordForm.control} name="new_password_confirm" render={({ field }) => (
                <FormItem>
                  <FormLabel>Потвърдете новата парола</FormLabel>
                  <FormControl><Input type={showNewPassword ? "text" : "password"} autoComplete="new-password" placeholder="••••••••" aria-invalid={passwordsMatch === false} className={passwordsMatch === true ? "border-emerald-500 ring-emerald-500/10" : undefined} {...field} /></FormControl>
                  <FormMessage>{passwordsMatch === false ? "Двете пароли се разминаха. Напишете ги еднакво." : undefined}</FormMessage>
                </FormItem>
              )} />
            </CardContent>
            <CardFooter>
              {hasPassword ? (
                <Button className="w-full sm:w-auto" type="submit" disabled={passwordMutation.isPending || !canChangePassword}>
                  {passwordMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}Сменете паролата
                </Button>
              ) : (
                <ConfirmWithGoogle
                  ready={canChangePassword && !passwordMutation.isPending}
                  onConfirm={(google_credential) => passwordMutation.mutate({ new_password: passwordForm.getValues("new_password"), new_password_confirm: passwordForm.getValues("new_password_confirm"), google_credential })}
                  onProblem={(description) => toast({ title: "Не стана", description, variant: "destructive" })}
                />
              )}
            </CardFooter>
          </form>
        </Form>
      </Card>
    </div>
  );
};

interface ValidationIconProps {
  isChecking: boolean;
  isValid: boolean | null;
  className?: string;
}

const ValidationIcon = ({ isChecking, isValid, className = "right-3" }: ValidationIconProps) => (
  <span className={`pointer-events-none absolute top-1/2 -translate-y-1/2 ${className}`} aria-hidden="true">
    {isChecking ? <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" /> : isValid === true ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : isValid === false ? <XCircle className="h-4 w-4 text-destructive" /> : null}
  </span>
);

export default AccountCredentialSettings;
