import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import type { ReactNode } from 'react';
import { login as apiLogin, register as apiRegister, loginWithGoogle as apiLoginWithGoogle, logoutCurrentBlogSession, getCurrentProfile, GoogleLoginResponse, LoginCredentials, RegisterCredentials, Returned, User } from '@/lib/api';
import { forgetTokens, getAccessToken, setTokens, signInFromAdmin } from '@/lib/api_auth';
import { isPreviewFrame } from '@/lib/preview-frame';
import { useToast } from '@/components/ui/use-toast';
import { useQueryClient } from '@tanstack/react-query';
import { AuthContext } from '@/contexts/auth-context';
import type { AuthContextValue } from '@/contexts/auth-context';
import { detachCurrentPushSubscription, syncCurrentPushSubscription } from '@/lib/push-notifications';

const USER_KEY = 'user';

/** The same for everybody: they stay on the screen when somebody signs in or out. */
const PUBLIC_QUERIES = ['siteStatus', 'siteContent'];

const storedUser = (): User | null => {
    try {
        return JSON.parse(localStorage.getItem(USER_KEY) ?? 'null') as User | null;
    } catch {
        return null;
    }
};

const detachPush = () => detachCurrentPushSubscription().catch((error) => {
    console.warn('Push устройството не можа да бъде откачено от профила:', error);
});

export const AuthProvider = ({ children }: { children: ReactNode }) => {
    const { toast } = useToast();
    const queryClient = useQueryClient();
    const [user, setUser] = useState<User | null>(null);
    const [accessToken, setAccessToken] = useState<string | null>(null);
    const [loading, setLoading] = useState(true);
    const [sessionExpired, setSessionExpired] = useState(false);
    const [saidGoodbye, setSaidGoodbye] = useState(false);
    const lastPerson = useRef<number | null>(null);
    const isStarting = useRef(true);
    useEffect(() => { if (user) lastPerson.current = user.id; }, [user]);
    useEffect(() => { isStarting.current = loading; }, [loading]);

    /**
     * Another person is at the screen now, or nobody. What was loaded for the previous one goes away;
     * an answer that is still on its way for them is not kept.
     */
    const startOver = useCallback(async () => {
        const isPersonal = ({ queryKey }: { queryKey: readonly unknown[] }) => !PUBLIC_QUERIES.includes(String(queryKey[0]));
        await queryClient.cancelQueries({ predicate: isPersonal });
        void queryClient.resetQueries({ predicate: isPersonal });
    }, [queryClient]);

    const signedIn = useCallback((access: string, refresh: string, person: User) => {
        setTokens(access, refresh);
        localStorage.setItem(USER_KEY, JSON.stringify(person));
        setAccessToken(access);
        setUser(person);
        setSessionExpired(false);
        setSaidGoodbye(false);
    }, []);

    /** After the form. The same person again, for example after an expired session, finds the page as it was left. */
    const arrived = useCallback((access: string, refresh: string, person: User) => {
        const isSame = lastPerson.current === person.id;
        signedIn(access, refresh, person);
        return isSame ? queryClient.invalidateQueries() : startOver();
    }, [queryClient, signedIn, startOver]);

    const signedOut = useCallback((goodbye: boolean) => {
        setSaidGoodbye(goodbye);
        forgetTokens();
        setUser(null);
        setAccessToken(null);
        void startOver();
    }, [startOver]);

    useEffect(() => {
        let cancelled = false;

        const restoreSession = async () => {
            const token = getAccessToken();
            if (!token) {
                try {
                    const found = isPreviewFrame ? null : await signInFromAdmin<GoogleLoginResponse>();
                    if (found && !cancelled) signedIn(found.access, found.refresh, found.user);
                } catch (error) {
                    console.warn('Входът от админ панела не можа да се пренесе:', error);
                } finally {
                    if (!cancelled) setLoading(false);
                }
                return;
            }

            setAccessToken(token);
            setUser(storedUser());
            try {
                const profile = await getCurrentProfile();
                if (!cancelled) {
                    setUser(profile.user);
                    localStorage.setItem(USER_KEY, JSON.stringify(profile.user));
                }
            } catch (error) {
                console.warn('Профилът не можа да бъде синхронизиран:', error);
            } finally {
                if (!cancelled) setLoading(false);
            }
        };

        void restoreSession();
        return () => {
            cancelled = true;
        };
    }, [signedIn]);

    // Signing in and out in another tab counts here, too. New tokens of the same person change nothing.
    const userId = user?.id;
    useEffect(() => {
        const follow = ({ key }: StorageEvent) => {
            if (key !== null && key !== 'accessToken' && key !== USER_KEY) return;
            const token = getAccessToken();
            const person = storedUser();
            if (token && person?.id === userId) return;
            if (token && !person) return; // the name comes right after the token
            setAccessToken(token);
            setUser(token ? person : null);
            setSessionExpired(false);
            void startOver();
        };
        window.addEventListener('storage', follow);
        return () => window.removeEventListener('storage', follow);
    }, [startOver, userId]);

    useEffect(() => {
        if (loading) return;
        const synchronize = accessToken
            ? syncCurrentPushSubscription
            : detachCurrentPushSubscription;
        void synchronize().catch((error) => {
            console.warn('Push устройството не можа да бъде синхронизирано с профила:', error);
        });
    }, [accessToken, loading]);

    useEffect(() => {
        const handleSessionEnded = (event: Event) => {
            const detail = (event as CustomEvent<{ message?: string }>).detail;
            void detachPush();
            forgetTokens();
            setUser(null);
            setAccessToken(null);
            // Nothing is typed yet in a page that has just been opened, so there the message is enough.
            setSessionExpired(!isStarting.current);
            toast({
                title: 'Сесията приключи',
                description: detail?.message || 'Моля, влезте отново.',
                variant: 'destructive',
            });
        };
        window.addEventListener('auth:session-ended', handleSessionEnded);
        return () => window.removeEventListener('auth:session-ended', handleSessionEnded);
    }, [toast]);

    /** An account that its owner had stopped is back with this sign-in. */
    const greet = useCallback((returned?: Returned | null) => {
        if (!returned) return;
        toast({ title: 'Добре дошли отново', description: `Профилът ви пак е активен${returned.was_waiting ? ' и няма да бъде изтрит' : ''}.`, duration: 10_000 });
    }, [toast]);

    const login = useCallback(async (credentials: LoginCredentials) => {
        setLoading(true);
        try {
            const data = await apiLogin(credentials);
            if (!data?.access || !data.refresh) throw new Error('Входът не успя. Опитайте пак след малко.');
            await arrived(data.access, data.refresh, data.user || { id: 0, username: credentials.username || '' });
            greet(data.returned);
        } finally {
            setLoading(false);
        }
    }, [arrived, greet]);

    const loginWithGoogle = useCallback(async (credential: string) => {
        setLoading(true);
        try {
            const data = await apiLoginWithGoogle(credential);
            if (!data?.access || !data.refresh) throw new Error('Входът с Google не успя. Опитайте пак след малко.');
            await arrived(data.access, data.refresh, data.user);
            greet(data.returned);
        } finally {
            setLoading(false);
        }
    }, [arrived, greet]);

    const register = useCallback(async (credentials: RegisterCredentials) => {
        setLoading(true);
        try {
            return await apiRegister(credentials);
        } finally {
            setLoading(false);
        }
    }, []);

    const logout = useCallback(async () => {
        await detachPush();
        try {
            await logoutCurrentBlogSession();
        } catch (error) {
            console.warn('Неуспешно server-side прекратяване на сесията:', error);
        } finally {
            signedOut(true);
        }
    }, [signedOut]);

    // The server has already ended the session, so asking it again would only bring an error.
    const leave = useCallback((goodbye = false) => {
        signedOut(goodbye);
        void detachPush();
    }, [signedOut]);

    const dismissSessionExpired = useCallback(() => setSessionExpired(false), []);
    const updateUser = useCallback((updatedUser: User) => {
        setUser(updatedUser);
        localStorage.setItem(USER_KEY, JSON.stringify(updatedUser));
    }, []);

    const value = useMemo<AuthContextValue>(() => ({
            user, 
            isAuthenticated: !!accessToken, 
            login, 
            loginWithGoogle,
            register,
            logout, 
            leave,
            loading,
            isLoading: loading,
            sessionExpired,
            saidGoodbye,
            dismissSessionExpired,
            updateUser,
            renew: signedIn,
    }), [accessToken, dismissSessionExpired, leave, loading, login, loginWithGoogle, logout, register, saidGoodbye, sessionExpired, signedIn, updateUser, user]);

    return (
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    );
};
