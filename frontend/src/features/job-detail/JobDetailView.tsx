import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, BookmarkCheck, ExternalLink, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  analyzeJobMatch,
  createApplication,
  getJobDetail,
  listApplications,
} from "../../api/client";
import { MatchBadge } from "../../components/MatchBadge";

interface JobDetailViewProps {
  jobId: string;
  onBack: () => void;
  onGoToProfile?: () => void;
}

export function JobDetailView({ jobId, onBack, onGoToProfile }: JobDetailViewProps) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const lang = (i18n.resolvedLanguage ?? i18n.language).startsWith("es") ? "es" : "en";

  const jobQuery = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => getJobDetail(jobId),
  });

  const appsQuery = useQuery({
    queryKey: ["applications"],
    queryFn: () => listApplications(false),
  });

  const isTracked = (appsQuery.data ?? []).some((app) => app.job_id === jobId);

  const trackMutation = useMutation({
    mutationFn: () => createApplication(jobId, "saved"),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const analyzeMutation = useMutation({
    mutationFn: (forceRefresh: boolean) => analyzeJobMatch(jobId, lang, forceRefresh),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["job", jobId] });
    },
  });

  if (jobQuery.isLoading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
        Loading...
      </div>
    );
  }

  if (jobQuery.isError || !jobQuery.data) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          {t("detail.back")}
        </button>
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-300">
          {jobQuery.error instanceof Error ? jobQuery.error.message : "Failed to load job details"}
        </div>
      </div>
    );
  }

  const job = jobQuery.data;
  const match = job.match;
  const gap = match?.gap_analysis;

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          {t("detail.back")}
        </button>

        <div className="flex items-center gap-2">
          {job.url && (
            <a
              href={job.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              {t("detail.openExternal")}
            </a>
          )}
          <button
            type="button"
            disabled={isTracked || trackMutation.isPending}
            onClick={() => trackMutation.mutate()}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-1.5 text-xs font-semibold ${
              isTracked
                ? "bg-emerald-500/15 text-emerald-300"
                : "bg-emerald-500 text-slate-950 hover:bg-emerald-400"
            }`}
          >
            <BookmarkCheck className="h-4 w-4" aria-hidden="true" />
            {isTracked ? t("radar.trackedBadge") : t("radar.trackBtn")}
          </button>
        </div>
      </div>

      {trackMutation.isError && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
          {trackMutation.error instanceof Error
            ? trackMutation.error.message
            : "Failed to track job"}
        </div>
      )}

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-white">{job.title}</h2>
            <p className="mt-1 text-sm text-slate-300">
              {job.company} · {job.location || job.region} · {job.modality} · {job.seniority}
            </p>
          </div>
          {match && <MatchBadge score={match.total_score} />}
        </div>

        {!match && (
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-100">
            <span>{t("detail.noMatchProfileHint")}</span>
            {onGoToProfile && (
              <button
                type="button"
                onClick={onGoToProfile}
                className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400"
              >
                {t("radar.goToProfile")}
              </button>
            )}
          </div>
        )}

        {match && (
          <div className="mt-6 space-y-5">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">{t("detail.scoreBreakdown")}</h3>
              <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                  <p className="text-xs text-slate-400">Total Match</p>
                  <p className="text-xl font-bold text-white">{match.total_score}%</p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                  <p className="text-xs text-slate-400">Skill Coverage</p>
                  <p className="text-xl font-bold text-emerald-400">{match.skill_score}%</p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                  <p className="text-xs text-slate-400">Semantic Similarity (pgvector)</p>
                  <p className="text-xl font-bold text-sky-400">{match.semantic_score}%</p>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-emerald-300">
                  {t("detail.youHave")}
                </h4>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {match.matched_skills.length > 0 ? (
                    match.matched_skills.map((skill) => (
                      <span
                        key={skill}
                        className="rounded-md bg-emerald-500/15 px-2 py-0.5 text-xs text-emerald-200"
                      >
                        {skill}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-400">{t("detail.none")}</span>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-rose-500/20 bg-rose-500/5 p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-rose-300">
                  {t("detail.missingCritical")}
                </h4>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {match.missing_required.length > 0 ? (
                    match.missing_required.map((skill) => (
                      <span
                        key={skill}
                        className="rounded-md bg-rose-500/15 px-2 py-0.5 text-xs text-rose-200"
                      >
                        {skill}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-400">{t("detail.none")}</span>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-amber-300">
                  {t("detail.missingNice")}
                </h4>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {match.missing_nice_to_have.length > 0 ? (
                    match.missing_nice_to_have.map((skill) => (
                      <span
                        key={skill}
                        className="rounded-md bg-amber-500/15 px-2 py-0.5 text-xs text-amber-200"
                      >
                        {skill}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-400">{t("detail.none")}</span>
                  )}
                </div>
              </div>
            </div>

            {(match.fit_warnings ?? []).length > 0 && (
              <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                {match.fit_warnings.map((warn) => (
                  <p key={warn} className="flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{warn}</span>
                  </p>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <Sparkles className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            {t("detail.aiTitle")}
          </h3>
          <button
            type="button"
            disabled={analyzeMutation.isPending || !match}
            onClick={() => analyzeMutation.mutate(Boolean(gap))}
            className="rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            {gap ? t("detail.aiRegenerate") : t("detail.aiGenerate")}
          </button>
        </div>

        {analyzeMutation.isError && (
          <div className="mt-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
            {analyzeMutation.error instanceof Error
              ? analyzeMutation.error.message
              : "Failed to generate AI analysis"}
          </div>
        )}

        {gap && (
          <div className="mt-4 space-y-3 text-sm text-slate-200">
            <p className="text-slate-300">{gap.summary}</p>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div>
                <h4 className="text-xs font-semibold text-emerald-300">{t("detail.aiStrengths")}</h4>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-300">
                  {gap.strengths.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="text-xs font-semibold text-rose-300">{t("detail.aiCritical")}</h4>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-300">
                  {gap.critical_gaps.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="text-xs font-semibold text-sky-300">{t("detail.aiPlan")}</h4>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-300">
                  {gap.action_plan.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <h3 className="text-base font-semibold text-white">{t("detail.description")}</h3>
        <pre className="mt-3 whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-300">
          {job.description_raw}
        </pre>
      </div>
    </section>
  );
}
