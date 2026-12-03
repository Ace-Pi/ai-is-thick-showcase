import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { AnnotationControls } from "./AnnotationControls";
import { ErrorBanner, Field, inputClass } from "./FormControls";
import type { ExperiencePackage } from "../types/experienceContent";
import type { CarouselVersion, SlideContent } from "../types/carousel";
import type { Asset, PosterTemplate, RobotComposition } from "../types/visual";

const button = "border border-electric/60 px-3 py-2 text-sm text-electric disabled:opacity-40";
const carouselTargetOptions = [
  ["none", "Default position"],
  ["headline", "Slide headline"],
  ["subheadline", "Slide body"],
  ["annotation", "Annotation"],
  ["motif", "Motif image area"],
  ["footer", "Progress indicator"],
] as const;
const motifKinds = [
  ["auto", "Detailed local illustration (ComfyUI)"],
  ["creative_svg", "Editable vector illustration"],
  ["agent_flow", "Legacy agent flow"],
  ["context_boundary", "Legacy context boundary"],
  ["verification_loop", "Legacy verification loop"],
  ["tool_stack", "Legacy tool stack"],
  ["before_after", "Legacy before / after"],
] as const;
const defaultSecondRobot: RobotComposition = {
  mode: "free", target: "none", side: "center", flip: false,
  scale: 0.72, rotation: 0, offset_x: 0, offset_y: 0, position_x: 61, position_y: 78,
};

export function CarouselEditor({ item, assets, templates, onChange, outlineOnly = false }: {
  item: ExperiencePackage;
  assets: Asset[];
  templates: PosterTemplate[];
  onChange: () => Promise<void>;
  outlineOnly?: boolean;
}) {
  const [type, setType] = useState("story");
  const [count, setCount] = useState(6);
  const [versionId, setVersionId] = useState(item.current_visual_version_id);
  const version = item.carousels?.find(x => x.id === versionId);
  const [slideId, setSlideId] = useState<number | null>(null);
  const slide = version?.slides.find(x => x.id === slideId) ?? version?.slides[0];
  const [draft, setDraft] = useState<SlideContent | null>(slide?.content ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [previewRevision, setPreviewRevision] = useState(0);
  const [fullPreview, setFullPreview] = useState(false);
  const [motifKind, setMotifKind] = useState("auto");
  const [motifCorrection, setMotifCorrection] = useState("");
  const base = `/experience-packages/${item.id}/carousels`;
  const path = `${base}/${versionId}`;
  const locked = version?.status === "approved";
  const approvedRobots = assets.filter(asset => asset.type === "robot" && asset.approved);
  const motifNodeOptions = draft?.motif && ["diagram", "process"].includes(draft.visual_type)
    ? draft.motif.nodes.map(node => [`motif-node:${node.id}`, `Diagram · ${node.label}`] as const)
    : [];
  const availableMotifKinds = draft?.visual_type === "diagram"
    ? motifKinds
    : motifKinds.filter(([value]) => ["auto", "creative_svg"].includes(value));

  useEffect(() => {
    setDraft(slide?.content ?? null);
    setMotifCorrection("");
  }, [slide]);

  async function act(url: string, method = "POST", body?: unknown) {
    setBusy(true);
    setError(null);
    setMessage("");
    try {
      const result = await apiRequest<CarouselVersion>(url, {
        method,
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
      setVersionId(result.id);
      await onChange();
      setPreviewRevision(x => x + 1);
      setMessage("Carousel progress saved.");
      return result;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Carousel operation failed");
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!slide || !draft) return null;
    return act(`${path}/slides/${slide.id}`, "PATCH", draft);
  }

  async function generateMotif(operation: "generate" | "update_labels") {
    if (!slide || !draft || !await save()) return;
    const result = await act(`${path}/slides/${slide.id}/motif/generate`, "POST", {
      operation,
      prompt: draft.motif_prompt || null,
      kind: motifKind,
      correction: motifCorrection || null,
    });
    const updated = result?.slides.find(value => value.id === slide.id);
    if (updated) setDraft(updated.content);
  }

  async function move(direction: number) {
    if (!version || !slide) return;
    const ids = version.slides.map(x => x.id);
    const index = ids.indexOf(slide.id);
    const target = index + direction;
    if (target < 0 || target >= ids.length) return;
    if (!locked && !await save()) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    void act(`${path}/order`, "PUT", { slide_ids: ids });
  }

  async function selectSlide(id: number) {
    if (id === slide?.id) return;
    if (slide && draft && !locked && JSON.stringify(draft) !== JSON.stringify(slide.content) && !await save()) return;
    setSlideId(id);
  }

  function updateSecondaryRobot(id: number | null) {
    if (!draft) return;
    setDraft({
      ...draft,
      secondary_robot_asset_id: id,
      secondary_robot_composition: id
        ? (draft.secondary_robot_composition ?? { ...defaultSecondRobot })
        : null,
    });
  }

  return <section className="mt-6 space-y-4">
    <ErrorBanner message={error} />
    {message && <p role="status" className="text-electric">{message}</p>}
    <fieldset disabled={busy} className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <select aria-label="Carousel structure" className={inputClass} value={type} onChange={e => { setType(e.target.value); setCount(e.target.value === "technical_breakdown" ? 5 : 6); }}>
          {["story", "comparison", "technical_breakdown"].map(x => <option key={x} value={x}>{x.replaceAll("_", " ")}</option>)}
        </select>
        <input aria-label="Slide count" type="number" min={4} max={8} className={inputClass} value={count} onChange={e => setCount(Number(e.target.value))} />
        <button type="button" className={button} onClick={() => void act(`${base}/generate`, "POST", { carousel_type: type, slide_count: count })}>Generate carousel outline</button>
      </div>
      {version && <>
        <div className="flex flex-wrap gap-3">
          <select aria-label="Carousel version" className={inputClass} value={versionId ?? ""} onChange={e => { setVersionId(Number(e.target.value)); setSlideId(null); }}>
            {item.carousels?.map(x => <option key={x.id} value={x.id}>Carousel v{x.version} · {x.status}</option>)}
          </select>
          <button type="button" className={button} onClick={() => void act(`${path}/clone`)}>Create new draft version</button>
        </div>
        <h2 className="font-display text-2xl uppercase">{version.title}</h2>
        <p className="text-sm text-paper/60">{version.slides.length} slides · {version.outline_approved_at ? "Outline approved" : "Outline needs review"} · {version.status}</p>
        <nav aria-label="Carousel slides" className="flex flex-wrap gap-2">
          {version.slides.map(x => <button type="button" key={x.id} className={`border px-3 py-2 text-sm ${slide?.id === x.id ? "border-electric text-electric" : "border-white/20"}`} onClick={() => void selectSlide(x.id)} aria-current={slide?.id === x.id ? "step" : undefined}>{x.position}. {x.content.slide_role} {x.approved_at ? "✓" : ""}</button>)}
        </nav>
        {slide && draft && <div className={`grid gap-6 ${outlineOnly ? "" : "xl:grid-cols-2"}`}>
          <div className="space-y-3">
            <Field label="Slide headline"><textarea disabled={locked} aria-label="Slide headline" maxLength={160} className={inputClass} value={draft.headline} onChange={e => setDraft({ ...draft, headline: e.target.value })} /></Field>
            <Field label="Slide body"><textarea disabled={locked} aria-label="Slide body" maxLength={800} className={`${inputClass} min-h-40`} value={draft.body} onChange={e => setDraft({ ...draft, body: e.target.value })} /></Field>
            <Field label="Slide annotation"><input disabled={locked} aria-label="Slide annotation" maxLength={100} className={inputClass} value={draft.annotation ?? ""} onChange={e => setDraft({ ...draft, annotation: e.target.value || null })} /></Field>
            {!outlineOnly && <>
              <AnnotationControls
                index={0}
                annotationName="Slide annotation"
                surfaceLabel="slide"
                value={draft.annotation_layout}
                disabled={locked}
                initialValue={{ x: 10, y: 30, width: 42, font_size: 30 }}
                maxX={80}
                maxY={draft.visual_type === "process" ? 40 : 75}
                maxWidth={90}
                minFontSize={18}
                maxFontSize={60}
                resetLabel="Use automatic placement"
                automaticLabel="Following the headline and body height."
                onChange={layout => setDraft({ ...draft, annotation_layout: layout })}
              />
              <p className="text-xs leading-5 text-paper/50">Automatic placement follows the headline and body height. Turn on manual placement to set the slide annotation’s position, width and size.</p>
            </>}
            <Field label="Narrative role"><select disabled={locked} aria-label="Slide role" className={inputClass} value={draft.slide_role} onChange={e => setDraft({ ...draft, slide_role: e.target.value })}>{["hook", "context", "failure", "diagnosis", "fix", "result", "takeaway"].map(x => <option key={x}>{x}</option>)}</select></Field>
            {!outlineOnly && <>
              <Field label="Visual layout"><select disabled={locked} aria-label="Slide visual layout" className={inputClass} value={draft.visual_type} onChange={e => { const visual_type = e.target.value; setDraft({ ...draft, visual_type }); if (visual_type !== "diagram" && !["auto", "creative_svg"].includes(motifKind)) setMotifKind("auto"); }}>{["statement", "diagram", "comparison", "process", "evidence", "takeaway"].map(x => <option key={x}>{x}</option>)}</select></Field>
              {draft.visual_type === "process" && <p className="text-xs text-paper/55">Use one step per line; each line becomes a numbered step.</p>}
              <Field label="Robot 1"><select disabled={locked} aria-label="Slide robot" className={inputClass} value={draft.robot_asset_id} onChange={e => setDraft({ ...draft, robot_asset_id: Number(e.target.value) })}>{approvedRobots.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
              <Field label="Robot 2 (optional)"><select disabled={locked} aria-label="Slide second robot" className={inputClass} value={draft.secondary_robot_asset_id ?? ""} onChange={e => updateSecondaryRobot(e.target.value ? Number(e.target.value) : null)}><option value="">No second robot</option>{approvedRobots.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
              {draft.secondary_robot_asset_id && <details>
                <summary className="cursor-pointer text-electric">Robot 2 composition</summary>
                <RobotCompositionFields label="Robot 2" value={draft.secondary_robot_composition ?? { ...defaultSecondRobot }} disabled={locked} targetOptions={carouselTargetOptions} motifNodeOptions={motifNodeOptions} onChange={composition => setDraft({ ...draft, secondary_robot_composition: composition })} />
              </details>}
              <Field label="Template"><select disabled={locked} aria-label="Slide template" className={inputClass} value={draft.template_id} onChange={e => setDraft({ ...draft, template_id: Number(e.target.value) })}>{templates.filter(x => x.active).map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
              <details>
                <summary className="cursor-pointer text-electric">Robot 1 composition</summary>
                <RobotCompositionFields label="Robot 1" value={draft.robot_composition} disabled={locked} targetOptions={carouselTargetOptions} motifNodeOptions={motifNodeOptions} onChange={composition => setDraft({ ...draft, robot_composition: composition })} />
              </details>
              <div className="border border-electric/25 bg-electric/5 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-widest text-electric">Slide motif</p>
                    <p className="mt-2 max-w-2xl text-xs leading-5 text-paper/50">Auto uses local ComfyUI to create artwork in the same large image area used on posters, on any slide layout. Labels stay on a separate layer. Legacy node motifs are available on Diagram slides. Update labels only reuses the current artwork without a new image job.</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className={button} disabled={locked || busy} onClick={() => void generateMotif("generate")}>Generate motif</button>
                    <button type="button" className={button} disabled={locked || busy || !draft.motif?.generation_id || !motifCorrection.trim()} onClick={() => void generateMotif("update_labels")}>Update labels only</button>
                  </div>
                </div>
                <textarea disabled={locked} aria-label="Slide motif prompt" className={`${inputClass} mt-3 min-h-24`} placeholder="Describe the visual for this slide." value={draft.motif_prompt ?? ""} onChange={e => setDraft({ ...draft, motif_prompt: e.target.value || null })} />
                <input disabled={locked} aria-label="Slide motif correction or label change" className={`${inputClass} mt-3`} placeholder="Optional correction or label change" value={motifCorrection} onChange={e => setMotifCorrection(e.target.value)} />
                <Field label="Motif format"><select disabled={locked} aria-label="Slide motif format" className={inputClass} value={motifKind} onChange={e => setMotifKind(e.target.value)}>{availableMotifKinds.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></Field>
                {draft.motif && <p className="mt-3 text-xs text-paper/50">Current motif: {draft.motif.title} · {draft.motif.kind.replaceAll("_", " ")}{draft.motif.review_status ? ` · Review: ${draft.motif.review_status.replaceAll("_", " ")}` : ""}</p>}
                {draft.motif?.recovery_note && <p className="mt-2 text-xs text-amber-300">{draft.motif.recovery_note}</p>}
                {draft.motif?.generation_id && <div className="mt-3 flex flex-wrap gap-3 text-xs">
                  <a className="text-electric underline" target="_blank" rel="noreferrer" href={`/api/v1${path}/slides/${slide.id}/motif/generations/${draft.motif.generation_id}`}>Brief, source and review</a>
                  <a className="text-electric underline" target="_blank" rel="noreferrer" href={`/api/v1${path}/slides/${slide.id}/motif/generations/${draft.motif.generation_id}/image`}>Rendered PNG</a>
                  <a className="text-electric underline" href={`/api/v1${path}/slides/${slide.id}/motif/generations/${draft.motif.generation_id}/download`}>Download complete record</a>
                </div>}
                {draft.motif && !["creative_svg", "creative_image"].includes(draft.motif.kind) && <details className="mt-3">
                  <summary className="cursor-pointer text-electric">Motif labels</summary>
                  <input disabled={locked} aria-label="Motif title" className={`${inputClass} mt-3`} value={draft.motif.title} onChange={e => setDraft({ ...draft, motif: { ...draft.motif!, title: e.target.value } })} />
                  {draft.motif.nodes.map((node, index) => <input key={node.id} disabled={locked} aria-label={`Motif node ${index + 1}`} className={`${inputClass} mt-2`} value={node.label} onChange={e => { const nodes = [...draft.motif!.nodes]; nodes[index] = { ...node, label: e.target.value }; setDraft({ ...draft, motif: { ...draft.motif!, nodes } }); }} />)}
                </details>}
              </div>
            </>}
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={locked} className={button} onClick={() => void save()}>Save slide</button>
              <button type="button" disabled={locked} className={button} onClick={async () => { if (await save()) await act(`${path}/slides/${slide.id}/regenerate`); }}>Regenerate this slide’s copy</button>
              <button type="button" disabled={locked || slide.position === 1} className={button} onClick={() => void move(-1)}>Move slide earlier</button>
              <button type="button" disabled={locked || slide.position === version.slides.length} className={button} onClick={() => void move(1)}>Move slide later</button>
              <button type="button" disabled={locked || version.slides.length <= 4} className={button} onClick={() => void act(`${path}/slides/${slide.id}`, "DELETE")}>Remove slide</button>
              <button type="button" disabled={locked || version.slides.length >= 8} className={button} onClick={() => void act(`${path}/slides`, "POST", { ...draft, headline: "New slide — edit me", body: "", annotation: null, slide_role: "context", visual_type: "statement" })}>Add slide</button>
              {!outlineOnly && <button type="button" disabled={locked} className={button} onClick={async () => { if (await save()) await act(`${path}/slides/${slide.id}/approve`); }}>Approve slide composition</button>}
            </div>
          </div>
          {!outlineOnly && <div>
            <img alt={`Carousel slide ${slide.position} preview`} className="w-full" src={`/api/v1${path}/slides/${slide.id}/preview?revision=${previewRevision}`} />
            <p className="mt-2 text-xs text-paper/60">1080 × 1350 · Preview shows saved slide content.</p>
          </div>}
        </div>}
        <div className="flex flex-wrap gap-3">
          <button type="button" disabled={locked} className={button} onClick={() => void act(`${path}/outline/approve`)}>Approve carousel outline</button>
          {!outlineOnly && <>
            <button type="button" className={button} onClick={() => void act(`${path}/render`)}>Render all slides</button>
            <button type="button" className={button} onClick={() => setFullPreview(x => !x)}>Preview full carousel</button>
            <button type="button" disabled={locked} className={button} onClick={() => void act(`${path}/approve`)}>Approve carousel</button>
            <button type="button" disabled={!locked} className={button} onClick={() => void act(`${path}/export`)}>Export PDF, ZIP and caption</button>
          </>}
        </div>
        {fullPreview && <div className="grid gap-4 md:grid-cols-3">{version.slides.map(x => <img key={x.id} alt={`Full carousel slide ${x.position}`} src={`/api/v1${path}/slides/${x.id}/preview?revision=${previewRevision}`} />)}</div>}
        <CarouselExports version={version} />
      </>}
    </fieldset>
  </section>;
}

function RobotCompositionFields({ label, value, disabled, targetOptions, motifNodeOptions, onChange }: {
  label: string;
  value: RobotComposition;
  disabled: boolean;
  targetOptions: typeof carouselTargetOptions;
  motifNodeOptions: readonly (readonly [string, string])[];
  onChange: (composition: RobotComposition) => void;
}) {
  const options = [...targetOptions, ...motifNodeOptions];
  return <div className="mt-3 grid grid-cols-2 gap-3">
    {(["mode", "side"] as const).map(key => <Field key={key} label={`${label} ${key}`}><select disabled={disabled} aria-label={`${label} ${key}`} className={inputClass} value={value[key]} onChange={e => onChange({ ...value, [key]: e.target.value as RobotComposition[typeof key] })}>{(key === "mode" ? ["none", "free", "anchor", "present", "react", "celebrate", "point"] : ["left", "right", "center"]).map(option => <option key={option}>{option}</option>)}</select></Field>)}
    <Field label={`${label} target`}><select disabled={disabled || value.mode === "none"} aria-label={`${label} target`} className={inputClass} value={value.target} onChange={e => onChange({ ...value, target: e.target.value })}>{!options.some(([option]) => option === value.target) && <option value={value.target}>Existing target · {value.target}</option>}{options.map(([option, title]) => <option key={option} value={option}>{title}</option>)}</select></Field>
    {(["scale", "rotation", "offset_x", "offset_y"] as const).map(key => <Field key={key} label={`${label} ${key.replaceAll("_", " ")}`}><input disabled={disabled} aria-label={`${label} ${key}`} type="number" step={key === "scale" ? 0.05 : 1} className={inputClass} value={value[key]} onChange={e => onChange({ ...value, [key]: Number(e.target.value) })} /></Field>)}
    {value.mode === "free" && (["position_x", "position_y"] as const).map(key => <Field key={key} label={`${label} ${key.replaceAll("_", " ")}`}><input disabled={disabled} aria-label={`${label} ${key}`} type="number" min={0} max={100} className={inputClass} value={value[key] ?? 50} onChange={e => onChange({ ...value, [key]: Number(e.target.value) })} /></Field>)}
    <label className="col-span-2 text-xs"><input disabled={disabled} type="checkbox" checked={value.flip} onChange={e => onChange({ ...value, flip: e.target.checked })} /> Flip {label.toLowerCase()}</label>
  </div>;
}

export function CarouselExports({ version }: { version: CarouselVersion }) {
  return <div className="flex flex-wrap gap-3">{Object.entries(version.exports).map(([name, url]) => <a key={name} className="text-electric underline text-sm" href={url}>Download {name}</a>)}</div>;
}
