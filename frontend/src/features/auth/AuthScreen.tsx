import { useEffect, useState, type FormEvent } from "react";
import { Radar, ShieldCheck, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import { demoLogin, login, register, resendVerification, verifyEmail } from "../../api/client";
import type { AuthResponse } from "../../types/api";

interface AuthScreenProps {
  onAuthenticated: (auth: AuthResponse) => void;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const { t, i18n } = useTranslation();
  const [mode, setMode] = useState<"login" | "register" | "verify">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [slowColdStart, setSlowColdStart] = useState(false);

  useEffect(() => {
    if (!loading) {
      setSlowColdStart(false);
      return;
    }
    const timer = window.setTimeout(() => setSlowColdStart(true), 2500);
    return () => window.clearTimeout(timer);
  }, [loading]);

  const currentLang = i18n.resolvedLanguage ?? i18n.language;
  const apiLang: "en" | "es" = currentLang.startsWith("es") ? "es" : "en";

  const handleDemo = async () => {
    setError(null);
    setInfoMessage(null);
    setLoading(true);
    try {
      const auth = await demoLogin();
      onAuthenticated(auth);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setError(null);
    setInfoMessage(null);
    setLoading(true);
    try {
      await resendVerification(email.trim(), apiLang);
      setInfoMessage(t("auth.resentNotice"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend verification code");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMessage(null);
    setLoading(true);
    try {
      if (mode === "verify") {
        const auth = await verifyEmail(email.trim(), verificationCode.trim());
        onAuthenticated(auth);
        return;
      }

      if (mode === "login") {
        const auth = await login(email.trim(), password);
        onAuthenticated(auth);
        return;
      }

      const reg = await register(email.trim(), password, fullName.trim(), apiLang);
      if (reg.verification_required || !reg.access_token || !reg.refresh_token) {
        setVerificationCode("");
        setMode("verify");
        return;
      }
      onAuthenticated({
        user: reg.user,
        access_token: reg.access_token,
        refresh_token: reg.refresh_token,
        token_type: reg.token_type,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Authentication failed";
      if (mode === "login" && message.toLowerCase().includes("verification required")) {
        setVerificationCode("");
        setMode("verify");
        setError(message);
      } else {
        setError(message);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen bg-slate-950 px-4 py-10 text-slate-100">
      <div className="mx-auto max-w-md">
        <div className="mb-6 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl bg-emerald-500/15 p-2 text-emerald-400">
              <Radar className="h-6 w-6" aria-hidden="true" />
            </div>
            <span className="text-xl font-bold tracking-tight">{t("appTitle")}</span>
          </div>

          <div
            className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-1 text-xs font-medium"
            role="group"
            aria-label={t("languageToggle")}
          >
            <button
              type="button"
              onClick={() => void i18n.changeLanguage("en")}
              className={`rounded-md px-2.5 py-1 transition ${
                currentLang.startsWith("en")
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              EN
            </button>
            <button
              type="button"
              onClick={() => void i18n.changeLanguage("es")}
              className={`rounded-md px-2.5 py-1 transition ${
                currentLang.startsWith("es")
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              ES
            </button>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6 shadow-xl">
          <h1 className="text-xl font-semibold text-white">{t("auth.welcome")}</h1>
          <p className="mt-1.5 text-sm text-slate-400">{t("auth.subtitle")}</p>

          <button
            type="button"
            disabled={loading}
            onClick={() => void handleDemo()}
            className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            {t("auth.demoButton")}
          </button>
          <p className="mt-1.5 text-center text-xs text-slate-400">{t("auth.demoHint")}</p>
          {slowColdStart && (
            <p className="mt-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-center text-xs text-amber-200">
              {t("auth.wakingUp")}
            </p>
          )}

          <div className="my-5 flex items-center gap-3 text-xs text-slate-500">
            <div className="h-px flex-1 bg-slate-800" />
            <span>OR</span>
            <div className="h-px flex-1 bg-slate-800" />
          </div>

          {mode !== "verify" && (
            <div className="mb-4 grid grid-cols-2 rounded-lg bg-slate-950 p-1 text-xs font-medium">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError(null);
                  setInfoMessage(null);
                }}
                className={`rounded-md py-1.5 ${
                  mode === "login" ? "bg-slate-800 text-white" : "text-slate-400"
                }`}
              >
                {t("auth.loginTab")}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError(null);
                  setInfoMessage(null);
                }}
                className={`rounded-md py-1.5 ${
                  mode === "register" ? "bg-slate-800 text-white" : "text-slate-400"
                }`}
              >
                {t("auth.registerTab")}
              </button>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3">
            {mode === "verify" ? (
              <>
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                  <h2 className="text-sm font-semibold text-white">{t("auth.verifyTitle")}</h2>
                  <p className="mt-1 text-xs text-slate-400">
                    {t("auth.verifyHint", { email: email.trim() })}
                  </p>
                </div>

                <div>
                  <label className="mb-1 block text-xs text-slate-300">
                    {t("auth.verifyCodeLabel")}
                  </label>
                  <input
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    required
                    minLength={6}
                    maxLength={6}
                    pattern="\d{6}"
                    placeholder="123456"
                    value={verificationCode}
                    onChange={(e) => setVerificationCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-center font-mono text-lg tracking-[0.4em] text-white focus:border-emerald-500 focus:outline-none"
                  />
                </div>

                {infoMessage && <p className="text-xs text-emerald-400">{infoMessage}</p>}
                {error && <p className="text-xs text-rose-400">{error}</p>}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full rounded-lg bg-emerald-500 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                >
                  {t("auth.verifySubmit")}
                </button>

                <div className="flex items-center justify-between pt-1 text-xs">
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => void handleResend()}
                    className="text-emerald-400 hover:underline disabled:opacity-50"
                  >
                    {t("auth.resendCode")}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setMode("login");
                      setError(null);
                      setInfoMessage(null);
                    }}
                    className="text-slate-400 hover:text-slate-200"
                  >
                    {t("auth.backToLogin")}
                  </button>
                </div>
              </>
            ) : (
              <>
                {mode === "register" && (
                  <div>
                    <label className="mb-1 block text-xs text-slate-300">
                      {t("auth.fullName")}
                    </label>
                    <input
                      type="text"
                      required
                      minLength={2}
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                    />
                  </div>
                )}

                <div>
                  <label className="mb-1 block text-xs text-slate-300">{t("auth.email")}</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs text-slate-300">{t("auth.password")}</label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                  />
                </div>

                {error && <p className="text-xs text-rose-400">{error}</p>}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full rounded-lg border border-slate-700 bg-slate-800 py-2 text-sm font-semibold text-white hover:bg-slate-700 disabled:opacity-50"
                >
                  {mode === "login" ? t("auth.submitLogin") : t("auth.submitRegister")}
                </button>
              </>
            )}
          </form>

          <div className="mt-5 flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 text-xs text-emerald-200/90">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
            <span>{t("auth.privacyNote")}</span>
          </div>
        </div>
      </div>
    </main>
  );
}
