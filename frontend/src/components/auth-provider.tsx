"use client";

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { usePathname, useRouter } from "@/i18n/navigation";
import { apiFetch, onSignedOut, refreshSession, setAccessToken } from "@/lib/api";
import type { Session, User } from "@/lib/types";

type Auth = {
  /** undefined while the login is being restored, null when signed out */
  user: User | null | undefined;
  accept: (session: Session) => void;
  /** New details of the same signed-in person. */
  update: (user: User) => void;
  logout: () => Promise<void>;
  /** The person pressed "Sign out", so no page asks to sign in again. */
  leaving: boolean;
};

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>();
  const [leaving, setLeaving] = useState(false);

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
      leaving,
      accept(session) {
        setLeaving(false);
        setAccessToken(session.access_token);
        setUser(session.user);
      },
      update: setUser,
      async logout() {
        await apiFetch("/auth/logout", { method: "POST" });
        setAccessToken(null);
        setLeaving(true);
        setUser(null);
      },
    }),
    [user, leaving],
  );

  return <AuthContext value={auth}>{children}</AuthContext>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs AuthProvider");
  return auth;
}

/** The user, or nothing while the login is restored. Visitors go to the login page. */
export function useSignedInUser(): User | null | undefined {
  const { user, leaving } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const wasSignedIn = useRef(false);
  useEffect(() => {
    if (user) wasSignedIn.current = true;
    if (user !== null) return;
    if (leaving) return router.replace("/");
    // Back to this page after signing in, but not when the login ran out: the next person may differ.
    const next =
      wasSignedIn.current || pathname === "/" ? "" : `?next=${encodeURIComponent(pathname)}`;
    router.replace(`/login${next}`);
  }, [user, leaving, router, pathname]);
  return user;
}

/** A page of this site. Anything else could lead a person to a false one after signing in. */
export function innerPath(path: string | null): string {
  return path && /^\/[\w-]+(\/[\w-]+)*$/.test(path) ? path : "/";
}

/** Login and registration are of no use to someone who is already signed in. */
export function useLeaveWhenSignedIn(to = "/") {
  const { user } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (user) router.replace(to);
  }, [user, router, to]);
}
