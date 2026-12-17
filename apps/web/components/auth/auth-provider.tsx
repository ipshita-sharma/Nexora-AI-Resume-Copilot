"use client";

import { createContext, useContext, useMemo, type ReactNode } from "react";
import { ClerkProvider, SignIn, SignUp, UserButton, useAuth, useUser } from "@clerk/nextjs";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const publishableKey = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
export const isClerkConfigured =
  Boolean(publishableKey) &&
  !publishableKey?.includes("replace_me") &&
  !publishableKey?.includes("demo") &&
  (publishableKey?.length ?? 0) > 40;

type CareerAuth = {
  getToken: () => Promise<string | null>;
  user: {
    id: string;
    fullName: string | null;
    imageUrl: string | null;
    primaryEmailAddress: { emailAddress: string } | null;
  } | null;
};

const AuthContext = createContext<CareerAuth>({
  getToken: async () => null,
  user: null
});

function ClerkBridge({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const { user } = useUser();
  const value = useMemo<CareerAuth>(
    () => ({
      getToken: auth.getToken,
      user: user
        ? {
            id: user.id,
            fullName: user.fullName,
            imageUrl: user.imageUrl,
            primaryEmailAddress: user.primaryEmailAddress
              ? { emailAddress: user.primaryEmailAddress.emailAddress }
              : null
          }
        : null
    }),
    [auth.getToken, user]
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function AppAuthProvider({ children }: { children: ReactNode }) {
  if (!isClerkConfigured) {
    return (
      <AuthContext.Provider
        value={{
          getToken: async () => null,
          user: null
        }}
      >
        {children}
      </AuthContext.Provider>
    );
  }

  return (
    <ClerkProvider>
      <ClerkBridge>{children}</ClerkBridge>
    </ClerkProvider>
  );
}

export function useCareerAuth() {
  return useContext(AuthContext);
}

export function UserMenu() {
  if (isClerkConfigured) {
    return <UserButton />;
  }
  return (
    <div className="flex h-9 w-9 items-center justify-center rounded-full bg-secondary text-sm font-semibold text-secondary-foreground">
      DC
    </div>
  );
}

export function AuthPanel({ mode }: { mode: "sign-in" | "sign-up" }) {
  if (isClerkConfigured) {
    return mode === "sign-in" ? (
      <SignIn path="/sign-in" routing="path" signUpUrl="/sign-up" />
    ) : (
      <SignUp path="/sign-up" routing="path" signInUrl="/sign-in" />
    );
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
      <CardTitle>Authentication unavailable</CardTitle>
        <CardDescription>
          Clerk authentication is not configured for this environment. Ask an administrator to configure it before signing in.
        </CardDescription>
      </CardHeader>
      <CardContent />
    </Card>
  );
}
