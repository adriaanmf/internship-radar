import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "./i18n";
import { App } from "./App";

beforeEach(async () => {
  await i18n.changeLanguage("en");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("renders title, privacy badge, online API status, and switches language", async () => {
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
    expect(await screen.findByText(/Backend API is online/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "ES" }));
    expect(await screen.findByText(/API del backend en línea/i)).toBeInTheDocument();
  });
});
