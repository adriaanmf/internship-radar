import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "./i18n";
import { App } from "./App";

beforeEach(async () => {
  localStorage.clear();
  await i18n.changeLanguage("en");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("renders login/demo screen, switches EN/ES, and enters demo radar", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/demo")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              access_token: "demo-access",
              refresh_token: "demo-refresh",
              token_type: "bearer",
              user: {
                id: "u1",
                email: "demo@internship-radar.dev",
                full_name: "Alex Mercer (Demo)",
                is_demo: true,
                created_at: "2026-12-18T00:00:00Z",
              },
            }),
          };
        }
        if (url.includes("/jobs")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              total: 1,
              page: 1,
              page_size: 20,
              items: [
                {
                  id: "job-1",
                  created_by_user_id: null,
                  source: "arbeitnow",
                  external_id: "demo-eu-1",
                  dedup_hash: "abc",
                  url: "https://example.eu/1",
                  title: "Backend Engineering Intern",
                  company: "NordicFlow GmbH",
                  location: "Berlin, Germany",
                  region: "EU",
                  country_code: "DE",
                  modality: "hybrid",
                  seniority: "intern",
                  languages_required: ["English"],
                  requires_local_work_auth: false,
                  description_raw: "Python and FastAPI",
                  parsed_requirements: null,
                  deadline_at: null,
                  published_at: null,
                  is_active: true,
                  created_at: "2026-12-18T00:00:00Z",
                  match: {
                    total_score: 88,
                    skill_score: 90,
                    semantic_score: 85,
                    matched_skills: ["Python", "FastAPI"],
                    missing_required: ["Docker"],
                    missing_nice_to_have: [],
                    fit_warnings: [],
                    gap_analysis: null,
                    computed_at: null,
                  },
                },
              ],
            }),
          };
        }
        if (url.includes("/applications")) {
          return { ok: true, status: 200, json: async () => [] };
        }
        return { ok: false, status: 404, json: async () => ({}) };
      }),
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    );

    expect(
      screen.getByRole("button", { name: /Enter as Demo Candidate/i }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "ES" }));
    expect(
      await screen.findByRole("button", { name: /Entrar como usuario demo/i }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "EN" }));
    fireEvent.click(screen.getByRole("button", { name: /Enter as Demo Candidate/i }));

    expect(await screen.findByText("Backend Engineering Intern")).toBeInTheDocument();
    expect(screen.getByText("88% Match")).toBeInTheDocument();
  });
});
