import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../App";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("shows package readiness and manual publication links in the Experience Library", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify([{
    id: 4,
    key: "storyboard-experiment",
    title: "Storyboard experiment",
    project: "Demo Studio",
    category: "AI",
    summary: "A checked account",
    status: "active",
    evidence_strength: "recorded",
    what_i_was_trying_to_do: null,
    what_went_wrong: null,
    what_i_tried: null,
    what_fixed_it: null,
    why_fix_worked: null,
    what_i_learned: null,
    where_used: null,
    created_at: "2026-10-15T12:00:00Z",
    updated_at: "2026-10-15T12:00:00Z",
    evidence: [],
    lesson_links: [],
    packages: [{
      id: 8,
      format: "carousel",
      status: "published",
      approved_at: "2026-10-15T12:00:00Z",
      published_at: "2026-10-16T12:00:00Z",
      publications: [{ id: 10, platform: "linkedin", url: "https://linkedin.com/posts/storyboard", published_at: "2026-10-16T12:00:00Z" }],
    }],
  }])));

  render(<MemoryRouter initialEntries={["/experiences"]}><App /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: "Expand Storyboard experiment" }));
  expect(screen.getByText("carousel · #8")).toBeInTheDocument();
  expect(screen.getAllByText("published").find((element) => element.tagName === "SPAN")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "linkedin post ↗" })).toHaveAttribute("href", "https://linkedin.com/posts/storyboard");
  expect(screen.getByRole("link", { name: "Open package →" })).toHaveAttribute("href", "/experiences/4/studio?package=8&stage=Package%20Review");
});
