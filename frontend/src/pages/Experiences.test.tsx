import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../App";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });
const experience = { id: 1, key: "demo-01", title: "Storyboard incident", project: "Demo Studio", category: "AI", summary: "Timing gaps", status: "draft", evidence_strength: "recorded", what_i_was_trying_to_do: "Build a storyboard", what_went_wrong: "Timing gaps", what_i_tried: null, what_fixed_it: null, why_fix_worked: null, what_i_learned: null, where_used: null, evidence: [{ id: 1, title: "Source account", type: "document", description: "Original account" }], lesson_links: [{ id: 1, lesson_id: 2, relationship_type: "demonstrates" }], packages: [] };
it("opens an experience from the list and edits its story", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input);
    if (path.includes("/lessons")) return new Response(JSON.stringify({ items: [{ id: 2, title: "Own the timing" }] }));
    if (path.includes("/experiences/1")) return new Response(JSON.stringify(experience));
    return new Response(JSON.stringify([experience]));
  });
  render(<MemoryRouter initialEntries={["/experiences"]}><App /></MemoryRouter>);
  fireEvent.click(await screen.findByText("Storyboard incident"));
  fireEvent.click(await screen.findByRole("link", { name: "Open experience →" }));
  fireEvent.change(await screen.findByLabelText("what i tried"), { target: { value: "Split into sections" } });
  fireEvent.click(screen.getByRole("button", { name: "Save story" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/experiences/1", expect.objectContaining({ method: "PATCH", body: expect.stringContaining("Split into sections") })));
  expect(screen.getByRole("link", { name: "Own the timing" })).toHaveAttribute("href", "/lessons/2");
  expect(screen.getByRole("heading", { name: "Content Packages" })).toBeInTheDocument();
});
it("removes evidence and links and archives an experience", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, options) => {
    if (String(input).includes("/lessons?")) return new Response(JSON.stringify({ items: [{ id: 2, title: "Own the timing" }] }));
    if (options?.method === "DELETE") return new Response(null, { status: 204 });
    return new Response(JSON.stringify(experience));
  });
  render(<MemoryRouter initialEntries={["/experiences/1"]}><App /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: "Remove evidence" }));
  await screen.findByRole("status");
  fireEvent.click(screen.getByRole("button", { name: "Remove link" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/experiences/1/lesson-links/1", expect.objectContaining({ method: "DELETE" })));
  await screen.findByRole("status");
  fireEvent.click(screen.getByRole("button", { name: "Archive" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/experiences/1/archive", expect.objectContaining({ method: "POST" })));
});

it("adds evidence and a Lesson link and restores an archived experience", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    if (String(input).includes("/lessons?")) return new Response(JSON.stringify({ items: [{ id: 2, title: "Own the timing" }] }));
    return new Response(JSON.stringify({ ...experience, status: "archived", evidence: [], lesson_links: [] }));
  });
  render(<MemoryRouter initialEntries={["/experiences/1"]}><App /></MemoryRouter>);
  fireEvent.change(await screen.findByLabelText("Evidence title"), { target: { value: "Observed result" } });
  fireEvent.click(screen.getByRole("button", { name: "Add evidence" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/experiences/1/evidence", expect.objectContaining({ method: "POST", body: expect.stringContaining("Observed result") })));
  await screen.findByRole("status");
  fireEvent.change(screen.getByLabelText("General Lesson"), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Add Lesson link" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/experiences/1/lesson-links", expect.objectContaining({ method: "POST", body: expect.stringContaining('"lesson_id":2') })));
  await screen.findByRole("status");
  fireEvent.click(screen.getByRole("button", { name: "Restore" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/experiences/1/restore", expect.objectContaining({ method: "POST" })));
});
