import { useEffect, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, ShieldCheck, Upload, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import { fetchProfile, recomputeMatches, updateProfile, uploadCvPdf } from "../../api/client";

export function ProfileView() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const profileQuery = useQuery({
    queryKey: ["profile"],
    queryFn: fetchProfile,
  });

  const [skills, setSkills] = useState<string[]>([]);
  const [newSkill, setNewSkill] = useState("");
  const [rolesText, setRolesText] = useState("");
  const [regions, setRegions] = useState<string[]>([]);
  const [workAuth, setWorkAuth] = useState<string[]>([]);
  const [languagesText, setLanguagesText] = useState("");
  const [experienceLevel, setExperienceLevel] = useState("intern");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (profileQuery.data) {
      setSkills(profileQuery.data.skills);
      setRolesText(profileQuery.data.target_roles.join(", "));
      setRegions(profileQuery.data.target_regions);
      setWorkAuth(profileQuery.data.work_authorizations);
      setLanguagesText(profileQuery.data.spoken_languages.join(", "));
      setExperienceLevel(profileQuery.data.experience_level);
    }
  }, [profileQuery.data]);

  const cvMutation = useMutation({
    mutationFn: (file: File) => uploadCvPdf(file, false),
    onSuccess: (updated) => {
      setErrorMsg(null);
      queryClient.setQueryData(["profile"], updated);
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["job"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "PDF upload failed");
    },
  });

  const saveMutation = useMutation({
    mutationFn: async () => {
      await updateProfile({
        skills,
        target_roles: rolesText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        target_regions: regions,
        work_authorizations: workAuth,
        spoken_languages: languagesText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        experience_level: experienceLevel,
      });
      return recomputeMatches();
    },
    onSuccess: (res) => {
      setErrorMsg(null);
      setStatusMsg(t("profile.savedToast", { count: res.processed_jobs }));
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["job"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Save failed");
    },
  });

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) {
      cvMutation.mutate(file);
    }
  };

  const addSkill = () => {
    const trimmed = newSkill.trim();
    if (!trimmed) return;
    if (!skills.some((s) => s.toLowerCase() === trimmed.toLowerCase())) {
      setSkills([...skills, trimmed]);
    }
    setNewSkill("");
  };

  const toggleItem = (list: string[], setList: (next: string[]) => void, value: string) => {
    if (list.includes(value)) {
      setList(list.filter((item) => item !== value));
    } else {
      setList([...list, value]);
    }
  };

  if (profileQuery.isLoading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
        Loading...
      </div>
    );
  }

  if (profileQuery.isError) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center text-sm text-rose-300">
        {profileQuery.error instanceof Error
          ? profileQuery.error.message
          : "Failed to load profile"}
      </div>
    );
  }

  return (
    <section className="space-y-6">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-white">{t("profile.cvCardTitle")}</h2>
            <p className="mt-1 flex items-center gap-1.5 text-xs text-emerald-300">
              <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              {t("profile.cvPrivacyHint")}
            </p>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400">
            <Upload className="h-4 w-4" aria-hidden="true" />
            {cvMutation.isPending ? t("profile.uploading") : t("profile.uploadButton")}
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={handleFileChange}
              className="hidden"
            />
          </label>
        </div>

        {profileQuery.data?.sanitized_cv_text && (
          <div className="mt-4">
            <p className="mb-1.5 text-xs font-medium text-slate-400">
              {t("profile.sanitizedPreview")}
            </p>
            <pre className="max-h-40 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-xs text-slate-300">
              {profileQuery.data.sanitized_cv_text}
            </pre>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
        <div>
          <h3 className="text-sm font-semibold text-white">{t("profile.skillsTitle")}</h3>
          <div className="mt-2 flex flex-wrap gap-2">
            {skills.map((skill) => (
              <span
                key={skill}
                className="inline-flex items-center gap-1.5 rounded-full bg-slate-800 px-3 py-1 text-xs font-medium text-slate-100"
              >
                {skill}
                <button
                  type="button"
                  onClick={() => setSkills(skills.filter((s) => s !== skill))}
                  className="text-slate-400 hover:text-rose-400"
                  aria-label={`Remove ${skill}`}
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </span>
            ))}
          </div>

          <div className="mt-3 flex gap-2">
            <input
              type="text"
              value={newSkill}
              onChange={(e) => setNewSkill(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addSkill();
                }
              }}
              placeholder={t("profile.addSkillPlaceholder")}
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
            />
            <button
              type="button"
              onClick={addSkill}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
            >
              <Plus className="h-4 w-4" />
              Add
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-300">{t("profile.rolesTitle")}</label>
            <input
              type="text"
              value={rolesText}
              onChange={(e) => setRolesText(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">{t("profile.languagesTitle")}</label>
            <input
              type="text"
              value={languagesText}
              onChange={(e) => setLanguagesText(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <p className="mb-2 text-xs text-slate-300">{t("profile.regionsTitle")}</p>
            <div className="flex flex-wrap gap-2">
              {["EU", "NA", "REMOTE"].map((reg) => (
                <button
                  key={reg}
                  type="button"
                  onClick={() => toggleItem(regions, setRegions, reg)}
                  className={`rounded-lg px-3 py-1 text-xs font-medium ${
                    regions.includes(reg)
                      ? "bg-emerald-500 text-slate-950"
                      : "border border-slate-700 text-slate-300"
                  }`}
                >
                  {reg}
                </button>
              ))}
            </div>
          </div>

          <div>
            <p className="mb-2 text-xs text-slate-300">{t("profile.authTitle")}</p>
            <div className="flex flex-wrap gap-2">
              {["EU", "NA"].map((auth) => (
                <button
                  key={auth}
                  type="button"
                  onClick={() => toggleItem(workAuth, setWorkAuth, auth)}
                  className={`rounded-lg px-3 py-1 text-xs font-medium ${
                    workAuth.includes(auth)
                      ? "bg-emerald-500 text-slate-950"
                      : "border border-slate-700 text-slate-300"
                  }`}
                >
                  {auth}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="mb-2 block text-xs text-slate-300">{t("profile.levelTitle")}</label>
            <select
              value={experienceLevel}
              onChange={(e) => setExperienceLevel(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
            >
              <option value="intern">Intern</option>
              <option value="coop">Co-op</option>
              <option value="new_grad">New Grad</option>
              <option value="junior">Junior</option>
            </select>
          </div>
        </div>

        {errorMsg && <p className="text-xs text-rose-400">{errorMsg}</p>}
        {statusMsg && <p className="text-xs text-emerald-300">{statusMsg}</p>}

        <button
          type="button"
          disabled={saveMutation.isPending}
          onClick={() => saveMutation.mutate()}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
        >
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          {saveMutation.isPending ? t("profile.saving") : t("profile.saveAndRecompute")}
        </button>
      </div>
    </section>
  );
}
