"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ShieldCheck,
  KeyRound,
  Mail,
  AlertCircle,
  Eye,
  EyeOff,
  UserPlus,
  MailCheck,
} from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "sonner";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function sanitizeNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) {
    return "/dashboard";
  }
  return raw;
}

function LoginFormInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = sanitizeNextPath(searchParams.get("next"));
  const {
    isAuthenticated,
    isHydrating,
    supabaseConfigured,
    authError,
    signInWithPassword,
    signUpWithPassword,
    signInWithToken,
  } = useAuth();

  const [authTab, setAuthTab] = useState<"signin" | "signup">("signin");

  // Sign In state
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showSignInPassword, setShowSignInPassword] = useState(false);
  const [token, setToken] = useState("");

  // Create Account state
  const [fullName, setFullName] = useState("");
  const [signUpEmail, setSignUpEmail] = useState("");
  const [signUpPassword, setSignUpPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showSignUpPassword, setShowSignUpPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [confirmationNotice, setConfirmationNotice] = useState<{
    email: string;
    message: string;
  } | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isHydrating && isAuthenticated) {
      router.replace(nextPath);
    }
  }, [isAuthenticated, isHydrating, nextPath, router]);

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg(null);
    const cleanedEmail = email.trim();
    if (!EMAIL_RE.test(cleanedEmail)) {
      setErrorMsg("Please enter a valid email address.");
      return;
    }
    setSubmitting(true);
    try {
      await signInWithPassword(cleanedEmail, password);
      toast.success("Signed in to VeriHerd");
      router.replace(nextPath);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignUpSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg(null);
    setConfirmationNotice(null);

    const cleanedName = fullName.trim();
    const cleanedEmail = signUpEmail.trim();

    if (cleanedName.length < 2) {
      setErrorMsg("Full name must be at least 2 characters.");
      return;
    }
    if (!EMAIL_RE.test(cleanedEmail)) {
      setErrorMsg("Please enter a valid email address.");
      return;
    }
    if (signUpPassword.length < 8) {
      setErrorMsg("Password must be at least 8 characters.");
      return;
    }
    if (signUpPassword !== confirmPassword) {
      setErrorMsg("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const result = await signUpWithPassword(
        cleanedName,
        cleanedEmail,
        signUpPassword
      );
      if (result.status === "confirmation_required") {
        setConfirmationNotice({
          email: result.email,
          message: result.message,
        });
        setSignUpPassword("");
        setConfirmPassword("");
        toast.success("Account created — email verification required");
      } else {
        toast.success("Account created and signed in");
        router.replace(nextPath);
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Account creation failed."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleTokenSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg(null);
    setSubmitting(true);
    try {
      await signInWithToken(token);
      toast.success("Session verified with backend");
      router.replace(nextPath);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Token verification failed."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleReturnToSignIn = () => {
    if (confirmationNotice?.email) {
      setEmail(confirmationNotice.email);
    }
    setConfirmationNotice(null);
    setErrorMsg(null);
    setAuthTab("signin");
  };

  return (
    <div className="min-h-screen bg-warm flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-md space-y-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md bg-forest text-white">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-charcoal leading-tight">
              VeriHerd – ReproCare 360
            </h1>
            <p className="text-xs text-muted-foreground">
              Ethical Dairy Welfare &amp; Traceability Platform
            </p>
          </div>
        </div>

        <Card className="border-border bg-white shadow-sm">
          <CardHeader className="pb-3">
            <CardTitle className="text-base">
              {authTab === "signin" ? "Sign in" : "Create Account"}
            </CardTitle>
            <CardDescription className="text-xs">
              {authTab === "signin"
                ? "Authenticate via Supabase ES256 JWT to access your farm records."
                : "Register a Supabase account. Farm roles require membership assignment."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {(errorMsg || authError) && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-md border border-red-muted/30 bg-red-soft p-3 text-xs text-red-muted"
              >
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{errorMsg || authError}</span>
              </div>
            )}

            <Tabs
              value={authTab}
              onValueChange={(val) => {
                setAuthTab(val as "signin" | "signup");
                setErrorMsg(null);
              }}
            >
              <TabsList className="grid w-full grid-cols-2">
                <TabsTrigger value="signin">
                  <Mail className="h-3.5 w-3.5 mr-1.5" />
                  Sign In
                </TabsTrigger>
                <TabsTrigger value="signup">
                  <UserPlus className="h-3.5 w-3.5 mr-1.5" />
                  Create Account
                </TabsTrigger>
              </TabsList>

              <TabsContent value="signin" className="pt-3">
                <Tabs defaultValue={supabaseConfigured ? "password" : "token"}>
                  <TabsList className="grid w-full grid-cols-2">
                    <TabsTrigger value="password">
                      <Mail className="h-3.5 w-3.5 mr-1.5" />
                      Email &amp; Password
                    </TabsTrigger>
                    <TabsTrigger value="token">
                      <KeyRound className="h-3.5 w-3.5 mr-1.5" />
                      ES256 JWT
                    </TabsTrigger>
                  </TabsList>

                  <TabsContent value="password" className="pt-3">
                    {!supabaseConfigured ? (
                      <p className="text-xs text-muted-foreground rounded-md border border-border bg-muted/50 p-3">
                        Email/password sign-in requires{" "}
                        <code className="font-mono">
                          NEXT_PUBLIC_SUPABASE_URL
                        </code>{" "}
                        and{" "}
                        <code className="font-mono">
                          NEXT_PUBLIC_SUPABASE_ANON_KEY
                        </code>
                        . You can still sign in using a valid ES256 Bearer JWT
                        on the adjacent tab.
                      </p>
                    ) : (
                      <form
                        onSubmit={handlePasswordSubmit}
                        className="space-y-3"
                      >
                        <div className="space-y-1.5">
                          <Label htmlFor="email">Email</Label>
                          <Input
                            id="email"
                            type="email"
                            autoComplete="email"
                            required
                            value={email}
                            onChange={(e) => setEmail(e.target.value)}
                            placeholder="farmer@cooperative.org"
                          />
                        </div>
                        <div className="space-y-1.5">
                          <Label htmlFor="password">Password</Label>
                          <div className="relative">
                            <Input
                              id="password"
                              type={showSignInPassword ? "text" : "password"}
                              autoComplete="current-password"
                              required
                              value={password}
                              onChange={(e) => setPassword(e.target.value)}
                              className="pr-9"
                            />
                            <button
                              type="button"
                              onClick={() =>
                                setShowSignInPassword((prev) => !prev)
                              }
                              aria-label={
                                showSignInPassword
                                  ? "Hide password"
                                  : "Show password"
                              }
                              className="absolute right-2.5 top-2.5 text-muted-foreground hover:text-charcoal"
                            >
                              {showSignInPassword ? (
                                <EyeOff className="h-4 w-4" />
                              ) : (
                                <Eye className="h-4 w-4" />
                              )}
                            </button>
                          </div>
                        </div>
                        <Button
                          type="submit"
                          className="w-full bg-forest hover:bg-deep-green text-white"
                          disabled={submitting}
                        >
                          {submitting ? "Signing in..." : "Sign in"}
                        </Button>
                      </form>
                    )}
                  </TabsContent>

                  <TabsContent value="token" className="pt-3">
                    <form onSubmit={handleTokenSubmit} className="space-y-3">
                      <div className="space-y-1.5">
                        <Label htmlFor="jwt">Supabase ES256 Access Token</Label>
                        <Textarea
                          id="jwt"
                          rows={4}
                          required
                          value={token}
                          onChange={(e) => setToken(e.target.value)}
                          placeholder="Paste ES256 Bearer JWT..."
                          className="font-mono text-xs"
                        />
                      </div>
                      <Button
                        type="submit"
                        className="w-full bg-forest hover:bg-deep-green text-white"
                        disabled={submitting}
                      >
                        {submitting
                          ? "Verifying token..."
                          : "Verify & Continue"}
                      </Button>
                    </form>
                  </TabsContent>
                </Tabs>
              </TabsContent>

              <TabsContent value="signup" className="pt-3">
                {!supabaseConfigured ? (
                  <p className="text-xs text-muted-foreground rounded-md border border-border bg-muted/50 p-3">
                    Account registration requires{" "}
                    <code className="font-mono">NEXT_PUBLIC_SUPABASE_URL</code>{" "}
                    and{" "}
                    <code className="font-mono">
                      NEXT_PUBLIC_SUPABASE_ANON_KEY
                    </code>{" "}
                    in <code className="font-mono">frontend/.env.local</code>.
                  </p>
                ) : confirmationNotice ? (
                  <div className="space-y-3 rounded-md border border-forest/30 bg-sage-soft/50 p-4 text-xs">
                    <div className="flex items-start gap-2.5">
                      <MailCheck className="h-5 w-5 text-forest shrink-0 mt-0.5" />
                      <div className="space-y-1">
                        <p className="font-semibold text-charcoal">
                          Verify your email address
                        </p>
                        <p className="text-muted-foreground">
                          {confirmationNotice.message}
                        </p>
                        <p className="font-mono text-[11px] text-charcoal">
                          {confirmationNotice.email}
                        </p>
                      </div>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      className="w-full"
                      onClick={handleReturnToSignIn}
                    >
                      Return to Sign In
                    </Button>
                  </div>
                ) : (
                  <form onSubmit={handleSignUpSubmit} className="space-y-3">
                    <div className="space-y-1.5">
                      <Label htmlFor="full-name">Full name</Label>
                      <Input
                        id="full-name"
                        type="text"
                        autoComplete="name"
                        required
                        minLength={2}
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Asha Deshmukh"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signup-email">Email address</Label>
                      <Input
                        id="signup-email"
                        type="email"
                        autoComplete="email"
                        required
                        value={signUpEmail}
                        onChange={(e) => setSignUpEmail(e.target.value)}
                        placeholder="farmer@cooperative.org"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signup-password">Password</Label>
                      <div className="relative">
                        <Input
                          id="signup-password"
                          type={showSignUpPassword ? "text" : "password"}
                          autoComplete="new-password"
                          required
                          minLength={8}
                          value={signUpPassword}
                          onChange={(e) => setSignUpPassword(e.target.value)}
                          placeholder="Minimum 8 characters"
                          className="pr-9"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setShowSignUpPassword((prev) => !prev)
                          }
                          aria-label={
                            showSignUpPassword
                              ? "Hide password"
                              : "Show password"
                          }
                          className="absolute right-2.5 top-2.5 text-muted-foreground hover:text-charcoal"
                        >
                          {showSignUpPassword ? (
                            <EyeOff className="h-4 w-4" />
                          ) : (
                            <Eye className="h-4 w-4" />
                          )}
                        </button>
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="confirm-password">Confirm password</Label>
                      <div className="relative">
                        <Input
                          id="confirm-password"
                          type={showConfirmPassword ? "text" : "password"}
                          autoComplete="new-password"
                          required
                          minLength={8}
                          value={confirmPassword}
                          onChange={(e) => setConfirmPassword(e.target.value)}
                          className="pr-9"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setShowConfirmPassword((prev) => !prev)
                          }
                          aria-label={
                            showConfirmPassword
                              ? "Hide confirm password"
                              : "Show confirm password"
                          }
                          className="absolute right-2.5 top-2.5 text-muted-foreground hover:text-charcoal"
                        >
                          {showConfirmPassword ? (
                            <EyeOff className="h-4 w-4" />
                          ) : (
                            <Eye className="h-4 w-4" />
                          )}
                        </button>
                      </div>
                    </div>
                    <Button
                      type="submit"
                      className="w-full bg-forest hover:bg-deep-green text-white"
                      disabled={submitting}
                    >
                      {submitting ? "Creating account..." : "Create Account"}
                    </Button>
                  </form>
                )}
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-warm" />}>
      <LoginFormInner />
    </Suspense>
  );
}
