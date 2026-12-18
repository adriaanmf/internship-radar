import { useQuery } from "@tanstack/react-query";
import { Radar, ShieldCheck } from "lucide-react";
import { useTranslation } from "react-i18next";

import { fetchHealth } from "./api/client";

export function App() {
  const { t, i18n } = useTranslation();
  const { data, isLoading, isError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: false,
  });

  const currentLang = i18n.resolvedLanguage ?? i18n.language;

  const toggleLanguage = (lang: "en" | "es") => {
    void i18n.changeLanguage(lang);
  };

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100">
      <div className="mx-auto max-w-4xl px-6 py-12">
        <header className="flex items-center justify-between gap-4 border-b border-slate-800 pb-6">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-emerald-500/15 p-2.5 text-emerald-400">
              <Radar className="h-6 w-6" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight">{t("appTitle")}</h1>
              <p className="text-sm text-slate-400">{t("appSubtitle")}</p>
            </div>
          </div>

          <div
            className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-1 text-xs font-medium"
            role="group"
            aria-label={t("languageToggle")}
          >
            <button
              type="button"
              onClick={() => toggleLanguage("en")}
              className={`rounded-md px-3 py-1.5 transition ${
                currentLang.startsWith("en")
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              EN
            </button>
            <button
              type="button"
              onClick={() => toggleLanguage("es")}
              className={`rounded-md px-3 py-1.5 transition ${
                currentLang.startsWith("es")
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              ES
            </button>
          </div>
        </header>

        <section className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">{t("statusTitle")}</h2>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300 ring-1 ring-emerald-500/30">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              {t("privacyBadge")}
            </span>
          </div>

          <div className="mt-4 text-sm">
            {isLoading && <p className="text-slate-400">{t("statusChecking")}</p>}
            {isError && <p className="text-amber-400">{t("statusOffline")}</p>}
            {data && (
              <div className="flex flex-wrap items-center gap-4 text-emerald-300">
                <span>
                  {t("statusOnline")} (v{data.version})
                </span>
                <span className="text-slate-400">
                  {t("aiProviderLabel")}:{" "}
                  <strong className="text-slate-100">{data.ai_provider}</strong>
                </span>
              </div>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}

export default App;
