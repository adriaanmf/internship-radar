import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, BookmarkCheck, CalendarClock, ExternalLink, Search, UserCircle } from "lucide-react";
import { useTranslation } from "react-i18next";

import { createApplication, fetchProfile, listApplications, listJobs } from "../../api/client";
import { MatchBadge } from "../../components/MatchBadge";
import type { JobOffer } from "../../types/api";

interface RadarViewProps {
  onSelectJob: (jobId: string) => void;
  onGoToProfile?: () => void;
}

function formatDeadlineCountdown(deadlineIso: string | null): number | null {
  if (!deadlineIso) return null;
  const diffMs = new Date(deadlineIso).getTime() - Date.now();
  return Math.ceil(diffMs / (1000 * 60 * 60 * 24));
}

export function RadarView({ onSelectJob, onGoToProfile }: RadarViewProps) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const [query, setQuery] = useState("");
  const [region, setRegion] = useState("");
  const [seniority, setSeniority] = useState("");
  const [modality, setModality] = useState("");
  const [minScore, setMinScore] = useState(0);
  const [hasDeadline, setHasDeadline] = useState(false);
  const [sortBy, setSortBy] = useState<"match" | "recent">("match");
  const [page, setPage] = useState(1);

  const jobsQuery = useQuery({
    queryKey: ["jobs", { query, region, seniority, modality, minScore, hasDeadline, sortBy, page }],
    queryFn: () =>
      listJobs({
        query: query.trim() || undefined,
        region: region || undefined,
        seniority: seniority || undefined,
        modality: modality || undefined,
        minScore,
        hasDeadline,
        sortBy,
        page,
        pageSize: 20,
      }),
  });

  const appsQuery = useQuery({
    queryKey: ["applications"],
    queryFn: () => listApplications(false),
  });

  const profileQuery = useQuery({
    queryKey: ["profile"],
    queryFn: fetchProfile,
  });

  const isProfileIncomplete =
    Boolean(profileQuery.data) &&
    profileQuery.data!.skills.length === 0 &&
    !(profileQuery.data!.sanitized_cv_text ?? "").trim();

  const trackedJobIds = new Set((appsQuery.data ?? []).map((app) => app.job_id));

  const trackMutation = useMutation({
    mutationFn: (jobId: string) => createApplication(jobId, "saved"),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const totalJobs = jobsQuery.data?.total ?? 0;
  const pageSize = jobsQuery.data?.page_size ?? 20;
  const totalPages = Math.max(1, Math.ceil(totalJobs / pageSize));

  return (
    <section className="space-y-5">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
          <div className="relative md:col-span-2">
            <Search
              className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder={t("radar.searchPlaceholder")}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pr-3 pl-9 text-sm text-white focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <select
            value={region}
            onChange={(e) => {
              setRegion(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          >
            <option value="">{t("radar.regionAll")}</option>
            <option value="EU">EU / Europe</option>
            <option value="NA">North America (US/CA)</option>
            <option value="REMOTE">Remote</option>
          </select>

          <select
            value={seniority}
            onChange={(e) => {
              setSeniority(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          >
            <option value="">{t("radar.seniorityAll")}</option>
            <option value="intern">Intern</option>
            <option value="coop">Co-op</option>
            <option value="new_grad">New Grad</option>
            <option value="junior">Junior</option>
          </select>

          <select
            value={modality}
            onChange={(e) => {
              setModality(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          >
            <option value="">{t("radar.modalityAll")}</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">Onsite</option>
          </select>

          <select
            value={sortBy}
            onChange={(e) => {
              setSortBy(e.target.value as "match" | "recent");
              setPage(1);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          >
            <option value="match">{t("radar.sortMatch")}</option>
            <option value="recent">{t("radar.sortRecent")}</option>
          </select>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-4 border-t border-slate-800/80 pt-3 text-xs text-slate-300">
          <div className="flex items-center gap-3">
            <span>
              {t("radar.minMatch")}: <strong>{minScore}%</strong>
            </span>
            <input
              type="range"
              min={0}
              max={90}
              step={5}
              value={minScore}
              onChange={(e) => {
                setMinScore(Number(e.target.value));
                setPage(1);
              }}
              className="accent-emerald-500"
            />
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={hasDeadline}
              onChange={(e) => {
                setHasDeadline(e.target.checked);
                setPage(1);
              }}
              className="accent-emerald-500"
            />
            <span>{t("radar.deadlinesOnly")}</span>
          </label>
        </div>
      </div>

      {trackMutation.isError && (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300">
          {trackMutation.error instanceof Error
            ? trackMutation.error.message
            : "Failed to track job"}
        </div>
      )}

      {isProfileIncomplete && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-100">
          <p className="flex items-center gap-2">
            <UserCircle className="h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
            <span>{t("radar.completeProfileHint")}</span>
          </p>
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

      {jobsQuery.isLoading && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
          Loading...
        </div>
      )}

      {jobsQuery.isError && (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center text-sm text-rose-300">
          {jobsQuery.error instanceof Error ? jobsQuery.error.message : "Failed to load jobs"}
        </div>
      )}

      {!jobsQuery.isLoading && !jobsQuery.isError && (jobsQuery.data?.items.length ?? 0) === 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
          {t("radar.empty")}
        </div>
      )}

      <div className="space-y-3">
        {(jobsQuery.data?.items ?? []).map((job: JobOffer) => {
          const daysLeft = formatDeadlineCountdown(job.deadline_at);
          const isTracked = trackedJobIds.has(job.id);

          return (
            <article
              key={job.id}
              className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 transition hover:border-slate-700"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3
                      onClick={() => onSelectJob(job.id)}
                      className="cursor-pointer text-base font-semibold text-white hover:text-emerald-400"
                    >
                      {job.title}
                    </h3>
                    {job.match && <MatchBadge score={job.match.total_score} />}
                    {daysLeft !== null && (
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          daysLeft <= 5
                            ? "bg-amber-500/15 text-amber-300"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
                        {daysLeft >= 0
                          ? t("radar.daysLeft", { count: daysLeft })
                          : t("radar.expired")}
                      </span>
                    )}
                  </div>

                  <p className="mt-1 text-sm text-slate-300">
                    {job.company} ·{" "}
                    <span className="text-slate-400">
                      {job.location || job.region} ({job.region}
                      {job.country_code ? `/${job.country_code}` : ""}) · {job.modality} ·{" "}
                      {job.seniority}
                    </span>
                  </p>

                  {job.requires_local_work_auth && (
                    <p className="mt-1.5 inline-flex items-center gap-1 text-xs text-amber-300">
                      <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                      {t("radar.workAuthWarning")}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectJob(job.id)}
                    className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
                  >
                    {t("radar.viewXray")}
                  </button>
                  <button
                    type="button"
                    disabled={isTracked || trackMutation.isPending}
                    onClick={() => trackMutation.mutate(job.id)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                      isTracked
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-emerald-500 text-slate-950 hover:bg-emerald-400"
                    }`}
                  >
                    <BookmarkCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    {isTracked ? t("radar.trackedBadge") : t("radar.trackBtn")}
                  </button>
                  {job.url && (
                    <a
                      href={job.url}
                      target="_blank"
                      rel="noreferrer"
                      className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:text-white"
                      aria-label={t("detail.openExternal")}
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  )}
                </div>
              </div>

              {job.match && (
                <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
                  {job.match.matched_skills.slice(0, 5).map((skill) => (
                    <span
                      key={skill}
                      className="rounded-md bg-emerald-500/10 px-2 py-0.5 text-emerald-300"
                    >
                      ✓ {skill}
                    </span>
                  ))}
                  {job.match.missing_required.slice(0, 4).map((skill) => (
                    <span
                      key={skill}
                      className="rounded-md bg-rose-500/10 px-2 py-0.5 text-rose-300"
                    >
                      ✕ {skill}
                    </span>
                  ))}
                </div>
              )}
            </article>
          );
        })}
      </div>

      {!jobsQuery.isLoading && !jobsQuery.isError && totalJobs > pageSize && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/70 px-4 py-3 text-xs text-slate-300">
          <span>
            {t("radar.pageSummary", { page, totalPages, total: totalJobs })}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-slate-700 px-3 py-1.5 font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              {t("radar.previousPage")}
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="rounded-lg border border-slate-700 px-3 py-1.5 font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              {t("radar.nextPage")}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
