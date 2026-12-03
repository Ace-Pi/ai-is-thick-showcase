import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("application shell", () => {
  it("renders the M4 content studio workflow", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify([]), { status: 200 }));
    render(
      <MemoryRouter initialEntries={["/content-studio"]}>
        <App />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: "Choose the lesson. Shape the story." })).toBeInTheDocument();
    expect(await screen.findByLabelText("Season 1 item")).toBeInTheDocument();
  });

  it("surfaces settings API failures", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("connection refused"));
    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <App />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("connection refused");
  });

  it("renders the M5 robot asset library and approval control", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, options) => {
      const url = String(input);
      if (url.includes("/assets/1/approve")) {
        return new Response(JSON.stringify({ id: 1, key: "robot-front", name: "Robot · front", type: "robot", category: "core", file_path: null, tags: ["front"], approved: true, metadata_json: {}, created_at: "2026-09-09", updated_at: "2026-09-09" }), { status: 200 });
      }
      if (url.includes("/assets")) {
        return new Response(JSON.stringify([{ id: 1, key: "robot-front", name: "Robot · front", type: "robot", category: "core", file_path: null, tags: ["front"], approved: false, metadata_json: {}, created_at: "2026-09-09", updated_at: "2026-09-09" }]), { status: 200 });
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });
    render(<MemoryRouter initialEntries={["/assets"]}><App /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Keep the robot reusable." })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve asset" }));
    expect(await screen.findByText("approved")).toBeInTheDocument();
  });

  it("renders seeded lessons from the Knowledge API", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("lesson-candidates")) return new Response(JSON.stringify([]), { status: 200 });
      if (url.includes("sources")) return new Response(JSON.stringify([]), { status: 200 });
      return new Response(JSON.stringify({
        total: 1,
        items: [{
          id: 1, key: "give-it-tools", title: "Give it tools", summary: "Bounded capabilities matter.", category: "tools", project: "Demo Studio", status: "unused", content_potential: "high", trying_to_do: null, what_went_wrong: null, what_tried: null, what_fixed_it: null, why_fix_worked: null, what_learned: null, where_used: null, tags: [], evidence_strength: null, used_count: 0, created_at: "2026-09-09", updated_at: "2026-09-09",
        }],
      }), { status: 200 });
    });
    render(<MemoryRouter initialEntries={["/lessons"]}><App /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Give it tools" })).toBeInTheDocument();
    expect(screen.getByText("1 lessons")).toBeInTheDocument();
  });

  it("renders the ordered series planner", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify([{
      id: 1,
      name: "AI Is Thick",
      description: "Season plan",
      season: 1,
      status: "planned",
      items: [
        { id: 10, position: 1, working_title: "Give it tools", status: "planned", lesson: { id: 1, key: "give-it-tools", title: "Give it tools", category: "tools", project: "Demo Studio" } },
        { id: 11, position: 2, working_title: "Stop giving it your whole application", status: "planned", lesson: { id: 2, key: "not-whole-app", title: "Stop giving it your whole application", category: "architecture", project: "Demo Studio" } },
      ],
    }]), { status: 200 }));
    render(<MemoryRouter initialEntries={["/series"]}><App /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "AI Is Thick" })).toBeInTheDocument();
    expect(screen.getByLabelText("Move Give it tools up")).toBeDisabled();
    expect(screen.getByLabelText("Move Stop giving it your whole application up")).toBeEnabled();
  });

  it("edits an AI task profile without exposing credentials", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, options) => {
      const url = String(input);
      if (url.includes("/ai/profiles/writer") && options?.method === "PUT") {
        return new Response(JSON.stringify({ task_type: "writer", ...JSON.parse(String(options.body)), updated_at: "2026-09-09" }), { status: 200 });
      }
      if (url.includes("/ai/providers")) {
        return new Response(JSON.stringify([
          { name: "ollama", configured: true, healthy: true, detail: "Ollama is reachable.", models: ["qwen3.5:9b", "qwen3.8:27b"] },
          { name: "openai", configured: false, healthy: false, detail: "Not configured.", models: [] },
          { name: "anthropic", configured: false, healthy: false, detail: "Not configured.", models: [] },
        ]), { status: 200 });
      }
      if (url.includes("/ai/profiles")) {
        return new Response(JSON.stringify([{ task_type: "writer", provider: "ollama", model: "qwen3.5:9b", temperature: 0.8, token_limit: 3000, timeout_seconds: 90, max_retries: 1, updated_at: "2026-09-09" }]), { status: 200 });
      }
      return new Response(JSON.stringify({ brand: null, storage: { data_path: "/data", export_path: "/exports" } }), { status: 200 });
    });
    render(<MemoryRouter initialEntries={["/settings"]}><App /></MemoryRouter>);
    const model = await screen.findByLabelText("writer model");
    expect(model).toHaveRole("combobox");
    expect(screen.queryByRole("option", { name: "OpenAI-compatible" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Anthropic" })).not.toBeInTheDocument();
    fireEvent.change(model, { target: { value: "qwen3.8:27b" } });
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByRole("status")).toHaveTextContent("writer profile saved");
    const requestBodies = fetchMock.mock.calls.map((call) => String(call[1]?.body ?? ""));
    expect(requestBodies.join(" ")).not.toContain("api_key");
    expect(requestBodies.join(" ")).toContain("qwen3.8:27b");
  });

  it("offers configured API providers and selects their discovered models", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/ai/providers")) {
        return new Response(JSON.stringify([
          { name: "ollama", configured: true, healthy: true, detail: "Ready.", models: ["qwen3.5:9b"] },
          { name: "openai", configured: true, healthy: true, detail: "Ready.", models: ["gpt-test"] },
          { name: "anthropic", configured: true, healthy: true, detail: "Ready.", models: ["claude-test"] },
        ]), { status: 200 });
      }
      if (url.includes("/ai/profiles")) {
        return new Response(JSON.stringify([{ task_type: "writer", provider: "ollama", model: "qwen3.5:9b", temperature: 0.8, token_limit: 3000, timeout_seconds: 90, max_retries: 1, updated_at: "2026-09-09" }]), { status: 200 });
      }
      return new Response(JSON.stringify({ brand: null, storage: { data_path: "/data", export_path: "/exports" } }), { status: 200 });
    });

    render(<MemoryRouter initialEntries={["/settings"]}><App /></MemoryRouter>);
    const provider = await screen.findByLabelText("writer provider");
    expect(screen.getByRole("option", { name: "OpenAI-compatible" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Anthropic" })).toBeInTheDocument();
    fireEvent.change(provider, { target: { value: "anthropic" } });
    expect(screen.getByLabelText("writer model")).toHaveValue("claude-test");
  });
});
