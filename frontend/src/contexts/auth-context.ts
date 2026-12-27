import { createContext } from "react";

import type {
  LoginCredentials,
  RegisterCredentials,
  RegistrationResponse,
  User,
} from "@/lib/api";

export interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  loginWithGoogle: (credential: string) => Promise<void>;
  register: (credentials: RegisterCredentials) => Promise<RegistrationResponse>;
  logout: () => Promise<void>;
  /** Out of a session that the server has already ended, for example after a new password. */
  leave: (goodbye?: boolean) => void;
  /** Signed out on purpose: a page for signed-in people then goes home and not to the sign-in form. */
  saidGoodbye: boolean;
  loading: boolean;
  isLoading: boolean;
  /** The session ended while the visitor was on a page: ask them to sign in without leaving it. */
  sessionExpired: boolean;
  dismissSessionExpired: () => void;
  updateUser: (user: User) => void;
  /** The same person goes on with a new session, for example after a new password. */
  renew: (access: string, refresh: string, user: User) => void;
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined);
