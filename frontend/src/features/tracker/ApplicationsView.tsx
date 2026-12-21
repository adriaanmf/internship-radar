import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, Download, NotebookPen, Trash2 } from "lucide-react";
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
  const [editingNoteId, setEditingNoteId] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState("");
  const [exportError, setExportError] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);

  const appsQuery = useQuery({
    queryKey: ["applications", tab],
    queryFn: () => listApplications(tab === "deadlines"),
  });

  const updateMutation = useMutation({
    mutationFn: (payload: { id: string; status?: ApplicationStatus; notes?: string }) =>
      updateApplication(payload.id, { status: payload.status, notes: payload.notes }),
    onSuccess: () => {
      setMutationError(null);
      setEditingNoteId(null);
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err) => {
      setMutationError(err instanceof Error ? err.message : "Failed to update application");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteApplication(id),
    onSuccess: () => {
      setMutationError(null);
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
    onError: (err) => {
      setMutationError(err instanceof Error ? err.message : "Failed to delete application");
    },
  });

  const handleExportIcs = async () => {
    setExportError(null);
    try {
      await downloadApplicationsIcs();
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Could not export calendar");
    }
  };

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
          onClick={() => void handleExportIcs()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
        >
          <Download className="h-4 w-4 text-emerald-400" aria-hidden="true" />
          {t("tracker.exportIcs")}
        </button>
      </div>

      {exportError && <p className="text-xs text-rose-400">{exportError}</p>}
      {mutationError && <p className="text-xs text-rose-400">{mutationError}</p>}

      {appsQuery.isError ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center text-sm text-rose-300">
          {appsQuery.error instanceof Error ? appsQuery.error.message : "Failed to load applications"}
        </div>
      ) : applications.length === 0 ? (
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
                      {app.notes && editingNoteId !== app.id && (
                        <p className="mt-1.5 line-clamp-2 text-[11px] text-slate-400">{app.notes}</p>
                      )}

                      {editingNoteId === app.id && (
                        <div className="mt-2 space-y-1.5">
                          <textarea
                            rows={2}
                            value={noteDraft}
                            onChange={(e) => setNoteDraft(e.target.value)}
                            placeholder={t("tracker.notesPlaceholder")}
                            className="w-full rounded-md border border-slate-700 bg-slate-900 p-1.5 text-[11px] text-white"
                          />
                          <button
                            type="button"
                            onClick={() => updateMutation.mutate({ id: app.id, notes: noteDraft })}
                            className="w-full rounded-md bg-emerald-500 py-1 text-[11px] font-semibold text-slate-950"
                          >
                            {t("tracker.saveNotes")}
                          </button>
                        </div>
                      )}

                      <div className="mt-2.5 flex items-center justify-between gap-1">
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
                          onClick={() => {
                            setEditingNoteId(editingNoteId === app.id ? null : app.id);
                            setNoteDraft(app.notes ?? "");
                          }}
                          className="rounded-md p-1 text-slate-400 hover:text-emerald-400"
                          aria-label={t("tracker.saveNotes")}
                        >
                          <NotebookPen className="h-3.5 w-3.5" />
                        </button>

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
