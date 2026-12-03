import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../App";
import type { ExperiencePackage, StoryReview } from "../types/experienceContent";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });
const caption = { hook: "My storyboard", personal_context: "I built a storyboard", what_happened: "Timing gaps", what_changed: "Smaller calls", takeaway: "Code owns timing", body: "My source-backed account." };
const poster = { metaphor: "A bounded workflow", motif_prompt: null, motif: null, desired_pose_tags: [], robot_asset_id: 1, template_id: 1, headline: "I LET CODE OWN TIMING", subheadline: null, annotation: null, annotations: [], footer: null, robot_composition: { mode: "none" as const, target: "none", side: "center" as const, flip: false, scale: 1, rotation: 0, offset_x: 0, offset_y: 0 } };

function setup(initialStage = "Story Review", initialPackages: ExperiencePackage[] = []) {
  let packages = initialPackages;
  let reviews: StoryReview[] = [];
  const mock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, options) => {
    const url = String(input);
    const json = options?.body ? JSON.parse(String(options.body)) : {};
    const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
    if (url === "/api/v1/assets?type=robot&approved=true") return response([{ id: 1, name: "Thinking robot", file_path: null }]);
    if (url === "/api/v1/poster-templates") return response([{ id: 1, name: "Big Lesson", active: true }]);
    if (url === "/api/v1/experiences/1") return response({ id: 1, title: "Storyboard incident", summary: "Source account", evidence: [], status: "draft" });
    if (url === "/api/v1/experiences/1/story-reviews") {
      if (options?.method === "POST") reviews = [{ id: 1, questions: [{ field: "what_i_tried", question: "What did you compare?", claim_type: "user_recollection", status: "pending", answer: null }] }];
      return response(options?.method === "POST" ? reviews[0] : reviews);
    }
    if (url.includes("/story-reviews/1/questions/0")) { reviews[0].questions[0] = { ...reviews[0].questions[0], ...json }; return response(reviews[0]); }
    if (url === "/api/v1/experiences/1/packages") {
      if (options?.method === "POST") { const p: ExperiencePackage = { id: packages.length + 1, experience_id: 1, format: json.format, status: "drafting", outline: null, current_caption_version_id: null, current_visual_version_id: null, captions: [], posters: [] }; packages = [...packages, p]; return response(p, 201); }
      return response(packages);
    }
    if (url.startsWith("/api/v1/experience-packages/") && options?.method === "DELETE") {
      const packageId = Number(url.split("/").at(-1));
      packages = packages.filter((item) => item.id !== packageId);
      return new Response(null, { status: 204 });
    }
    const p = packages[0];
    if (url.endsWith("/outline/generate")) return response({ outline: "1. My storyboard\n2. Smaller calls\n3. What I learned" });
    if (url.endsWith("/outline") && options?.method === "PATCH") { p.outline = json.outline; return response(p); }
    if (url.endsWith("/captions/generate")) { p.captions = [{ id: 10, version: 1, status: "draft", content: { ...caption } }]; p.current_caption_version_id = 10; return response(p); }
    if (url.endsWith("/captions/10") && options?.method === "PATCH") { p.captions[0].content = json; return response(p); }
    if (url.endsWith("/captions/10/approve")) { p.captions[0].status = "approved"; return response(p); }
    if (url.endsWith("/posters/20") && options?.method === "PATCH") { p.posters[0].content = json; return response(p); }
    if (url.endsWith("/posters/20/approve")) { p.posters[0].status = "approved"; return response(p); }
    if (url.endsWith("/posters/20/export")) { p.posters[0].export_url = "/download.png"; return response(p); }
    return response(p ?? {});
  });
  render(<MemoryRouter initialEntries={[`/experiences/1/studio?stage=${encodeURIComponent(initialStage)}${initialPackages.length ? "&package=1" : ""}`]}><App /></MemoryRouter>);
  return mock;
}

it("saves classified review answers without changing the original story", async () => {
  const mock = setup();
  fireEvent.click(await screen.findByRole("button", { name: "Suggest clarification questions" }));
  fireEvent.change(await screen.findByLabelText("What did you compare?"), { target: { value: "I recall comparing sections" } });
  fireEvent.change(screen.getByLabelText("Claim classification"), { target: { value: "inference" } });
  fireEvent.click(screen.getByRole("button", { name: "Accept answer" }));
  await waitFor(() => expect(mock).toHaveBeenCalledWith("/api/v1/experiences/1/story-reviews/1/questions/0", expect.objectContaining({ method: "PATCH", body: expect.stringContaining('"claim_type":"inference"') })));
  expect(mock.mock.calls.some(([url, options]) => String(url) === "/api/v1/experiences/1" && options?.method === "PATCH")).toBe(false);
});

it("creates independent poster and carousel formats", async () => {
  const mock = setup("Format Selection");
  fireEvent.click(await screen.findByRole("button", { name: "Create poster + caption" }));
  await screen.findByLabelText("Content outline");
  fireEvent.click(screen.getByRole("button", { name: "Format Selection" }));
  fireEvent.click(screen.getByRole("button", { name: "Create carousel + caption" }));
  await waitFor(() => expect(mock).toHaveBeenCalledWith("/api/v1/experiences/1/packages", expect.objectContaining({ body: '{"format":"carousel"}' })));
  await waitFor(() => expect(screen.getByLabelText("Resume package").querySelectorAll("option")).toHaveLength(3));
});

it("generates edits and locks an approved caption", async () => {
  const mock = setup("Caption", [{ id: 1, experience_id: 1, format: "poster", status: "drafting", outline: null, current_caption_version_id: null, current_visual_version_id: null, captions: [], posters: [] }]);
  fireEvent.click(await screen.findByRole("button", { name: "Generate LinkedIn caption" }));
  fireEvent.change(await screen.findByLabelText("Caption body"), { target: { value: "My reviewed account." } });
  fireEvent.click(screen.getByRole("button", { name: "Approve caption" }));
  await waitFor(() => expect(screen.getByLabelText("Caption body")).toBeDisabled());
  expect(mock).toHaveBeenCalledWith("/api/v1/experience-packages/1/captions/10", expect.objectContaining({ method: "PATCH", body: expect.stringContaining("My reviewed account.") }));
  expect(screen.getByRole("button", { name: "Generate new caption version" })).toBeEnabled();
});

it("generates an editable outline and saves it only when requested", async () => {
  const mock = setup("Content Outline", [{ id: 1, experience_id: 1, format: "poster", status: "drafting", outline: "Existing outline", current_caption_version_id: null, current_visual_version_id: null, captions: [], posters: [] }]);
  fireEvent.click(await screen.findByRole("button", { name: "Generate content outline" }));
  await waitFor(() => expect(screen.getByLabelText("Content outline")).toHaveValue("1. My storyboard\n2. Smaller calls\n3. What I learned"));
  expect(mock.mock.calls.some(([url, options]) => String(url).endsWith("/outline") && options?.method === "PATCH")).toBe(false);
  fireEvent.change(screen.getByLabelText("Content outline"), { target: { value: "My edited outline" } });
  fireEvent.click(screen.getByRole("button", { name: "Save outline" }));
  await waitFor(() => expect(mock).toHaveBeenCalledWith("/api/v1/experience-packages/1/outline", expect.objectContaining({ method: "PATCH", body: '{"outline":"My edited outline"}' })));
});

it("saves a poster composition before approval and exports the approved PNG", async () => {
  const mock = setup("Visual Studio", [{ id: 1, experience_id: 1, format: "poster", status: "drafting", outline: null, current_caption_version_id: 10, current_visual_version_id: 20, captions: [{ id: 10, version: 1, content: caption, status: "approved" }], posters: [{ id: 20, version: 1, status: "draft", content: poster, export_url: null }] }]);
  expect(await screen.findByRole("img", { name: "Experience poster preview" })).toHaveAttribute("src", expect.stringContaining("/posters/20/preview"));
  fireEvent.change(screen.getByLabelText("Poster headline"), { target: { value: "MY REVIEWED POSTER" } });
  fireEvent.click(screen.getByRole("button", { name: "Approve poster" }));
  await waitFor(() => expect(screen.getByLabelText("Poster headline")).toBeDisabled());
  expect(mock).toHaveBeenCalledWith("/api/v1/experience-packages/1/posters/20", expect.objectContaining({ method: "PATCH", body: expect.stringContaining("MY REVIEWED POSTER") }));
  fireEvent.click(screen.getByRole("button", { name: "Export PNG" }));
  expect(await screen.findByRole("link", { name: "Download approved PNG" })).toHaveAttribute("href", "/download.png");
});

it("deletes a draft carousel package and keeps approved packages protected", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const mock = setup("Visual Studio", [
    { id: 1, experience_id: 1, format: "carousel", status: "drafting", outline: null, current_caption_version_id: null, current_visual_version_id: null, captions: [], posters: [], carousels: [] },
    { id: 2, experience_id: 1, format: "carousel", status: "approved", outline: null, current_caption_version_id: null, current_visual_version_id: null, captions: [], posters: [], carousels: [] },
  ]);

  fireEvent.click(await screen.findByRole("button", { name: "Delete draft carousel" }));
  await waitFor(() => expect(mock).toHaveBeenCalledWith("/api/v1/experience-packages/1", expect.objectContaining({ method: "DELETE" })));
  expect(await screen.findByRole("heading", { name: "Choose an output" })).toBeInTheDocument();
  const packages = screen.getByLabelText("Resume package");
  expect(packages.querySelectorAll("option")).toHaveLength(2);
  expect(packages.querySelector("option[value='2']")).toHaveTextContent("#2 · carousel · approved");

  fireEvent.change(packages, { target: { value: "2" } });
  expect(await screen.findByRole("button", { name: "Delete draft carousel" })).toBeDisabled();
});
