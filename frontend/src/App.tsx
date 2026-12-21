import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Briefcase, LogOut, Plus, Radar, ShieldCheck, UserCircle } from "lucide-react";
import { useTranslation } from "react-i18next";

import { clearStoredTokens, fetchMe, getStoredTokens } from "./api/client";
import { ImportJobModal } from "./components/ImportJobModal";
import { AuthScreen } from "./features/auth/AuthScreen";
import { JobDetailView } from "./features/job-detail/JobDetailView";
import { ProfileView } from "./features/profile/ProfileView";
import { RadarView } from "./features/radar/RadarView";
import { ApplicationsView } from "./features/tracker/ApplicationsView";
import type { AuthResponse, User } from "./types/api";

type ActiveTab = "radar" | "applications" | "profile";

export function App() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();

  const [user, setUser] = useState<User | null>(null);
  const [initializing, setInitializing] = useState(() => Boolean(getStoredTokens().accessToken));
  const [activeTab, setActiveTab] = useState<ActiveTab>("radar");
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [importOpen, setImportOpen] = useState(false);

  const currentLang = i18n.resolvedLanguage ?? i18n.language;

  useEffect(() => {
    const { accessToken } = getStoredTokens();
    if (!accessToken) {
      return;
    }
    let cancelled = false;
    fetchMe()
      .then((me) => {
        if (!cancelled) {
          setUser(me);
        }
      })
      .catch(() => {
        clearStoredTokens();
      })
      .finally(() => {
        if (!cancelled) {
          setInitializing(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const handleAuthenticated = (auth: AuthResponse) => {
    queryClient.clear();
    setUser(auth.user);
    setActiveTab("radar");
    setSelectedJobId(null);
  };

  const handleLogout = () => {
    clearStoredTokens();
    queryClient.clear();
    setUser(null);
    setSelectedJobId(null);
  };

  if (initializing) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 text-slate-300">
        Loading...
      </main>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-emerald-500/15 p-2 text-emerald-400">
              <Radar className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">{t("appTitle")}</h1>
                {user.is_demo && (
                  <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300">
                    {t("nav.demoMode")}
                  </span>
                )}
              </div>
              <span className="hidden items-center gap-1 text-[11px] text-emerald-300 sm:inline-flex">
                <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                {t("privacyBadge")}
              </span>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                setActiveTab("radar");
                setSelectedJobId(null);
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "radar" && !selectedJobId
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Radar className="h-3.5 w-3.5" aria-hidden="true" />
              {t("nav.radar")}
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveTab("applications");
                setSelectedJobId(null);
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "applications" && !selectedJobId
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Briefcase className="h-3.5 w-3.5" aria-hidden="true" />
              {t("nav.applications")}
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveTab("profile");
                setSelectedJobId(null);
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "profile" && !selectedJobId
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <UserCircle className="h-3.5 w-3.5" aria-hidden="true" />
              {t("nav.profile")}
            </button>

            <button
              type="button"
              onClick={() => setImportOpen(true)}
              className="ml-1 inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {t("nav.importOffer")}
            </button>
          </nav>

          <div className="flex items-center gap-2">
            <div
              className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-0.5 text-xs font-medium"
              role="group"
              aria-label={t("languageToggle")}
            >
              <button
                type="button"
                onClick={() => void i18n.changeLanguage("en")}
                className={`rounded-md px-2 py-1 transition ${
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
                className={`rounded-md px-2 py-1 transition ${
                  currentLang.startsWith("es")
                    ? "bg-emerald-500 text-slate-950"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                ES
              </button>
            </div>

            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white"
              aria-label={t("nav.logout")}
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        {selectedJobId ? (
          <JobDetailView
            jobId={selectedJobId}
            onBack={() => setSelectedJobId(null)}
            onGoToProfile={() => {
              setSelectedJobId(null);
              setActiveTab("profile");
            }}
          />
        ) : activeTab === "radar" ? (
          <RadarView
            onSelectJob={(id) => setSelectedJobId(id)}
            onGoToProfile={() => {
              setSelectedJobId(null);
              setActiveTab("profile");
            }}
          />
        ) : activeTab === "applications" ? (
          <ApplicationsView onSelectJob={(id) => setSelectedJobId(id)} />
        ) : (
          <ProfileView />
        )}
      </main>

      <ImportJobModal
        isOpen={importOpen}
        onClose={() => setImportOpen(false)}
        onImported={(job) => {
          void queryClient.invalidateQueries({ queryKey: ["jobs"] });
          setSelectedJobId(job.id);
        }}
      />
    </div>
  );
}

export default App;
