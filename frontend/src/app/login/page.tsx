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
import { LanguageSelector } from "@/components/layout/language-selector";
import {
  parseAuthCallbackHash,
  sanitizeNextPath,
} from "@/lib/supabase-auth";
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
import { useTranslations } from "@/i18n";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function LoginFormInner() {
  const t = useTranslations();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = sanitizeNextPath(searchParams.get("next"));
  const {
    isAuthenticated,
    isHydrating,
    supabaseConfigured,
    demoConfigured,
    authError,
    signInWithPassword,
    signInAsDemo,
    signUpWithPassword,
    signInWithToken,
    requestPasswordReset,
    completePasswordReset,
  } = useAuth();

  const [authTab, setAuthTab] = useState<"signin" | "signup">("signin");
  const [authMode, setAuthMode] = useState<"auth" | "forgot" | "reset">("auth");

  // Recovery / verification callback state
  const [recoveryToken, setRecoveryToken] = useState<string | null>(null);
  const [forgotEmail, setForgotEmail] = useState("");
  const [forgotSent, setForgotSent] = useState(false);
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [callbackHandled, setCallbackHandled] = useState(false);
  const [callbackBusy, setCallbackBusy] = useState(false);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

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

  // Handle Supabase email-verification and password-recovery redirects from URL hash.
  useEffect(() => {
    if (callbackHandled || typeof window === "undefined") return;
    const result = parseAuthCallbackHash(window.location.hash);
    if (result.kind === "none") {
      setCallbackHandled(true);
      return;
    }

    // Strip tokens/errors from browser URL immediately so they never linger in history.
    window.history.replaceState(
      null,
      "",
      window.location.pathname + window.location.search
    );
    setCallbackHandled(true);

    if (result.kind === "error") {
      setErrorMsg(result.message);
      return;
    }

    if (result.type === "recovery") {
      setRecoveryToken(result.accessToken);
      setAuthMode("reset");
      setErrorMsg(null);
      return;
    }

    // Email confirmation or magic-link redirect: verify session & provision idempotently.
    setCallbackBusy(true);
    setErrorMsg(null);
    void signInWithToken(result.accessToken, result.refreshToken)
      .then(() => {
        toast.success(`${t.login.emailVerified} ${t.brand.name}`);
        router.replace(nextPath);
      })
      .catch((err) => {
        setErrorMsg(
          err instanceof Error
            ? err.message
            : t.login.emailVerificationFailedManual
        );
      })
      .finally(() => {
        setCallbackBusy(false);
      });
    // Translation functions are stable references and don't need to be in deps
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [callbackHandled, nextPath, router, signInWithToken]);

  useEffect(() => {
    if (!isHydrating && isAuthenticated && authMode === "auth" && !callbackBusy) {
      router.replace(nextPath);
    }
  }, [authMode, callbackBusy, isAuthenticated, isHydrating, nextPath, router]);

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg(null);
    const cleanedEmail = email.trim();
    if (!EMAIL_RE.test(cleanedEmail)) {
      setErrorMsg(t.login.invalidEmail);
      return;
    }
    setSubmitting(true);
    try {
      await signInWithPassword(cleanedEmail, password);
      toast.success(`${t.login.signedInTo} ${t.brand.name}`);
      router.replace(nextPath);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : t.login.signInFailed);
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
      setErrorMsg(t.login.fullNameTooShort);
      return;
    }
    if (!EMAIL_RE.test(cleanedEmail)) {
      setErrorMsg(t.login.invalidEmail);
      return;
    }
    if (signUpPassword.length < 8) {
      setErrorMsg(t.login.passwordTooShort);
      return;
    }
    if (signUpPassword !== confirmPassword) {
      setErrorMsg(t.login.passwordsDoNotMatch);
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
        toast.success(t.login.accountCreatedVerificationRequired);
      } else {
        toast.success(t.login.accountCreatedAndSignedIn);
        router.replace(nextPath);
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : t.login.accountCreationFailed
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
      toast.success(t.login.sessionVerified);
      router.replace(nextPath);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : t.login.tokenVerificationFailed
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleForgotSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg(null);
    setStatusNotice(null);
    const cleanedEmail = forgotEmail.trim();
    if (!EMAIL_RE.test(cleanedEmail)) {
      setErrorMsg(t.login.invalidEmail);
      return;
    }
    setSubmitting(true);
    try {
      await requestPasswordReset(cleanedEmail);
      setForgotSent(true);
      toast.success(t.login.passwordResetRequested);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : t.login.unableToSendResetEmail
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg(null);
    if (!recoveryToken) {
      setErrorMsg(t.login.missingRecoveryLink);
      return;
    }
    if (newPassword.length < 8) {
      setErrorMsg(t.login.newPasswordTooShort);
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setErrorMsg(t.login.passwordsDoNotMatch);
      return;
    }
    setSubmitting(true);
    try {
      await completePasswordReset(recoveryToken, newPassword);
      setRecoveryToken(null);
      setNewPassword("");
      setConfirmNewPassword("");
      setAuthMode("auth");
      setAuthTab("signin");
      setStatusNotice(t.login.passwordUpdatedMessage);
      toast.success(t.login.passwordUpdated);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : t.login.unableToUpdatePassword
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoSubmit = async () => {
    if (submitting) return;
    setErrorMsg(null);
    setSubmitting(true);
    try {
      await signInAsDemo();
      toast.success(`${t.login.enteredDemoMode} ${t.brand.name} ${t.login.enteredDemoModeSuffix}`);
      router.replace("/dashboard");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : t.login.unableToStartDemoSession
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
    setForgotSent(false);
    setRecoveryToken(null);
    setErrorMsg(null);
    setAuthMode("auth");
    setAuthTab("signin");
  };

  return (
    <div className="min-h-screen bg-warm flex flex-col px-4 py-6 sm:py-10">
      <div className="w-full max-w-md mx-auto flex justify-end mb-4 sm:fixed sm:right-6 sm:top-6 sm:w-auto sm:mb-0 z-10">
        <LanguageSelector variant="surface" />
      </div>
      <div className="w-full max-w-md mx-auto my-auto space-y-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md bg-forest text-white">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-charcoal leading-tight">
              {t.brand.fullName}
            </h1>
            <p className="text-xs text-muted-foreground">
              {t.login.platformSubtitle}
            </p>
          </div>
        </div>

        <Card className="border-border bg-white shadow-sm">
          <CardHeader className="pb-3">
            <CardTitle className="text-base">
              {authMode === "forgot"
                ? t.login.resetYourPassword
                : authMode === "reset"
                  ? t.login.chooseNewPassword
                  : authTab === "signin"
                    ? t.login.signIn
                    : t.login.createAccount}
            </CardTitle>
            <CardDescription className="text-xs">
              {authMode === "forgot"
                ? t.login.forgotPasswordDescription
                : authMode === "reset"
                  ? `${t.login.resetPasswordDescription} ${t.brand.name} ${t.login.resetPasswordDescriptionAccount}`
                  : authTab === "signin"
                    ? t.login.signInDescription
                    : t.login.signUpDescription}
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

            {statusNotice && (
              <div
                role="status"
                className="flex items-start gap-2 rounded-md border border-forest/30 bg-sage-soft/50 p-3 text-xs text-charcoal"
              >
                <MailCheck className="h-4 w-4 shrink-0 mt-0.5 text-forest" />
                <span>{statusNotice}</span>
              </div>
            )}

            {callbackBusy ? (
              <p className="text-xs text-muted-foreground rounded-md border border-border bg-muted/50 p-3">
                {t.login.verifyingEmailLink}
              </p>
            ) : authMode === "forgot" ? (
              !supabaseConfigured ? (
                <p className="text-xs text-muted-foreground rounded-md border border-border bg-muted/50 p-3">
                  {t.login.passwordRecoveryRequired}{" "}
                  <code className="font-mono">NEXT_PUBLIC_SUPABASE_URL</code> {t.login.supabaseRequiredFields}{" "}
                  <code className="font-mono">NEXT_PUBLIC_SUPABASE_ANON_KEY</code>.
                </p>
              ) : forgotSent ? (
                <div className="space-y-3 rounded-md border border-forest/30 bg-sage-soft/50 p-4 text-xs">
                  <p className="text-muted-foreground">
                    {t.login.passwordResetSentIf}{" "}
                    <span className="font-mono text-charcoal">{forgotEmail.trim()}</span>,
                    {t.login.passwordResetSentMessage}
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    className="w-full"
                    onClick={handleReturnToSignIn}
                  >
                    {t.login.returnToSignIn}
                  </Button>
                </div>
              ) : (
                <form onSubmit={handleForgotSubmit} className="space-y-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="forgot-email">{t.login.emailLabel}</Label>
                    <Input
                      id="forgot-email"
                      type="email"
                      autoComplete="email"
                      required
                      value={forgotEmail}
                      onChange={(e) => setForgotEmail(e.target.value)}
                      placeholder={t.login.emailPlaceholder}
                    />
                  </div>
                  <Button
                    type="submit"
                    className="w-full bg-forest hover:bg-deep-green text-white"
                    disabled={submitting}
                  >
                    {submitting ? t.login.sendingLink : t.login.sendResetLink}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    className="w-full"
                    onClick={handleReturnToSignIn}
                  >
                    {t.login.backToSignIn}
                  </Button>
                </form>
              )
            ) : authMode === "reset" ? (
              <form onSubmit={handleResetSubmit} className="space-y-3">
                <div className="space-y-1.5">
                  <Label htmlFor="new-password">{t.login.newPasswordLabel}</Label>
                  <div className="relative">
                    <Input
                      id="new-password"
                      type={showNewPassword ? "text" : "password"}
                      autoComplete="new-password"
                      required
                      minLength={8}
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      placeholder={t.login.newPasswordPlaceholder}
                      className="pr-9"
                    />
                    <button
                      type="button"
                      onClick={() => setShowNewPassword((prev) => !prev)}
                      aria-label={showNewPassword ? t.login.hidePassword : t.login.showPassword}
                      className="absolute right-2.5 top-2.5 text-muted-foreground hover:text-charcoal"
                    >
                      {showNewPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="confirm-new-password">{t.login.confirmNewPasswordLabel}</Label>
                  <Input
                    id="confirm-new-password"
                    type={showNewPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    minLength={8}
                    value={confirmNewPassword}
                    onChange={(e) => setConfirmNewPassword(e.target.value)}
                  />
                </div>
                <Button
                  type="submit"
                  className="w-full bg-forest hover:bg-deep-green text-white"
                  disabled={submitting}
                >
                  {submitting ? t.login.updatingPassword : t.login.updatePassword}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  className="w-full"
                  onClick={handleReturnToSignIn}
                >
                  {t.login.cancel}
                </Button>
              </form>
            ) : (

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
                  {t.login.signIn}
                </TabsTrigger>
                <TabsTrigger value="signup">
                  <UserPlus className="h-3.5 w-3.5 mr-1.5" />
                  {t.login.createAccount}
                </TabsTrigger>
              </TabsList>

              <TabsContent value="signin" className="pt-3">
                <Tabs defaultValue={supabaseConfigured ? "password" : "token"}>
                  <TabsList className="grid w-full grid-cols-2">
                    <TabsTrigger value="password">
                      <Mail className="h-3.5 w-3.5 mr-1.5" />
                      {t.login.emailAndPassword}
                    </TabsTrigger>
                    <TabsTrigger value="token">
                      <KeyRound className="h-3.5 w-3.5 mr-1.5" />
                      {t.login.es256JWT}
                    </TabsTrigger>
                  </TabsList>

                  <TabsContent value="password" className="pt-3">
                    {!supabaseConfigured ? (
                      <p className="text-xs text-muted-foreground rounded-md border border-border bg-muted/50 p-3">
                        {t.login.supabaseRequired}{" "}
                        <code className="font-mono">
                          NEXT_PUBLIC_SUPABASE_URL
                        </code>{" "}
                        {t.login.supabaseRequiredFields}{" "}
                        <code className="font-mono">
                          NEXT_PUBLIC_SUPABASE_ANON_KEY
                        </code>
                        . {t.login.supabaseRequiredAlt}
                      </p>
                    ) : (
                      <form
                        onSubmit={handlePasswordSubmit}
                        className="space-y-3"
                      >
                        <div className="space-y-1.5">
                          <Label htmlFor="email">{t.login.emailLabel}</Label>
                          <Input
                            id="email"
                            type="email"
                            autoComplete="email"
                            required
                            value={email}
                            onChange={(e) => setEmail(e.target.value)}
                            placeholder={t.login.emailPlaceholder}
                          />
                        </div>
                        <div className="space-y-1.5">
                          <Label htmlFor="password">{t.login.passwordLabel}</Label>
                          <div className="relative">
                            <Input
                              id="password"
                              type={showSignInPassword ? "text" : "password"}
                              autoComplete="current-password"
                              required
                              value={password}
                              onChange={(e) => setPassword(e.target.value)}
                              className="pr-9"
                              placeholder={t.login.passwordPlaceholder}
                            />
                            <button
                              type="button"
                              onClick={() =>
                                setShowSignInPassword((prev) => !prev)
                              }
                              aria-label={
                                showSignInPassword
                                  ? t.login.hidePassword
                                  : t.login.showPassword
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
                          {submitting ? t.login.signingIn : t.login.signInButton}
                        </Button>
                        <div className="text-center">
                          <button
                            type="button"
                            onClick={() => {
                              setForgotEmail(email);
                              setForgotSent(false);
                              setErrorMsg(null);
                              setStatusNotice(null);
                              setAuthMode("forgot");
                            }}
                            className="text-xs text-forest hover:underline"
                          >
                            {t.login.forgotPassword}
                          </button>
                        </div>
                      </form>
                    )}
                  </TabsContent>

                  <TabsContent value="token" className="pt-3">
                    <form onSubmit={handleTokenSubmit} className="space-y-3">
                      <div className="space-y-1.5">
                        <Label htmlFor="jwt">{t.login.jwtLabel}</Label>
                        <Textarea
                          id="jwt"
                          rows={4}
                          required
                          value={token}
                          onChange={(e) => setToken(e.target.value)}
                          placeholder={t.login.jwtPlaceholder}
                          className="font-mono text-xs"
                        />
                      </div>
                      <Button
                        type="submit"
                        className="w-full bg-forest hover:bg-deep-green text-white"
                        disabled={submitting}
                      >
                        {submitting
                          ? t.login.verifyingToken
                          : t.login.verifyAndContinue}
                      </Button>
                    </form>
                  </TabsContent>
                </Tabs>
              </TabsContent>

              <TabsContent value="signup" className="pt-3">
                {!supabaseConfigured ? (
                  <p className="text-xs text-muted-foreground rounded-md border border-border bg-muted/50 p-3">
                    {t.login.accountRegistrationRequired}{" "}
                    <code className="font-mono">NEXT_PUBLIC_SUPABASE_URL</code>{" "}
                    {t.login.supabaseRequiredFields}{" "}
                    <code className="font-mono">
                      NEXT_PUBLIC_SUPABASE_ANON_KEY
                    </code>{" "}
                    {t.login.accountRegistrationRequiredIn} <code className="font-mono">frontend/.env.local</code>.
                  </p>
                ) : confirmationNotice ? (
                  <div className="space-y-3 rounded-md border border-forest/30 bg-sage-soft/50 p-4 text-xs">
                    <div className="flex items-start gap-2.5">
                      <MailCheck className="h-5 w-5 text-forest shrink-0 mt-0.5" />
                      <div className="space-y-1">
                        <p className="font-semibold text-charcoal">
                          {t.login.verifyEmailTitle}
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
                      {t.login.returnToSignIn}
                    </Button>
                  </div>
                ) : (
                  <form onSubmit={handleSignUpSubmit} className="space-y-3">
                    <div className="space-y-1.5">
                      <Label htmlFor="full-name">{t.login.fullNameLabel}</Label>
                      <Input
                        id="full-name"
                        type="text"
                        autoComplete="name"
                        required
                        minLength={2}
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder={t.login.fullNamePlaceholder}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signup-email">{t.login.emailAddressLabel}</Label>
                      <Input
                        id="signup-email"
                        type="email"
                        autoComplete="email"
                        required
                        value={signUpEmail}
                        onChange={(e) => setSignUpEmail(e.target.value)}
                        placeholder={t.login.emailPlaceholder}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signup-password">{t.login.passwordLabel}</Label>
                      <div className="relative">
                        <Input
                          id="signup-password"
                          type={showSignUpPassword ? "text" : "password"}
                          autoComplete="new-password"
                          required
                          minLength={8}
                          value={signUpPassword}
                          onChange={(e) => setSignUpPassword(e.target.value)}
                          placeholder={t.login.newPasswordPlaceholder}
                          className="pr-9"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setShowSignUpPassword((prev) => !prev)
                          }
                          aria-label={
                            showSignUpPassword
                              ? t.login.hidePassword
                              : t.login.showPassword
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
                      <Label htmlFor="confirm-password">{t.login.confirmPasswordLabel}</Label>
                      <div className="relative">
                        <Input
                          id="confirm-password"
                          type={showConfirmPassword ? "text" : "password"}
                          autoComplete="new-password"
                          required
                          minLength={8}
                          value={confirmPassword}
                          onChange={(e) => setConfirmPassword(e.target.value)}
                          placeholder={t.login.confirmPasswordPlaceholder}
                          className="pr-9"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setShowConfirmPassword((prev) => !prev)
                          }
                          aria-label={
                            showConfirmPassword
                              ? t.login.hideConfirmPassword
                              : t.login.showConfirmPassword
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
                      {submitting ? t.login.creatingAccount : t.login.signUpButton}
                    </Button>
                  </form>
                )}
              </TabsContent>
            </Tabs>
            )}
          </CardContent>
        </Card>

        {authMode === "auth" && (
          <div className="rounded-md border border-border bg-white/80 p-3 flex items-center justify-between gap-3">
            <div className="text-xs">
              <p className="font-medium text-charcoal">{t.login.exploreDemoTitle}</p>
              <p className="text-[11px] text-muted-foreground">
                {demoConfigured
                  ? t.login.exploreDemoDescription
                  : t.login.exploreDemoDescriptionDisabled}
              </p>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="shrink-0"
              disabled={!demoConfigured || submitting}
              onClick={() => void handleDemoSubmit()}
            >
              {t.login.exploreDemoButton}
            </Button>
          </div>
        )}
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
