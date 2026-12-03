import { AnnotationControls } from "../components/AnnotationControls";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { apiRequest } from "../api/client";
import { Field, ErrorBanner, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import { CarouselEditor, CarouselExports } from "../components/CarouselEditor";
import type { ExperienceDetail } from "../types/experience";
import type { Asset, PosterTemplate, RobotComposition } from "../types/visual";
import type { CaptionContent, ClaimType, ExperiencePackage, PosterContent, StoryReview } from "../types/experienceContent";

const stages = ["Story Review", "Format Selection", "Content Outline", "Caption", "Visual Studio", "Package Review"] as const;
type Stage = typeof stages[number];
const button = "border border-electric/60 px-4 py-2 text-sm text-electric disabled:opacity-40";

export function ExperienceStudioPage() {
  const { experienceId } = useParams();
  const [params, setParams] = useSearchParams();
  const [experience, setExperience] = useState<ExperienceDetail | null>(null);
  const [packages, setPackages] = useState<ExperiencePackage[]>([]);
  const [reviews, setReviews] = useState<StoryReview[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [templates, setTemplates] = useState<PosterTemplate[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [stage, setStage] = useState<Stage>(() => stages.includes(params.get("stage") as Stage) ? params.get("stage") as Stage : "Story Review");
  function chooseStage(next: Stage) {
    setStage(next);
    setParams(current => { const copy = new URLSearchParams(current); copy.set("stage", next); return copy; });
  }
  const packageId = Number(params.get("package"));
  const selected = packages.find(x => x.id === packageId);
  const load = useCallback(async () => {
    const [e, p, r, a, t] = await Promise.all([
      apiRequest<ExperienceDetail>(`/experiences/${experienceId}`), apiRequest<ExperiencePackage[]>(`/experiences/${experienceId}/packages`),
      apiRequest<StoryReview[]>(`/experiences/${experienceId}/story-reviews`), apiRequest<Asset[]>("/assets?type=robot&approved=true"), apiRequest<PosterTemplate[]>("/poster-templates"),
    ]);
    setExperience(e); setPackages(p); setReviews(r); setAssets(a); setTemplates(t);
  }, [experienceId]);
  useEffect(() => { void load().catch(e => setError(e.message)); }, [load]);
  async function act(path: string, method = "POST", body?: unknown) {
    setBusy(true); setError(null); setMessage("");
    try {
      const result = await apiRequest<ExperiencePackage>(path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
      await load(); setMessage("Progress saved."); return result;
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save progress."); return null; }
    finally { setBusy(false); }
  }
  async function create(format: "poster" | "carousel") {
    const p = await act(`/experiences/${experienceId}/packages`, "POST", { format });
    if (p) { setParams({ package: String(p.id), stage: "Content Outline" }); setStage("Content Outline"); }
  }
  async function deleteDraftCarouselPackage() {
    if (!selected || selected.format !== "carousel" || selected.status !== "drafting") return;
    const confirmed = window.confirm(`Permanently delete draft carousel package #${selected.id}, including its captions, slides and exports? This cannot be undone.`);
    if (!confirmed) return;
    setBusy(true); setError(null); setMessage("");
    try {
      await apiRequest<void>(`/experience-packages/${selected.id}`, { method: "DELETE" });
      setParams({ stage: "Format Selection" });
      setStage("Format Selection");
      await load();
      setMessage("Draft carousel package deleted.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete the draft carousel package.");
    } finally {
      setBusy(false);
    }
  }
  async function generateOutline() {
    if (!selected) return null;
    setBusy(true); setError(null); setMessage("");
    try {
      const result = await apiRequest<{ outline: string }>(`/experience-packages/${selected.id}/outline/generate`, { method: "POST" });
      setMessage("Outline generated. Review, edit and save it before generating your caption.");
      return result.outline;
    } catch (e) { setError(e instanceof Error ? e.message : "Could not generate the outline."); return null; }
    finally { setBusy(false); }
  }
  if (!experience) return <section><PageHeader eyebrow="M7 · Experience Studio" title="Experience Studio" description="Loading your story…" /><ErrorBanner message={error} /></section>;
  return <section>
    <Link className="text-electric text-sm" to={`/experiences/${experienceId}`}>← Experience and evidence</Link>
    <PageHeader eyebrow="M7 · Experience Studio" title={experience.title} description="Review the account, shape the caption and approve the visual." />
    <ErrorBanner message={error} />{message && <p role="status" className="mt-4 text-electric">{message}</p>}
    <div className="mt-6 flex flex-wrap items-center gap-3"><label htmlFor="package-choice" className="text-xs uppercase">Resume package</label><select id="package-choice" className={inputClass} value={selected?.id ?? ""} onChange={e => setParams({ package: e.target.value, stage })}><option value="">Choose a package</option>{packages.map(x => <option key={x.id} value={x.id}>#{x.id} · {x.format} · {x.status}</option>)}</select>{selected?.format === "carousel" && <button type="button" className="border border-red-400/50 px-3 py-2 text-sm text-red-200 disabled:opacity-40" disabled={busy || selected.status !== "drafting"} onClick={() => void deleteDraftCarouselPackage()}>Delete draft carousel</button>}</div>
    <nav aria-label="Experience Studio stages" className="mt-6 flex flex-wrap gap-2">{stages.map(x => <button key={x} onClick={() => chooseStage(x)} aria-current={stage === x ? "step" : undefined} className={`px-3 py-2 text-sm ${stage === x ? "bg-acid text-white" : "border border-white/20 text-paper/60"}`}>{x}</button>)}</nav>
    <fieldset disabled={busy} className="mt-6">
      {stage === "Story Review" && <section className="space-y-4"><p className="text-paper/60">Answer only the questions that help you. Answers are classified notes; edit the original account from Experience Detail when needed.</p><div className="border border-white/10 p-4"><h2 className="font-display text-xl">Your account</h2><p className="mt-2 whitespace-pre-wrap">{experience.summary}</p>{experience.evidence.map(e => <p key={e.id} className="mt-2 text-sm text-paper/60">Evidence: {e.title} · {e.reference}</p>)}</div><button className={button} onClick={() => void act(`/experiences/${experienceId}/story-reviews`)}>Suggest clarification questions</button>{reviews.map(r => <div key={r.id} className="space-y-3">{r.questions.map((q, index) => <ReviewQuestion key={`${r.id}-${index}-${q.status}`} question={q} onSave={(body) => act(`/experiences/${experienceId}/story-reviews/${r.id}/questions/${index}`, "PATCH", body)} />)}</div>)}<button className={button} onClick={() => chooseStage("Format Selection")}>Continue to format</button></section>}
      {stage === "Format Selection" && <section><h2 className="font-display text-2xl uppercase">Choose an output</h2><p className="mt-3 text-paper/60">Create independent packages in either format. Carousels support 4–8 editable slides and LinkedIn PDF export.</p><div className="mt-5 flex flex-wrap gap-4"><button className={button} onClick={() => void create("poster")}>Create poster + caption</button><button className={button} onClick={() => void create("carousel")}>Create carousel + caption</button></div></section>}
      {!selected && !["Story Review", "Format Selection"].includes(stage) && <p>Choose a saved package above or create one in Format Selection.</p>}
      {selected && stage === "Content Outline" && <><OutlineEditor key={selected.id} item={selected} generate={generateOutline} save={(outline) => act(`/experience-packages/${selected.id}/outline`, "PATCH", { outline })} />{selected.format === "carousel" && <CarouselEditor key={`${selected.id}-${selected.current_visual_version_id}`} item={selected} assets={assets} templates={templates} onChange={load} outlineOnly />}</>}
      {selected && stage === "Caption" && <CaptionEditor key={`${selected.id}-${selected.current_caption_version_id}`} item={selected} act={act} />}
      {selected && stage === "Visual Studio" && (selected.format === "carousel" ? <CarouselEditor key={`${selected.id}-${selected.current_visual_version_id}`} item={selected} assets={assets} templates={templates} onChange={load} /> : <PosterEditor key={`${selected.id}-${selected.current_visual_version_id}`} item={selected} assets={assets} templates={templates} act={act} />)}
      {selected && stage === "Package Review" && <PackageReview key={selected.id} selected={selected} act={act} />}
    </fieldset>
  </section>;
}

function ReviewQuestion({ question, onSave }: { question: StoryReview["questions"][number]; onSave: (body: unknown) => Promise<unknown> }) {
  const [answer, setAnswer] = useState(question.answer ?? "");
  const [claim, setClaim] = useState<ClaimType>(question.answer ? question.claim_type : "user_recollection");
  return <div className="border border-white/10 p-4"><p>{question.question}</p><p className="mt-1 text-xs text-electric">{question.field.replaceAll("_", " ")} · {question.status}</p><textarea aria-label={question.question} className={`${inputClass} mt-3`} value={answer} onChange={e => setAnswer(e.target.value)} /><select aria-label="Claim classification" className={`${inputClass} mt-2`} value={claim} onChange={e => setClaim(e.target.value as ClaimType)}>{["documented_fact", "user_recollection", "inference", "unverified_outcome"].map(x => <option key={x} value={x}>{x === "auto" ? "Creative illustration (default)" : `Legacy ${x.replaceAll("_", " ")}`}</option>)}</select><div className="mt-3 flex gap-3"><button disabled={!answer.trim()} className={button} onClick={() => void onSave({ status: "answered", answer, claim_type: claim })}>Accept answer</button><button className={button} onClick={() => void onSave({ status: "skipped", claim_type: claim })}>Skip</button><button className={button} onClick={() => void onSave({ status: "later", answer, claim_type: claim })}>Save for later</button></div></div>;
}

function OutlineEditor({ item, save, generate }: { item: ExperiencePackage; save: (text: string) => Promise<unknown>; generate: () => Promise<string | null> }) {
  const [outline, setOutline] = useState(item.outline ?? "");
  return <section><button className={`${button} mb-4`} onClick={async () => { const result = await generate(); if (result !== null) setOutline(result); }}>Generate content outline</button><Field label="Content outline"><textarea aria-label="Content outline" className={`${inputClass} min-h-48`} value={outline} onChange={e => setOutline(e.target.value)} placeholder="What happened, what changed, what you learned…" /></Field><button className={`${button} mt-4`} onClick={() => void save(outline)}>Save outline</button></section>;
}

type Act = (path: string, method?: string, body?: unknown) => Promise<ExperiencePackage | null>;

function PackageReview({ selected, act }: { selected: ExperiencePackage; act: Act }) {
  const publication = selected.publications?.find((item) => item.platform === "linkedin");
  const [url, setUrl] = useState(publication?.url ?? "");
  const poster = selected.posters.find((item) => item.id === selected.current_visual_version_id);
  const carousel = selected.carousels?.find((item) => item.id === selected.current_visual_version_id);
  const caption = selected.captions.find((item) => item.id === selected.current_caption_version_id);
  useEffect(() => { setUrl(publication?.url ?? ""); }, [publication?.url]);

  return <section className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="font-display text-2xl uppercase">Review package #{selected.id}</h2>
      <span className="border border-electric/40 px-3 py-1 text-sm uppercase text-electric">{selected.format} · {selected.status}</span>
    </div>
    <p className="whitespace-pre-wrap">{caption?.content.body ?? "Caption not generated."}</p>
    {poster?.export_url && <div><img className="max-h-[600px]" alt="Exported experience poster" src={poster.export_url} /><a className="mt-2 inline-block text-electric" href={poster.export_url}>Download exported poster ↗</a></div>}
    {selected.format === "carousel" && carousel && <CarouselExports version={carousel} />}

    <section className="space-y-3 border border-white/10 p-5">
      <h3 className="font-display text-xl uppercase">Package readiness</h3>
      <p className="text-sm text-paper/60">Approve the package, then mark it Ready to add it to the shared Content Planner. This checks the approved caption, visual and matching export.</p>
      <div className="flex flex-wrap gap-3">
        <button className={button} disabled={selected.status !== "drafting"} onClick={() => void act(`/experience-packages/${selected.id}/approve`)}>Approve Experience package</button>
        <button className={button} disabled={selected.status !== "approved"} onClick={() => void act(`/experience-packages/${selected.id}/ready`, "POST")}>Mark Ready for planning</button>
      </div>
      {selected.status === "ready" && <p className="text-sm text-mint">Ready to schedule in <Link className="underline underline-offset-4" to="/content-planner">Content Planner</Link>.</p>}
      {selected.status === "published" && <p className="text-sm text-mint">Published and recorded in Content Planner history.</p>}
    </section>

    <section className="space-y-3 border border-white/10 p-5">
      <h3 className="font-display text-xl uppercase">Manual publication</h3>
      <p className="text-sm text-paper/60">After publishing the post yourself, record its LinkedIn URL here. The app does not publish automatically.</p>
      {publication && <a className="block break-all text-sm text-electric underline underline-offset-4" href={publication.url} target="_blank" rel="noreferrer">{publication.url}</a>}
      <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
        <input aria-label="LinkedIn publication URL" type="url" className={inputClass} value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://www.linkedin.com/posts/…" disabled={!['ready', 'published'].includes(selected.status)} />
        <button className={button} disabled={!['ready', 'published'].includes(selected.status) || !url.trim()} onClick={() => void act(`/experience-packages/${selected.id}/publications`, "POST", { platform: "linkedin", url })}>Save publication URL</button>
      </div>
      <button className={button} disabled={selected.status !== "ready" || !selected.publications?.length} onClick={() => void act(`/experience-packages/${selected.id}/publish`, "POST")}>Mark Published</button>
    </section>
  </section>;
}

function CaptionEditor({ item, act }: { item: ExperiencePackage; act: Act }) {
  const [versionId, setVersionId] = useState(item.current_caption_version_id);
  const version = item.captions.find(x => x.id === versionId);
  const [draft, setDraft] = useState<CaptionContent | null>(version?.content ?? null);
  function select(id: number) { setVersionId(id); setDraft(item.captions.find(x => x.id === id)?.content ?? null); }
  const locked = version?.status === "approved";
  return <section className="space-y-4"><div className="flex flex-wrap gap-3"><button className={button} onClick={() => void act(`/experience-packages/${item.id}/captions/generate`)}>{version ? "Generate new caption version" : "Generate LinkedIn caption"}</button>{item.captions.length > 0 && <select aria-label="Caption version" className={inputClass} value={versionId ?? ""} onChange={e => select(Number(e.target.value))}>{item.captions.map(x => <option key={x.id} value={x.id}>Caption v{x.version} · {x.status}</option>)}</select>}</div>{draft && version && <><div className="grid gap-4 md:grid-cols-2">{(Object.keys(draft) as (keyof CaptionContent)[]).map(k => <Field key={k} label={k.replaceAll("_", " ")}><textarea aria-label={`Caption ${k}`} disabled={locked} className={`${inputClass} ${k === "body" ? "min-h-64" : "min-h-24"}`} value={draft[k]} onChange={e => setDraft({ ...draft, [k]: e.target.value })} /></Field>)}</div><p className="text-xs text-paper/60">{draft.body.length}/3000 characters · {version.status}. Check personal claims against your evidence before approving.</p><div className="flex gap-3"><button disabled={locked} className={button} onClick={() => void act(`/experience-packages/${item.id}/captions/${version.id}`, "PATCH", draft)}>Save caption</button><button disabled={locked || version.id !== item.current_caption_version_id} className={button} onClick={async () => { if (await act(`/experience-packages/${item.id}/captions/${version.id}`, "PATCH", draft)) await act(`/experience-packages/${item.id}/captions/${version.id}/approve`); }}>Approve caption</button></div></>}</section>;
}

function PosterEditor({ item, assets, templates, act }: { item: ExperiencePackage; assets: Asset[]; templates: PosterTemplate[]; act: Act }) {
  const [versionId, setVersionId] = useState(item.current_visual_version_id);
  const version = item.posters.find(x => x.id === versionId);
  const [draft, setDraft] = useState<PosterContent | null>(version?.content ?? null);
  const [revision, setRevision] = useState(0);
  const [motifPrompt, setMotifPrompt] = useState(version?.content.motif_prompt ?? "");
  const [motifKind, setMotifKind] = useState("auto");
  const [motifCorrection, setMotifCorrection] = useState("");
  const locked = version?.status === "approved";
  const base = `/experience-packages/${item.id}/posters`;
  function select(id: number) { setVersionId(id); setDraft(item.posters.find(x => x.id === id)?.content ?? null); }
  const defaults: RobotComposition = { mode: "none", target: "none", side: "center", flip: false, scale: 1, rotation: 0, offset_x: 0, offset_y: 0 };
  const composition = draft?.robot_composition ?? defaults;
  async function save() { const result = await act(`${base}/${version!.id}`, "PATCH", draft); if (result) setRevision(x => x + 1); return result; }
  async function generateMotif() {
    if (!version || !await save()) return;
    const result = await act(`${base}/${version.id}/motif/generate`, "POST", { prompt: motifPrompt || null, kind: motifKind, correction: motifCorrection || null });
    if (result) { setDraft(result.posters.find(x => x.id === version.id)!.content); setRevision(x => x + 1); }
  }
  return <section className="space-y-4"><div className="flex flex-wrap gap-3"><button className={button} onClick={() => void act(`${base}/generate`)}>{version ? "Generate new poster version" : "Generate experience poster"}</button>{item.posters.length > 0 && <select aria-label="Poster version" className={inputClass} value={versionId ?? ""} onChange={e => select(Number(e.target.value))}>{item.posters.map(x => <option key={x.id} value={x.id}>Poster v{x.version} · {x.status}</option>)}</select>}</div>{version && draft && <>{!locked && <div className="space-y-3 border border-white/10 p-4"><Field label="Motif direction"><textarea aria-label="Experience motif direction" className={inputClass} value={motifPrompt} onChange={e => setMotifPrompt(e.target.value)} /></Field><input aria-label="Experience motif correction" className={inputClass} placeholder="Optional correction, e.g. make the maze more recognisable" value={motifCorrection} onChange={e => setMotifCorrection(e.target.value)} /><select aria-label="Experience motif format" className={inputClass} value={motifKind} onChange={e => setMotifKind(e.target.value)}>{["auto", "creative_svg", "agent_flow", "context_boundary", "verification_loop", "tool_stack", "before_after"].map(x => <option key={x} value={x}>{x === "auto" ? "Detailed local illustration (default)" : x === "creative_svg" ? "Editable vector illustration" : `Legacy ${x.replaceAll("_", " ")}`}</option>)}</select><button className={button} onClick={() => void generateMotif()}>Generate experience motif</button></div>}<div className="grid gap-6 xl:grid-cols-2"><div className="space-y-4">{(["headline", "subheadline", "metaphor", "footer"] as const).map(k => <Field key={k} label={k}><textarea aria-label={`Poster ${k}`} disabled={locked} className={inputClass} value={draft[k] ?? ""} onChange={e => setDraft({ ...draft, [k]: e.target.value })} /></Field>)}{[0, 1].map(i => <div key={i}><Field label={`Annotation ${i + 1}`}><input disabled={locked} aria-label={`Annotation ${i + 1}`} className={inputClass} value={draft.annotations[i] ?? ""} onChange={e => { const next = [...draft.annotations]; next[i] = e.target.value; setDraft({ ...draft, annotations: next }); }} /></Field><AnnotationControls index={i} value={draft.annotation_layouts?.[i]} disabled={locked} onChange={layout => { const annotation_layouts = [...(draft.annotation_layouts ?? [])]; while (annotation_layouts.length <= i) annotation_layouts.push(null); annotation_layouts[i] = layout; setDraft({ ...draft, annotation_layouts }); }} /></div>)}<Field label="Robot"><select aria-label="Experience robot" disabled={locked} className={inputClass} value={draft.robot_asset_id} onChange={e => setDraft({ ...draft, robot_asset_id: Number(e.target.value) })}>{assets.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field><div className="grid grid-cols-3 gap-2">{assets.map(x => <button key={x.id} disabled={locked} aria-label={`Choose ${x.name}`} className={`border p-2 text-xs ${x.id === draft.robot_asset_id ? "border-electric" : "border-white/10"}`} onClick={() => setDraft({ ...draft, robot_asset_id: x.id })}>{x.file_path && <img alt={x.name} className="h-24 w-full object-contain" src={`/api/v1/assets/${x.id}/image`} />}{x.name}</button>)}</div><Field label="Template"><select aria-label="Experience template" disabled={locked} className={inputClass} value={draft.template_id} onChange={e => setDraft({ ...draft, template_id: Number(e.target.value) })}>{templates.filter(x => x.active).map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field><details><summary className="cursor-pointer text-electric">Robot composition</summary><div className="mt-3 grid grid-cols-2 gap-3">{(["mode", "side"] as const).map(k => <Field key={k} label={k}><select disabled={locked} aria-label={`Robot ${k}`} className={inputClass} value={composition[k]} onChange={e => setDraft({ ...draft, robot_composition: { ...composition, [k]: e.target.value } })}>{(k === "mode" ? ["none", "anchor", "present", "react", "celebrate", "point"] : ["left", "right", "center"]).map(x => <option key={x}>{x}</option>)}</select></Field>)}<Field label="Target"><input disabled={locked} aria-label="Robot target" className={inputClass} value={composition.target} onChange={e => setDraft({ ...draft, robot_composition: { ...composition, target: e.target.value } })} /></Field>{(["scale", "rotation", "offset_x", "offset_y"] as const).map(k => <Field key={k} label={k.replaceAll("_", " ")}><input disabled={locked} aria-label={`Robot ${k}`} type="number" step={k === "scale" ? 0.05 : 1} className={inputClass} value={composition[k]} onChange={e => setDraft({ ...draft, robot_composition: { ...composition, [k]: Number(e.target.value) } })} /></Field>)}<label><input disabled={locked} type="checkbox" checked={composition.flip} onChange={e => setDraft({ ...draft, robot_composition: { ...composition, flip: e.target.checked } })} /> Flip robot</label></div></details>{draft.motif?.generation_id && <div className="border border-electric/25 p-3 text-xs text-paper/70">Custom illustration · Review: {draft.motif.review_status?.replaceAll("_", " ") ?? "unavailable"}{draft.motif.recovery_note && <p className="mt-2 text-amber-300">{draft.motif.recovery_note}</p>}<div className="mt-2 flex gap-3"><a className="text-electric underline" target="_blank" rel="noreferrer" href={`/api/v1${base}/${version.id}/motif/generations/${draft.motif.generation_id}`}>Brief, source and review</a><a className="text-electric underline" href={`/api/v1${base}/${version.id}/motif/generations/${draft.motif.generation_id}/download`}>Download complete record</a></div></div>}{draft.motif && draft.motif.kind !== "creative_svg" && draft.motif.kind !== "creative_image" && <details><summary className="cursor-pointer text-electric">Motif labels</summary><input disabled={locked} aria-label="Motif title" className={`${inputClass} mt-3`} value={draft.motif.title} onChange={e => setDraft({ ...draft, motif: { ...draft.motif!, title: e.target.value } })} />{draft.motif.nodes.map((node, index) => <input key={node.id} disabled={locked} aria-label={`Motif node ${index + 1}`} className={`${inputClass} mt-2`} value={node.label} onChange={e => { const nodes = [...draft.motif!.nodes]; nodes[index] = { ...node, label: e.target.value }; setDraft({ ...draft, motif: { ...draft.motif!, nodes } }); }} />)}</details>}<div className="flex flex-wrap gap-3"><button disabled={locked} className={button} onClick={() => void save()}>Save and preview</button><button disabled={locked || version.id !== item.current_visual_version_id} className={button} onClick={async () => { if (await save()) await act(`${base}/${version.id}/approve`); }}>Approve poster</button><button disabled={!locked} className={button} onClick={() => void act(`${base}/${version.id}/export`)}>Export PNG</button></div></div><div><img className="w-full" alt="Experience poster preview" src={`/api/v1${base}/${version.id}/preview?revision=${revision}`} /><p className="mt-2 text-xs text-paper/60">1080 × 1350 · Preview shows saved composition.</p>{version.export_url && <a className="mt-3 inline-block text-electric" href={version.export_url}>Download approved PNG</a>}</div></div></>}</section>;
}
