"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useRouter } from "@/i18n/navigation";
import { apiFetch, onSignedOut, refreshSession, setAccessToken } from "@/lib/api";
import type { Session, User } from "@/lib/types";

type Auth = {
  /** undefined while the login is being restored, null when signed out */
  user: User | null | undefined;
  accept: (session: Session) => void;
  /** New details of the same signed-in person. */
  update: (user: User) => void;
  logout: () => Promise<void>;
};

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>();

  useEffect(() => {
    let active = true;
    onSignedOut(() => setUser(null));
    refreshSession().then(
      (session) => active && session && setUser(session.user),
      () => active && setUser((current) => current ?? null),
    );
    return () => {
      active = false;
    };
  }, []);

  const auth = useMemo<Auth>(
    () => ({
      user,
      accept(session) {
        setAccessToken(session.access_token);
        setUser(session.user);
      },
      update: setUser,
      async logout() {
        await apiFetch("/auth/logout", { method: "POST" });
        setAccessToken(null);
        setUser(null);
      },
    }),
    [user],
  );

  return <AuthContext value={auth}>{children}</AuthContext>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs AuthProvider");
  return auth;
}

/** The user, or nothing while the login is restored. Signed-out visitors go to the login page. */
export function useSignedInUser(): User | null | undefined {
  const { user } = useAuth();
  const router = useRouter();
  const signedOut = user === null;
  useEffect(() => {
    if (signedOut) router.replace("/login");
  }, [signedOut, router]);
  return user;
}
