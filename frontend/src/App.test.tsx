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

  it("handles 6-digit email verification after registration when required", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/register")) {
          return {
            ok: true,
            status: 201,
            json: async () => ({
              verification_required: true,
              access_token: null,
              refresh_token: null,
              token_type: "bearer",
              user: {
                id: "u2",
                email: "new@example.com",
                full_name: "New Candidate",
                is_demo: false,
                is_email_verified: false,
                created_at: "2026-12-21T00:00:00Z",
              },
            }),
          };
        }
        if (url.endsWith("/auth/verify-email")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              access_token: "verified-access",
              refresh_token: "verified-refresh",
              token_type: "bearer",
              user: {
                id: "u2",
                email: "new@example.com",
                full_name: "New Candidate",
                is_demo: false,
                is_email_verified: true,
                created_at: "2026-12-21T00:00:00Z",
              },
            }),
          };
        }
        if (url.includes("/jobs")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({ total: 0, page: 1, page_size: 20, items: [] }),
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

    const { container } = render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    const textInputs = container.querySelectorAll('input[type="text"], input[type="email"], input[type="password"]');
    fireEvent.change(textInputs[0], { target: { value: "New Candidate" } });
    fireEvent.change(textInputs[1], { target: { value: "new@example.com" } });
    fireEvent.change(textInputs[2], { target: { value: "StrongPassword123!" } });

    const submitButtons = screen.getAllByRole("button", { name: "Create account" });
    fireEvent.click(submitButtons[submitButtons.length - 1]);

    expect(await screen.findByText("Verify your email")).toBeInTheDocument();
    const otpInput = screen.getByPlaceholderText("123456");
    fireEvent.change(otpInput, { target: { value: "654321" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify & sign in" }));

    expect(await screen.findByText(/No matching offers yet/i)).toBeInTheDocument();
  });

  it("paginates job listings when total exceeds page size", async () => {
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
          const isPage2 = url.includes("page=2");
          return {
            ok: true,
            status: 200,
            json: async () => ({
              total: 25,
              page: isPage2 ? 2 : 1,
              page_size: 20,
              items: [
                {
                  id: isPage2 ? "job-21" : "job-1",
                  created_by_user_id: null,
                  source: "arbeitnow",
                  external_id: null,
                  dedup_hash: isPage2 ? "h21" : "h1",
                  url: null,
                  title: isPage2 ? "Page Two Role" : "Page One Role",
                  company: "EuroLabs",
                  location: "Berlin, Germany",
                  region: "EU",
                  country_code: "DE",
                  modality: "hybrid",
                  seniority: "intern",
                  languages_required: ["English"],
                  requires_local_work_auth: false,
                  description_raw: "Python",
                  parsed_requirements: null,
                  deadline_at: null,
                  published_at: null,
                  is_active: true,
                  created_at: "2026-12-18T00:00:00Z",
                  match: null,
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

    fireEvent.click(screen.getByRole("button", { name: /Enter as Demo Candidate/i }));
    expect(await screen.findByText("Page One Role")).toBeInTheDocument();
    expect(screen.getByText(/Page 1 of 2/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("Page Two Role")).toBeInTheDocument();
  });

  it("prompts to complete profile when user has no skills or CV", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/login")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              access_token: "user-access",
              refresh_token: "user-refresh",
              token_type: "bearer",
              user: {
                id: "u3",
                email: "fresh@example.com",
                full_name: "Fresh User",
                is_demo: false,
                created_at: "2026-12-21T00:00:00Z",
              },
            }),
          };
        }
        if (url.endsWith("/profile")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              id: "p3",
              user_id: "u3",
              skills: [],
              target_roles: [],
              target_regions: [],
              work_authorizations: [],
              spoken_languages: [],
              preferred_modalities: [],
              experience_level: "intern",
              sanitized_cv_text: null,
              structured_cv: null,
              cv_version_hash: null,
              embedding_provider: null,
              updated_at: "2026-12-21T00:00:00Z",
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
                  external_id: null,
                  dedup_hash: "h1",
                  url: null,
                  title: "Backend Intern",
                  company: "EuroLabs",
                  location: "Berlin, Germany",
                  region: "EU",
                  country_code: "DE",
                  modality: "hybrid",
                  seniority: "intern",
                  languages_required: ["English"],
                  requires_local_work_auth: false,
                  description_raw: "Python",
                  parsed_requirements: null,
                  deadline_at: null,
                  published_at: null,
                  is_active: true,
                  created_at: "2026-12-18T00:00:00Z",
                  match: null,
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

    const { container } = render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    );

    const emailInput = container.querySelector('input[type="email"]')!;
    const passwordInput = container.querySelector('input[type="password"]')!;
    fireEvent.change(emailInput, { target: { value: "fresh@example.com" } });
    fireEvent.change(passwordInput, { target: { value: "StrongPassword123!" } });

    const submitButtons = screen.getAllByRole("button", { name: "Sign in" });
    fireEvent.click(submitButtons[submitButtons.length - 1]);

    expect(
      await screen.findByText(/Upload your CV or add skills in Profile & CV/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Go to Profile & CV" })).toBeInTheDocument();
    expect(screen.queryByText(/% Match/i)).not.toBeInTheDocument();
  });
});
