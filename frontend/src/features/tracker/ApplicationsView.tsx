import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, Download, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  deleteApplication,
  downloadApplicationsIcs,
  listApplications,
  updateApplication,
} from "../../api/client";
import type { Application, ApplicationStatus } from "../../types/api";

const KANBAN_STATUSES: ApplicationStatus[] = [
  "saved",
  "preparing",
  "applied",
  "interview",
  "offer",
  "rejected",
];

interface ApplicationsViewProps {
  onSelectJob: (jobId: string) => void;
}

export function ApplicationsView({ onSelectJob }: ApplicationsViewProps) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"kanban" | "deadlines">("kanban");

  const appsQuery = useQuery({
    queryKey: ["applications", tab],
    queryFn: () => listApplications(tab === "deadlines"),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: ApplicationStatus }) =>
      updateApplication(id, { status }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteApplication(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const applications = appsQuery.data ?? [];

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => setTab("kanban")}
            className={`rounded-lg px-3 py-1.5 ${
              tab === "kanban" ? "bg-emerald-500 text-slate-950" : "text-slate-300"
            }`}
          >
            {t("tracker.kanbanTab")}
          </button>
          <button
            type="button"
            onClick={() => setTab("deadlines")}
            className={`rounded-lg px-3 py-1.5 ${
              tab === "deadlines" ? "bg-emerald-500 text-slate-950" : "text-slate-300"
            }`}
          >
            {t("tracker.deadlinesTab")}
          </button>
        </div>

        <button
          type="button"
          onClick={() => void downloadApplicationsIcs()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
        >
          <Download className="h-4 w-4 text-emerald-400" aria-hidden="true" />
          {t("tracker.exportIcs")}
        </button>
      </div>

      {applications.length === 0 ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
          {t("tracker.empty")}
        </div>
      ) : tab === "deadlines" ? (
        <div className="space-y-2.5">
          {applications.map((app: Application) => (
            <div
              key={app.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4"
            >
              <div>
                <h3
                  onClick={() => onSelectJob(app.job_id)}
                  className="cursor-pointer text-sm font-semibold text-white hover:text-emerald-400"
                >
                  {app.job.title} — {app.job.company}
                </h3>
                <p className="mt-0.5 text-xs text-slate-400">
                  {t(`tracker.statuses.${app.status}`)} · {app.job.region}
                </p>
              </div>
              {app.deadline_at && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/15 px-3 py-1 text-xs font-medium text-amber-300">
                  <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                  {new Date(app.deadline_at).toLocaleDateString()}
                </span>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:grid-cols-6">
          {KANBAN_STATUSES.map((statusKey) => {
            const colItems = applications.filter((app) => app.status === statusKey);
            return (
              <div
                key={statusKey}
                className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/60 p-3"
              >
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-300">
                    {t(`tracker.statuses.${statusKey}`)}
                  </h3>
                  <span className="rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                    {colItems.length}
                  </span>
                </div>

                <div className="space-y-2.5">
                  {colItems.map((app) => (
                    <div
                      key={app.id}
                      className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs"
                    >
                      <p
                        onClick={() => onSelectJob(app.job_id)}
                        className="cursor-pointer font-semibold text-white hover:text-emerald-400"
                      >
                        {app.job.title}
                      </p>
                      <p className="mt-0.5 text-slate-400">{app.job.company}</p>
                      {app.deadline_at && (
                        <p className="mt-1 text-[11px] text-amber-300">
                          {new Date(app.deadline_at).toLocaleDateString()}
                        </p>
                      )}

                      <div className="mt-2.5 flex items-center justify-between gap-1.5">
                        <select
                          aria-label="Status"
                          value={app.status}
                          onChange={(e) =>
                            updateMutation.mutate({
                              id: app.id,
                              status: e.target.value as ApplicationStatus,
                            })
                          }
                          className="w-full rounded-md border border-slate-700 bg-slate-900 px-1.5 py-1 text-[11px] text-slate-200"
                        >
                          {KANBAN_STATUSES.map((opt) => (
                            <option key={opt} value={opt}>
                              {t(`tracker.statuses.${opt}`)}
                            </option>
                          ))}
                        </select>

                        <button
                          type="button"
                          onClick={() => deleteMutation.mutate(app.id)}
                          className="rounded-md p-1 text-slate-500 hover:text-rose-400"
                          aria-label={t("tracker.remove")}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
