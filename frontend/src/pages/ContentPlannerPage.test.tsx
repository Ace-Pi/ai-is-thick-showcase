import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ContentPlannerPage } from "./ContentPlannerPage";
import type { ContentPlannerData, ContentScheduleEntry } from "../types/planner";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("schedules a Personal Experience package beside General Lesson options", async () => {
  const experienceEntry: ContentScheduleEntry = {
    id: 12,
    track: "personal_experience",
    package_id: 8,
    experience_id: 4,
    title: "Storyboard experiment",
    format: "carousel",
    package_status: "ready",
    planned_date: "2026-10-20",
    status: "planned",
    notes: "Check the export",
    created_at: "2026-10-16T12:00:00Z",
    updated_at: "2026-10-16T12:00:00Z",
  };
  let data: ContentPlannerData = {
    available_packages: [
      { track: "general_lesson", package_id: 3, experience_id: null, title: "General context", format: "LinkedIn + X", status: "ready" },
      { track: "personal_experience", package_id: 8, experience_id: 4, title: "Storyboard experiment", format: "carousel", status: "ready" },
    ],
    entries: [],
    publications: [{
      track: "general_lesson", package_id: 2, experience_id: null, title: "Published lesson", format: "LinkedIn + X",
      platform: "linkedin", url: "https://linkedin.com/posts/published-lesson", published_at: "2026-10-15T12:00:00Z",
    }],
  };
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, options) => {
    const url = String(input);
    const method = options?.method ?? "GET";
    if (url === "/api/v1/content-planner" && method === "GET") return new Response(JSON.stringify(data));
    if (url === "/api/v1/content-planner/entries" && method === "POST") {
      const body = JSON.parse(String(options?.body));
      expect(body.track).toBe("personal_experience");
      expect(body.package_id).toBe(8);
      expect(body.planned_date).toBe("2026-10-20");
      data = { ...data, available_packages: data.available_packages.filter((item) => item.package_id !== 8 || item.track !== "personal_experience"), entries: [experienceEntry] };
      return new Response(JSON.stringify(experienceEntry), { status: 201 });
    }
    return new Response("Not found", { status: 404 });
  });

  render(<MemoryRouter><ContentPlannerPage /></MemoryRouter>);
  const readyPackage = await screen.findByLabelText("Ready package");
  expect(readyPackage.querySelectorAll("option")).toHaveLength(3);
  expect(screen.getByRole("link", { name: "Open published post ↗" })).toHaveAttribute("href", "https://linkedin.com/posts/published-lesson");

  fireEvent.change(readyPackage, { target: { value: "personal_experience:8" } });
  fireEvent.change(screen.getByLabelText("Planned date"), { target: { value: "2026-10-20" } });
  fireEvent.change(screen.getByLabelText("Schedule notes"), { target: { value: "Check the export" } });
  fireEvent.click(screen.getByRole("button", { name: "Add to schedule" }));

  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/content-planner/entries", expect.objectContaining({ method: "POST" })));
  expect(await screen.findByRole("link", { name: "Storyboard experiment" })).toHaveAttribute("href", "/experiences/4/studio?package=8&stage=Package%20Review");
  expect(screen.getByText("Personal Experience · carousel · Package ready")).toBeInTheDocument();
});
