import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { Series } from "../types/knowledge";
import type {
  AngleSet,
  AngleSuggestion,
  BriefVersion,
  ContentBrief,
  ContentPackage,
  DraftVersion,
} from "../types/content";

const angleFields: Array<keyof AngleSuggestion> = [
  "hook",
  "angle",
  "core_message",
  "story_angle",
  "takeaway",
];

const briefFields: Array<keyof ContentBrief> = [
  "hook",
  "problem",
  "discovery",
  "fix",
  "rule",
  "takeaway",
];
type StudioStep = "angles" | "brief" | "drafts" | "review";

export function ContentStudioPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const seriesItemId = searchParams.get("seriesItem");
  const [series, setSeries] = useState<Series[]>([]);
  const [contentPackage, setContentPackage] = useState<ContentPackage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [activeStep, setActiveStep] = useState<StudioStep>("angles");

  function openStep(step: StudioStep) {
    setActiveStep(step);
  }

  const createPackage = useCallback(async (id: number) => {
    setBusy("Opening package");
    try {
      const result = await apiRequest<ContentPackage>("/content/packages", {
        method: "POST",
        body: JSON.stringify({ series_item_id: id }),
      });
      setContentPackage(result);
      openStep(initialStudioStep(result));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Content package could not be opened.");
    } finally {
      setBusy(null);
    }
  }, []);

  useEffect(() => {
    void apiRequest<Series[]>("/series")
      .then(setSeries)
      .catch((requestError: Error) => setError(requestError.message));
    if (seriesItemId) {
      void createPackage(Number(seriesItemId));
    }
  }, [createPackage, seriesItemId]);

  async function run(label: string, path: string, options?: RequestInit): Promise<ContentPackage | null> {
    if (!contentPackage) return null;
    setBusy(label);
    setError(null);
    try {
      const result = await apiRequest<ContentPackage>(path, options);
      setContentPackage(result);
      return result;
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : `${label} failed.`);
      return null;
    } finally {
      setBusy(null);
    }
  }

  if (!contentPackage) {
    return (
      <section>
        <PageHeader
          eyebrow="M4 · Content Studio"
          title="Choose the lesson. Shape the story."
          description="Open a Season 1 item to move through angles, an approved brief, and platform drafts without losing prior versions."
        />
        <ErrorBanner message={error} />
        <div className="mt-10 max-w-2xl border border-white/10 bg-white/[0.025] p-6">
          <Field label="Season 1 item">
            <select
              aria-label="Season 1 item"
              className={inputClass}
              value={seriesItemId ?? ""}
              onChange={(event) => {
                if (event.target.value) setSearchParams({ seriesItem: event.target.value });
              }}
              disabled={Boolean(busy)}
            >
              <option value="">Select a planned item</option>
              {series.flatMap((record) => record.items.map((item) => (
                <option key={item.id} value={item.id}>
                  #{item.position} · {item.working_title}
                </option>
              )))}
            </select>
          </Field>
          {busy && <p className="mt-4 text-sm text-electric">{busy}…</p>}
          {!series.length && !error && <p className="mt-4 text-sm text-paper/45">Loading the Season 1 plan…</p>}
        </div>
      </section>
    );
  }

  const latestAngle = contentPackage.angle_sets.at(-1) ?? null;
  const latestBrief = contentPackage.brief_versions.at(-1) ?? null;
  const latestLinkedIn = latestDraft(contentPackage, "linkedin");
  const latestX = latestDraft(contentPackage, "x");
  const latestDrafts = Boolean(latestLinkedIn && latestX);
  const approvedAngle = hasApproved(contentPackage.angle_sets);
  const approvedBrief = hasApproved(contentPackage.brief_versions);
  const reviewReady = Boolean(
    latestLinkedIn?.status === "approved" && latestX?.status === "approved",
  );
  const packageIdForActions = contentPackage.id;

  async function approveAngle() {
    const result = await run("Approving angle", `/content/packages/${packageIdForActions}/angles/${latestAngle?.id}/approve`, { method: "POST" });
    if (result) openStep("brief");
  }

  async function approveBrief() {
    const result = await run("Approving brief", `/content/packages/${packageIdForActions}/briefs/${latestBrief?.id}/approve`, { method: "POST" });
    if (result) openStep("drafts");
  }

  async function approveDraft(id: number, platform: "linkedin" | "x") {
    const result = await run("Approving " + platform + " draft", `/content/packages/${packageIdForActions}/drafts/${id}/approve`, { method: "POST" });
    if (result && latestDraft(result, "linkedin")?.status === "approved" && latestDraft(result, "x")?.status === "approved") {
      openStep("review");
    }
  }

  return (
    <section>
      <PageHeader
        eyebrow="M4 · Content Studio"
        title={contentPackage.lesson.title}
        description="Every generation is a new version. Selection, editing, and approval stay explicit so the system never silently replaces work you approved."
      />
      <ErrorBanner message={error} />
      <div className="mt-8 flex flex-wrap items-center gap-3 text-sm text-paper/55">
        <Link to={`/lessons/${contentPackage.lesson.id}`} className="text-electric hover:text-white">← Lesson</Link>
        <span>·</span>
        <span>{contentPackage.series_item ? `Season ${contentPackage.series_item.season} · #${contentPackage.series_item.position}` : "Standalone package"}</span>
        <label className="ml-auto text-xs uppercase tracking-widest text-paper/45">Switch episode<select aria-label="Switch content episode" className={inputClass + " mt-2 block min-w-64"} value={contentPackage.series_item?.id ?? ""} onChange={(event) => event.target.value && setSearchParams({ seriesItem: event.target.value })}>{series.flatMap((record) => record.items.map((item) => <option key={item.id} value={item.id}>{record.name} · #{item.position} · {item.working_title}</option>))}</select></label>
        <span className="ml-auto border border-acid/40 px-3 py-1 text-xs uppercase text-acid">{contentPackage.status}</span>
      </div>

      <div className="mt-8 grid gap-2 overflow-x-auto pb-2 md:grid-cols-4" role="tablist" aria-label="Content workflow steps">
        <WorkflowStep label="Angles" step="angles" active={activeStep} done={approvedAngle} enabled onSelect={openStep} />
        <WorkflowStep label="Brief" step="brief" active={activeStep} done={approvedBrief} enabled={approvedAngle} onSelect={openStep} />
        <WorkflowStep label="Platform drafts" step="drafts" active={activeStep} done={reviewReady} enabled={approvedBrief} onSelect={openStep} />
        <WorkflowStep label="Review" step="review" active={activeStep} done={reviewReady} enabled={reviewReady} onSelect={openStep} />
      </div>
      <p className="mt-3 text-xs text-paper/45">Approve a step to advance automatically. Completed steps remain available for review or a new version.</p>

      <div>{activeStep === "angles" && <section className="mt-8 border border-white/10 bg-white/[0.02] p-6">
        <SectionHeading
          step="01"
          title="Generate exactly three angles"
          description="The strategist sees this lesson, its evidence, the series context, and brand rules."
          action={<ActionButton label={busy === "Generating angles" ? "Generating…" : latestAngle ? "Generate new angles" : "Generate angles"} disabled={Boolean(busy)} onClick={() => run("Generating angles", `/content/packages/${contentPackage.id}/angles/generate`, { method: "POST" })} />}
        />
        {latestAngle ? <AngleSetEditor angleSet={latestAngle} busy={Boolean(busy)} onSave={(value) => run("Saving angle", `/content/packages/${contentPackage.id}/angles/${latestAngle.id}`, { method: "PATCH", body: JSON.stringify(value) })} onApprove={approveAngle} /> : <EmptyState text="No angle set yet. Generate three options to begin." />}
      </section>}

      {activeStep === "brief" && <section className="mt-8 border border-white/10 bg-white/[0.02] p-6">
        <SectionHeading
          step="02"
          title="Build and approve the brief"
          description="A brief can only be generated from an approved angle. Editing a draft is safe; approving it makes that version immutable."
          action={<ActionButton label={busy === "Generating brief" ? "Generating…" : latestBrief ? "Generate new brief" : "Generate brief"} disabled={Boolean(busy) || !approvedAngle} onClick={() => run("Generating brief", `/content/packages/${contentPackage.id}/briefs/generate`, { method: "POST" })} />}
        />
        {latestBrief ? <BriefEditor brief={latestBrief} busy={Boolean(busy)} onSave={(content) => run("Saving brief", `/content/packages/${contentPackage.id}/briefs/${latestBrief.id}`, { method: "PATCH", body: JSON.stringify(content) })} onApprove={approveBrief} /> : <EmptyState text={approvedAngle ? "Generate a brief from the approved angle." : "Approve an angle before generating a brief."} />}
      </section>}

      {activeStep === "drafts" && <section className="mt-8 border border-white/10 bg-white/[0.02] p-6">
        <SectionHeading
          step="03"
          title="Write LinkedIn and X drafts"
          description="The writer receives the approved brief and relevant evidence only. Regeneration creates a new version for each platform."
          action={<ActionButton label={busy === "Generating drafts" ? "Generating…" : latestDrafts ? "Generate new drafts" : "Generate drafts"} disabled={Boolean(busy) || !approvedBrief} onClick={() => run("Generating drafts", `/content/packages/${contentPackage.id}/drafts/generate`, { method: "POST", body: JSON.stringify({ platforms: ["linkedin", "x"] }) })} />}
        />
        <div className="mt-6 grid gap-5 xl:grid-cols-2">
          <DraftEditor platform="linkedin" draft={latestLinkedIn} busy={Boolean(busy)} onSave={(content) => latestLinkedIn && run("Saving LinkedIn draft", `/content/packages/${contentPackage.id}/drafts/${latestLinkedIn.id}`, { method: "PATCH", body: JSON.stringify(content) })} onApprove={() => latestLinkedIn && approveDraft(latestLinkedIn.id, "linkedin")} />
          <DraftEditor platform="x" draft={latestX} busy={Boolean(busy)} onSave={(content) => latestX && run("Saving X draft", `/content/packages/${contentPackage.id}/drafts/${latestX.id}`, { method: "PATCH", body: JSON.stringify(content) })} onApprove={() => latestX && approveDraft(latestX.id, "x")} />
        </div>
      </section>}

      {activeStep === "review" && <section className="mt-8 border border-white/10 bg-white/[0.02] p-5"><div className="flex flex-wrap items-center justify-between gap-4"><div><p className="text-xs uppercase tracking-[0.22em] text-acid">Step 04</p><h2 className="mt-1 font-display text-2xl uppercase">Review the approved copy</h2></div><Link to={`/visual-studio?package=${contentPackage.id}`} className="bg-electric px-4 py-2 text-xs font-bold uppercase text-ink">Open Visual Studio →</Link></div><div className="mt-4 flex flex-wrap gap-2 text-xs font-bold uppercase tracking-wider"><span className="rounded-full border border-acid/40 bg-acid/5 px-3 py-1.5 text-acid">Angle · {approvedAngle ? "approved" : "missing"}</span><span className="rounded-full border border-acid/40 bg-acid/5 px-3 py-1.5 text-acid">Brief · {approvedBrief ? "approved" : "missing"}</span><span className="rounded-full border border-acid/40 bg-acid/5 px-3 py-1.5 text-acid">Platform drafts · {reviewReady ? "approved" : "pending"}</span></div><p className="mt-4 border-t border-white/10 pt-3 text-xs leading-5 text-paper/55"><strong className="text-paper">Approval boundary:</strong> ready means the current brief, LinkedIn draft, and X draft are all approved. Publishing is intentionally outside M4 and remains manual.</p></section>}</div>
    </section>
  );
}

function AngleSetEditor({ angleSet, busy, onSave, onApprove }: { angleSet: AngleSet; busy: boolean; onSave: (value: { selected_index: number; edited_angle: AngleSuggestion }) => void; onApprove: () => void }) {
  const initialIndex = angleSet.selected_index ?? 0;
  const [selectedIndex, setSelectedIndex] = useState(initialIndex);
  const [edited, setEdited] = useState<AngleSuggestion>(angleSet.selected_angle ?? angleSet.angles[initialIndex]);
  useEffect(() => { setSelectedIndex(angleSet.selected_index ?? 0); setEdited(angleSet.selected_angle ?? angleSet.angles[angleSet.selected_index ?? 0]); }, [angleSet.id, angleSet.selected_index, angleSet.selected_angle]);
  const locked = angleSet.status === "approved";
  function choose(index: number) { setSelectedIndex(index); setEdited(angleSet.angles[index]); }
  return (
    <div className="mt-6 grid gap-4 xl:grid-cols-3">
      {angleSet.angles.map((angle, index) => <button type="button" key={`${angle.hook}-${index}`} onClick={() => !locked && choose(index)} className={`text-left border p-4 ${selectedIndex === index ? "border-acid bg-acid/10" : "border-white/10 bg-black/10"} ${locked ? "cursor-default" : "hover:border-electric/60"}`}><span className="text-xs uppercase tracking-widest text-paper/40">Angle {index + 1}</span><h3 className="mt-2 font-display text-xl uppercase">{angle.hook}</h3><p className="mt-2 text-sm leading-6 text-paper/60">{angle.core_message}</p></button>)}
      <div className="xl:col-span-3 border border-white/10 p-5">
        <div className="flex flex-wrap items-center gap-3"><h3 className="font-display text-xl uppercase">Selected angle · v{angleSet.version}</h3><span className={`text-xs uppercase ${locked ? "text-acid" : "text-electric"}`}>{angleSet.status}</span></div>
        <div className="mt-4 grid gap-3 md:grid-cols-2">{angleFields.map((field) => <Field key={field} label={field.replaceAll("_", " ")}><textarea className={`${inputClass} min-h-20`} value={edited[field]} onChange={(event) => setEdited({ ...edited, [field]: event.target.value })} disabled={locked} /></Field>)}</div>
        {!locked && <div className="mt-4 flex flex-wrap gap-3"><ActionButton label="Save selection" disabled={busy} onClick={() => onSave({ selected_index: selectedIndex, edited_angle: edited })} /><button type="button" onClick={onApprove} disabled={busy || angleSet.selected_index === null} className="border border-electric/60 px-4 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40">Approve angle</button></div>}
        {locked && <p className="mt-4 text-sm text-paper/45">Approved angles are immutable. Generate a new set to explore another direction.</p>}
      </div>
    </div>
  );
}

function BriefEditor({ brief, busy, onSave, onApprove }: { brief: BriefVersion; busy: boolean; onSave: (content: ContentBrief) => void; onApprove: () => void }) {
  const [content, setContent] = useState(brief.content);
  useEffect(() => setContent(brief.content), [brief.id]);
  const locked = brief.status === "approved";
  return <div className="mt-6 border border-white/10 p-5"><div className="flex flex-wrap items-center gap-3"><h3 className="font-display text-xl uppercase">Brief · v{brief.version}</h3><span className={`text-xs uppercase ${locked ? "text-acid" : "text-electric"}`}>{brief.status}</span></div><div className="mt-4 grid gap-3 md:grid-cols-2">{briefFields.map((field) => <Field key={field} label={field}><textarea className={`${inputClass} min-h-24`} value={content[field]} onChange={(event) => setContent({ ...content, [field]: event.target.value })} disabled={locked} /></Field>)}</div>{!locked ? <div className="mt-4 flex flex-wrap gap-3"><ActionButton label="Save brief" disabled={busy} onClick={() => onSave(content)} /><button type="button" onClick={onApprove} disabled={busy} className="border border-electric/60 px-4 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40">Approve brief</button></div> : <p className="mt-4 text-sm text-paper/45">Approved brief preserved as v{brief.version}. Generate another version if the direction changes.</p>}</div>;
}

function DraftEditor({ platform, draft, busy, onSave, onApprove }: { platform: "linkedin" | "x"; draft: DraftVersion | null; busy: boolean; onSave: (content: { title: string | null; body: string }) => void; onApprove: () => void }) {
  const [title, setTitle] = useState(draft?.content.title ?? "");
  const [body, setBody] = useState(draft?.content.body ?? "");
  useEffect(() => { setTitle(draft?.content.title ?? ""); setBody(draft?.content.body ?? ""); }, [draft?.id]);
  if (!draft) return <EmptyState text={`Approve the brief to generate the ${platform === "x" ? "X" : "LinkedIn"} draft.`} />;
  const locked = draft.status === "approved";
  return <div className="border border-white/10 p-5"><div className="flex flex-wrap items-center gap-3"><h3 className="font-display text-xl uppercase">{platform === "x" ? "X" : "LinkedIn"} · v{draft.version}</h3><span className={`text-xs uppercase ${locked ? "text-acid" : "text-electric"}`}>{draft.status}</span></div>{platform === "linkedin" && <Field label="Title"><input className={inputClass} value={title} onChange={(event) => setTitle(event.target.value)} disabled={locked} /></Field>}<Field label="Body"><textarea className={`${inputClass} mt-4 min-h-64`} value={body} onChange={(event) => setBody(event.target.value)} disabled={locked} /></Field>{!locked ? <div className="mt-4 flex flex-wrap gap-3"><ActionButton label="Save draft" disabled={busy} onClick={() => onSave({ title: title || null, body })} /><button type="button" onClick={onApprove} disabled={busy} className="border border-electric/60 px-4 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40">Approve draft</button></div> : <p className="mt-4 text-sm text-paper/45">Approved draft preserved as v{draft.version}. Generate a new version to revise it.</p>}</div>;
}

function latestDraft(contentPackage: ContentPackage, platform: "linkedin" | "x"): DraftVersion | null {
  return contentPackage.draft_versions.filter((draft) => draft.platform === platform).at(-1) ?? null;
}

function hasApproved(values: Array<{ status: string }>): boolean {
  return values.some((value) => value.status === "approved");
}

function SectionHeading({ step, title, description, action }: { step: string; title: string; description: string; action: ReactNode }) {
  return <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between"><div><p className="text-xs uppercase tracking-[0.22em] text-acid">Step {step}</p><h2 className="mt-2 font-display text-2xl uppercase">{title}</h2><p className="mt-2 max-w-2xl text-sm leading-6 text-paper/55">{description}</p></div>{action}</div>;
}

function WorkflowStep({ label, step, active, done, enabled, onSelect }: { label: string; step: StudioStep; active: StudioStep; done: boolean; enabled: boolean; onSelect: (step: StudioStep) => void }) {
  const status = done ? "Approved" : enabled ? "Open" : "Locked";
  return <button type="button" role="tab" aria-selected={active === step} aria-label={label + " · " + status} disabled={!enabled} onClick={() => onSelect(step)} className={`flex min-w-[130px] items-center gap-2 border px-3 py-2 text-left text-xs font-bold uppercase tracking-wider transition disabled:cursor-not-allowed disabled:opacity-35 ${active === step ? "border-electric bg-electric/10 text-paper" : done ? "border-acid/45 bg-acid/[0.035] text-paper/75 hover:border-acid/70" : "border-white/10 text-paper/50 hover:border-white/25"}`}><span className={`h-2 w-2 shrink-0 rounded-full ${done ? "bg-acid" : active === step ? "bg-electric" : "bg-white/20"}`} /><span className="truncate">{label}</span></button>;
}

function initialStudioStep(contentPackage: ContentPackage): StudioStep {
  if (latestDraft(contentPackage, "linkedin")?.status === "approved" && latestDraft(contentPackage, "x")?.status === "approved") return "review";
  if (hasApproved(contentPackage.brief_versions)) return "drafts";
  if (hasApproved(contentPackage.angle_sets)) return "brief";
  return "angles";
}

function ActionButton({ label, disabled, onClick }: { label: string; disabled: boolean; onClick: () => void }) {
  return <button type="button" onClick={onClick} disabled={disabled} className="bg-acid px-4 py-2 text-xs font-bold uppercase text-white disabled:opacity-40">{label}</button>;
}

function EmptyState({ text }: { text: string }) {
  return <p className="mt-6 border border-dashed border-white/10 p-6 text-sm text-paper/45">{text}</p>;
}
