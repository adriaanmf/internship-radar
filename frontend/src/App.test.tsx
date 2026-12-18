import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import "./i18n";
import { App } from "./App";

describe("App", () => {
  it("renders title and privacy badge", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: "ok",
          service: "Internship Radar API",
          version: "0.1.0",
          ai_provider: "mock",
        }),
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

    expect(screen.getByRole("heading", { name: "Internship Radar" })).toBeInTheDocument();
    expect(screen.getByText(/PII Scrubber/i)).toBeInTheDocument();
  });
});
