import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { AnnotationControls } from "../components/AnnotationControls";
import { PageHeader } from "../components/PageHeader";
import type { ContentPackage } from "../types/content";
import type { Asset, PosterExport, PosterTemplate, RobotComposition, VisualConcept, VisualCopyOptions } from "../types/visual";

const visualFields = ["headline", "subheadline", "annotation"] as const;
const interactionModes: RobotComposition["mode"][] = ["none", "free", "anchor", "present", "react", "celebrate", "point"];
const fixedInteractionTargets = ["headline", "subheadline", "footer", "motif", "none"];
const defaultRobotComposition: RobotComposition = { mode: "none", target: "none", side: "center", flip: false, scale: 1, rotation: 0, offset_x: 0, offset_y: 0 };
const defaultSecondComposition: RobotComposition = { mode: "free", target: "none", side: "center", flip: false, scale: 0.8, rotation: 0, offset_x: 0, offset_y: 0, position_x: 72, position_y: 72 };

type VisualDraft = Pick<VisualConcept, "metaphor" | "motif_prompt" | "motif" | "desired_pose_tags" | "robot_asset_id" | "secondary_robot_asset_id" | "secondary_robot_composition" | "template_id" | "headline" | "subheadline" | "annotation" | "annotations" | "annotation_layouts" | "footer" | "robot_composition">;
type StudioSection = "copy" | "motif" | "robot" | "composition";
const motifKinds = [
  ["auto", "Detailed local illustration (default)"], ["creative_svg", "Editable vector illustration"], ["agent_flow", "Legacy agent flow"], ["context_boundary", "Legacy context boundary"],
  ["verification_loop", "Legacy verification loop"], ["tool_stack", "Legacy tool stack"], ["before_after", "Legacy before / after"],
] as const;

function supportsPoint(asset: Asset | undefined) {
  return Array.isArray(asset?.metadata_json.interaction_roles) && asset.metadata_json.interaction_roles.some((role) => role === "point");
}

export function VisualStudioPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const packageId = searchParams.get("package");
  const [packages, setPackages] = useState<ContentPackage[]>([]);
  const [contentPackage, setContentPackage] = useState<ContentPackage | null>(null);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [templates, setTemplates] = useState<PosterTemplate[]>([]);
  const [size, setSize] = useState<"1080x1350" | "1080x1080">("1080x1350");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [exported, setExported] = useState<PosterExport | null>(null);
  const [draft, setDraft] = useState<VisualDraft | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [motifKind, setMotifKind] = useState<(typeof motifKinds)[number][0]>("auto");
  const [motifCorrection, setMotifCorrection] = useState("");
  const [copyOptions, setCopyOptions] = useState<VisualCopyOptions | null>(null);
  const [mobilePreview, setMobilePreview] = useState(false);
  const [selectedConceptId, setSelectedConceptId] = useState<number | null>(null);
  const [activeSection, setActiveSection] = useState<StudioSection>("copy");
  const [selectedRobotSlot, setSelectedRobotSlot] = useState<1 | 2>(1);
  const interactionTargets = [...fixedInteractionTargets, ...(draft?.motif?.nodes.map((node) => `motif-node:${node.id}`) ?? [])];

  const loadCatalog = useCallback(async () => {
    const [assetResult, templateResult] = await Promise.all([
      apiRequest<Asset[]>("/assets?type=robot"),
      apiRequest<PosterTemplate[]>("/poster-templates"),
    ]);
    setAssets(assetResult);
    setTemplates(templateResult);
  }, []);

  const loadPackage = useCallback(async (id: string) => {
    setBusy("Loading package");
    try {
      setContentPackage(await apiRequest<ContentPackage>(`/content/packages/${id}/visual`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Visual package could not be loaded.");
    } finally {
      setBusy(null);
    }
  }, []);

  useEffect(() => {
    void loadCatalog().catch((requestError: Error) => setError(requestError.message));
    void apiRequest<ContentPackage[]>("/content/packages")
      .then(setPackages)
      .catch((requestError: Error) => setError(requestError.message));
    if (packageId) {
      void loadPackage(packageId);
    }
  }, [loadCatalog, loadPackage, packageId]);

  const concept = contentPackage?.visual_concepts.find((item) => item.id === selectedConceptId) ?? contentPackage?.visual_concepts.at(-1) ?? null;
  const isLocked = concept?.status === "approved";
  const isLatestConcept = contentPackage?.visual_concepts.at(-1)?.id === concept?.id;
  const selectedExports = contentPackage?.poster_exports.filter((item) => item.visual_concept_id === concept?.id) ?? [];
  const selectedAsset = assets.find((asset) => asset.id === draft?.robot_asset_id);
  const selectedSecondAsset = assets.find((asset) => asset.id === draft?.secondary_robot_asset_id);
  const selectedTemplate = templates.find((template) => template.id === draft?.template_id);

  useEffect(() => {
    if (!concept) {
      setDraft(null);
      return;
    }
    setDraft({
      metaphor: concept.metaphor,
      motif_prompt: concept.motif_prompt,
      motif: concept.motif,
      desired_pose_tags: concept.desired_pose_tags,
      robot_asset_id: concept.robot_asset_id,
      secondary_robot_asset_id: concept.secondary_robot_asset_id ?? null,
      secondary_robot_composition: concept.secondary_robot_composition ?? null,
      template_id: concept.template_id,
      headline: concept.headline,
      subheadline: concept.subheadline,
      annotation: concept.annotation,
      annotations: concept.annotations ?? (concept.annotation ? [concept.annotation] : []),
      annotation_layouts: concept.annotation_layouts ?? [],
      footer: concept.footer,
      robot_composition: concept.robot_composition ?? defaultRobotComposition,
    });
  }, [concept?.id, concept?.updated_at]);

  useEffect(() => setSelectedRobotSlot(1), [concept?.id]);

  useEffect(() => {
    if (!contentPackage || !concept) {
      setPreviewUrl(null);
      return;
    }
    let objectUrl: string | null = null;
    let cancelled = false;
    fetch(`/api/v1/content/packages/${contentPackage.id}/poster/preview?size=${size}&visual_concept_id=${concept.id}`)
      .then((response) => {
        if (!response.ok) throw new Error("Poster preview could not be rendered.");
        return response.blob();
      })
      .then((blob) => {
        if (!cancelled) {
          objectUrl = URL.createObjectURL(blob);
          setPreviewUrl(objectUrl);
        }
      })
      .catch((requestError: Error) => setError(requestError.message));
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [contentPackage?.id, concept?.id, concept?.updated_at, size]);

  async function run(label: string, path: string, options?: RequestInit) {
    setBusy(label);
    setError(null);
    try {
      const result = await apiRequest<ContentPackage>(path, options);
      if (path.endsWith("/visual/generate")) {
        setSelectedConceptId(result.visual_concepts.at(-1)?.id ?? null);
      }
      setContentPackage(result);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : `${label} failed.`);
    } finally {
      setBusy(null);
    }
  }

  async function saveComposition() {
    if (!contentPackage || !concept || !draft) return;
    await run("Saving composition", `/content/packages/${contentPackage.id}/visual/${concept.id}`, {
      method: "PATCH",
      body: JSON.stringify(draft),
    });
  }

  async function duplicateConcept() {
    if (!contentPackage || !concept) return;
    setBusy("Creating editable copy");
    setError(null);
    try {
      const result = await apiRequest<ContentPackage>(`/content/packages/${contentPackage.id}/visual/${concept.id}/duplicate`, { method: "POST" });
      setSelectedConceptId(result.visual_concepts.at(-1)?.id ?? null);
      setContentPackage(result);
      setActiveSection("robot");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Editable copy could not be created.");
    } finally {
      setBusy(null);
    }
  }

  function chooseRobotAsset(asset: Asset) {
    if (!draft || isLocked || !asset.approved) return;
    if (selectedRobotSlot === 1) {
      const composition = draft.robot_composition.mode === "point" && !supportsPoint(asset)
        ? { ...draft.robot_composition, mode: "none" as const, target: "none" }
        : draft.robot_composition;
      setDraft({ ...draft, robot_asset_id: asset.id, robot_composition: composition });
    } else {
      const current = draft.secondary_robot_composition ?? defaultSecondComposition;
      const composition = current.mode === "point" && !supportsPoint(asset)
        ? { ...current, mode: "free" as const, target: "none" }
        : current;
      setDraft({ ...draft, secondary_robot_asset_id: asset.id, secondary_robot_composition: composition });
    }
  }

  function addSecondRobot() {
    if (!draft || isLocked) return;
    const asset = assets.find((item) => item.approved && item.id !== draft.robot_asset_id)
      ?? assets.find((item) => item.approved);
    if (!asset) {
      setError("Approve a robot asset before adding the second robot.");
      return;
    }
    setDraft({ ...draft, secondary_robot_asset_id: asset.id, secondary_robot_composition: defaultSecondComposition });
    setSelectedRobotSlot(2);
  }

  async function generateMotif() {
    if (!contentPackage || !concept || !draft) return;
    await run("Generating motif", `/content/packages/${contentPackage.id}/visual/${concept.id}/motif/generate`, {
      method: "POST",
      body: JSON.stringify({ operation: "generate", prompt: draft.motif_prompt, kind: motifKind, correction: motifCorrection || null }),
    });
  }

  async function updateMotifLabels() {
    if (!contentPackage || !concept || !draft?.motif?.generation_id || !motifCorrection.trim()) return;
    await run("Updating motif labels", `/content/packages/${contentPackage.id}/visual/${concept.id}/motif/generate`, {
      method: "POST",
      body: JSON.stringify({ operation: "update_labels", correction: motifCorrection }),
    });
  }

  async function generateCopyOptions() {
    if (!contentPackage || !concept) return;
    setBusy("Generating copy options");
    setError(null);
    try {
      setCopyOptions(await apiRequest<VisualCopyOptions>(`/content/packages/${contentPackage.id}/visual/${concept.id}/copy-options/generate`, { method: "POST" }));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Copy options could not be generated.");
    } finally {
      setBusy(null);
    }
  }

  async function exportPoster() {
    if (!contentPackage) return;
    setBusy("Exporting poster");
    setError(null);
    try {
      const result = await apiRequest<PosterExport>(`/content/packages/${contentPackage.id}/poster/export`, {
        method: "POST",
        body: JSON.stringify({ size, visual_concept_id: concept?.id }),
      });
      setExported(result);
      setContentPackage((current) => current ? { ...current, poster_exports: [...current.poster_exports.filter((item) => item.id !== result.id), result] } : current);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Poster export failed.");
    } finally {
      setBusy(null);
    }
  }

  if (!contentPackage) {
    return (
      <section>
        <PageHeader eyebrow="M5 · Visual Studio" title="Make the lesson visible." description="Choose an approved robot asset, pick a deterministic layout, edit the poster copy, then preview and export a real PNG." />
        <ErrorBanner message={error} />
        <div className="mt-10 max-w-2xl border border-white/10 bg-white/[0.025] p-6">
          <Field label="Content package">
            <select aria-label="Content package" className={inputClass} value={packageId ?? ""} onChange={(event) => event.target.value && setSearchParams({ package: event.target.value })} disabled={Boolean(busy)}>
              <option value="">Select a package with approved copy</option>
              {packages.map((item) => <option key={item.id} value={item.id}>{item.lesson.title} · {item.status}</option>)}
            </select>
          </Field>
          {!packages.length && !error && <p className="mt-4 text-sm text-paper/45">Create a package in Content Studio first.</p>}
          <Link to="/content-studio" className="mt-6 inline-block text-sm text-electric hover:text-white">← Back to Content Studio</Link>
        </div>
      </section>
    );
  }

  return (
    <section>
      <PageHeader eyebrow="M5 · Visual Studio" title={contentPackage.lesson.title} description="Visual direction is suggested; asset selection, typography, composition, rendering, and approval remain deterministic and human-controlled." />
      <ErrorBanner message={error} />
      <div className="mt-8 flex flex-wrap items-center gap-3 text-sm text-paper/55">
        <Link to={`/content-studio?seriesItem=${contentPackage.series_item?.id ?? ""}`} className="text-electric hover:text-white">← Content Studio</Link>
        <span>·</span><span>Package #{contentPackage.id}</span>
        <label className="ml-auto text-xs uppercase tracking-widest text-paper/45">Switch package<select aria-label="Switch visual package" className={inputClass + " mt-2 block min-w-56"} value={contentPackage.id} onChange={(event) => setSearchParams({ package: event.target.value })}>{packages.map((item) => <option key={item.id} value={item.id}>{item.lesson.title} · {item.status}</option>)}</select></label>
        {concept && <span className={`ml-auto border px-3 py-1 text-xs uppercase ${isLocked ? "border-acid/40 text-acid" : "border-electric/40 text-electric"}`}>{concept.status} · v{concept.version}</span>}
      </div>

      {contentPackage.visual_concepts.length > 1 && <div className="mt-5 flex flex-wrap items-center gap-2 text-xs"><span className="mr-1 uppercase tracking-widest text-paper/40">Versions</span>{contentPackage.visual_concepts.map((item) => <button key={item.id} type="button" onClick={() => setSelectedConceptId(item.id)} className={`border px-3 py-1.5 font-bold uppercase ${concept?.id === item.id ? "border-electric bg-electric/10 text-electric" : "border-white/15 text-paper/60"}`}>v{item.version} · {item.status}</button>)}{selectedExports.map((item) => <a key={item.id} className="ml-1 text-electric hover:text-white" href={item.download_url}>Download v{concept?.version} · {item.size} ↗</a>)}</div>}

      {!concept ? (
        <section className="mt-8 border border-white/10 bg-white/[0.02] p-6">
          <p className="text-xs uppercase tracking-[0.22em] text-acid">Step 04</p>
          <h2 className="mt-2 font-display text-2xl uppercase">Suggest a visual direction</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-paper/55">The visual director can suggest a metaphor, pose tags, template, and concise poster copy from the approved brief. You still choose and approve the final composition.</p>
          <button type="button" className="mt-6 bg-acid px-4 py-2 text-xs font-bold uppercase text-white disabled:opacity-40" disabled={Boolean(busy)} onClick={() => run("Generating visual direction", `/content/packages/${contentPackage.id}/visual/generate`, { method: "POST" })}>{busy === "Generating visual direction" ? "Generating…" : "Generate visual direction"}</button>
        </section>
      ) : draft && (
        <div className="mt-7 grid gap-6 xl:grid-cols-[minmax(0,1fr)_390px]">
          <section className="border border-white/10 bg-white/[0.02] p-5">
            <div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs uppercase tracking-[0.22em] text-acid">Step 05</p><h2 className="mt-2 font-display text-2xl uppercase">Compose the poster</h2></div><div className="flex flex-wrap gap-2">{isLocked && <button type="button" className="border border-acid/60 px-4 py-2 text-xs font-bold uppercase text-acid disabled:opacity-40" disabled={Boolean(busy)} onClick={() => void duplicateConcept()}>Edit a copy</button>}<button type="button" className="border border-electric/60 px-4 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40" disabled={Boolean(busy)} onClick={() => run("Generating new direction", `/content/packages/${contentPackage.id}/visual/generate`, { method: "POST" })}>New direction</button></div></div>
            <nav className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Visual editing sections">{(["copy", "motif", "robot", "composition"] as StudioSection[]).map((section) => <button key={section} type="button" onClick={() => setActiveSection(section)} className={`border px-3 py-2 text-xs font-bold uppercase ${activeSection === section ? "border-electric bg-electric/10 text-electric" : "border-white/10 text-paper/55 hover:border-white/30"}`}>{section}</button>)}</nav>

            {activeSection === "copy" && <div className="mt-5"><div className="grid gap-4 md:grid-cols-2"><Field label="Headline"><textarea className={`${inputClass} min-h-28`} value={draft.headline} onChange={(event) => setDraft({ ...draft, headline: event.target.value })} disabled={isLocked} /></Field><Field label="Metaphor"><textarea className={`${inputClass} min-h-28`} value={draft.metaphor} onChange={(event) => setDraft({ ...draft, metaphor: event.target.value })} disabled={isLocked} /></Field><Field label="Subheadline"><textarea className={`${inputClass} min-h-24`} value={draft.subheadline ?? ""} onChange={(event) => setDraft({ ...draft, subheadline: event.target.value || null })} disabled={isLocked} /></Field><Field label="Footer / CTA"><input className={inputClass} value={draft.footer ?? ""} onChange={(event) => setDraft({ ...draft, footer: event.target.value || null })} disabled={isLocked} placeholder="A short campaign footer or call to action" /></Field></div><div className="mt-5 border border-acid/25 bg-acid/5 p-4"><div className="flex items-center justify-between gap-3"><p className="text-xs font-bold uppercase tracking-widest text-acid">Margin annotations</p>{!isLocked && <button type="button" className="border border-acid/60 px-3 py-2 text-[10px] font-bold uppercase text-acid disabled:opacity-40" disabled={Boolean(busy)} onClick={() => void generateCopyOptions()}>{busy === "Generating copy options" ? "Generating…" : "Generate copy options"}</button>}</div><div className="mt-4 grid gap-4 md:grid-cols-2">{[{ index: 0, label: "Annotation 1", placeholder: "A sharp observation" }, { index: 1, label: "Annotation 2", placeholder: "A memorable takeaway" }].map(({ index, label, placeholder }) => <div key={label}><Field label={label}><textarea className={`${inputClass} min-h-20`} value={draft.annotations[index] ?? ""} onChange={(event) => { const annotations = [...draft.annotations]; annotations[index] = event.target.value; setDraft({ ...draft, annotations }); }} disabled={isLocked} placeholder={placeholder} /></Field><AnnotationControls index={index} value={draft.annotation_layouts?.[index]} disabled={isLocked} onChange={layout => { const annotation_layouts = [...(draft.annotation_layouts ?? [])]; while (annotation_layouts.length <= index) annotation_layouts.push(null); annotation_layouts[index] = layout; setDraft({ ...draft, annotation_layouts }); }} /></div>)}</div>{copyOptions && <div className="mt-4 grid gap-3 md:grid-cols-3">{copyOptions.options.map((option) => <div key={option.label} className="border border-white/10 bg-black/20 p-3"><p className="text-xs font-bold uppercase tracking-widest text-electric">{option.label}</p><p className="mt-2 text-xs text-paper/65">{option.annotations[0]}<br />{option.annotations[1]}</p><p className="mt-2 text-xs text-paper/85">{option.footer}</p><button type="button" className="mt-3 text-xs font-bold uppercase text-acid" onClick={() => setDraft({ ...draft, annotations: option.annotations, footer: option.footer })}>Apply</button></div>)}</div>}</div></div>}

            {activeSection === "motif" && <div className="mt-5 border border-electric/25 bg-electric/5 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-widest text-electric">Still motif</p><p className="mt-2 max-w-2xl text-xs leading-5 text-paper/50">Describe the visual you want. In Auto, Generate motif creates a new background in ComfyUI; the AI decides whether labels help and Remotion adds them when needed. For label changes, use Update labels only: it reuses the current image and never starts a ComfyUI job.</p></div>{!isLocked && <div className="flex flex-wrap gap-2"><button type="button" className="border border-electric/60 px-3 py-2 text-[10px] font-bold uppercase text-electric disabled:opacity-40" disabled={Boolean(busy)} onClick={() => void generateMotif()}>{busy === "Generating motif" ? "Generating…" : "Generate motif"}</button><button type="button" className="border border-acid/60 px-3 py-2 text-[10px] font-bold uppercase text-acid disabled:opacity-40" disabled={Boolean(busy) || !draft.motif?.generation_id || !motifCorrection.trim()} onClick={() => void updateMotifLabels()}>{busy === "Updating motif labels" ? "Updating labels…" : "Update labels only"}</button></div>}</div><textarea className={`${inputClass} mt-3 min-h-32`} placeholder="Show an agent moving from bounded context through MCP tools to a checkable real task." value={draft.motif_prompt ?? ""} onChange={(event) => setDraft({ ...draft, motif_prompt: event.target.value || null })} disabled={isLocked} /><input className={`${inputClass} mt-3`} aria-label="Motif correction or label change" placeholder="Describe a change. For labels, use Update labels only (e.g. remove all labels). For a new scene, use Generate motif." value={motifCorrection} onChange={(event) => setMotifCorrection(event.target.value)} disabled={isLocked} /><label className="mt-3 block text-xs uppercase tracking-widest text-paper/50">Motif format<select aria-label="Motif format" className={`${inputClass} mt-2`} value={motifKind} onChange={(event) => setMotifKind(event.target.value as typeof motifKind)} disabled={isLocked}>{motifKinds.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>{draft.motif && <p className="mt-3 text-xs text-paper/45">Current still: <span className="text-paper/70">{draft.motif.title}</span> · {(draft.motif.kind === "creative_svg" || draft.motif.kind === "creative_image") ? "Custom illustration" : `${draft.motif.nodes.length} nodes`} · {draft.motif.kind.replaceAll("_", " ")}{draft.motif.review_status ? ` · Review: ${draft.motif.review_status.replaceAll("_", " ")}` : ""}</p>}{draft.motif?.recovery_note && <p className="mt-2 text-xs text-amber-300">{draft.motif.recovery_note}</p>}{draft.motif?.generation_id && contentPackage && concept && <p className="mt-3 text-xs"><a className="text-electric underline" target="_blank" rel="noreferrer" href={`/api/v1/content/packages/${contentPackage.id}/visual/${concept.id}/motif/generations/${draft.motif.generation_id}`}>Inspect creative brief, source and review</a> · <a className="text-electric underline" target="_blank" rel="noreferrer" href={`/api/v1/content/packages/${contentPackage.id}/visual/${concept.id}/motif/generations/${draft.motif.generation_id}/image`}>Rendered PNG</a> · <a className="text-electric underline" href={`/api/v1/content/packages/${contentPackage.id}/visual/${concept.id}/motif/generations/${draft.motif.generation_id}/download`}>Download complete record</a></p>}</div>}

            {activeSection === "robot" && (
              <div className="mt-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-widest text-paper/50">Robot artwork</p>
                    <p className="mt-2 text-xs leading-5 text-paper/50">Choose an approved pose or character for each robot. Upload new poses in <Link className="text-electric underline" to="/assets">Assets</Link>.</p>
                  </div>
                  {!isLocked && (draft.secondary_robot_asset_id === null
                    ? <button type="button" className="border border-electric/60 px-3 py-2 text-xs font-bold uppercase text-electric" onClick={addSecondRobot}>Add second robot</button>
                    : <button type="button" className="border border-white/20 px-3 py-2 text-xs text-paper/70" onClick={() => { setDraft({ ...draft, secondary_robot_asset_id: null, secondary_robot_composition: null }); setSelectedRobotSlot(1); }}>Remove robot 2</button>)}
                </div>
                <div className="flex flex-wrap gap-2" role="group" aria-label="Choose robot slot">
                  <button type="button" aria-pressed={selectedRobotSlot === 1} onClick={() => setSelectedRobotSlot(1)} className={`border px-3 py-2 text-sm ${selectedRobotSlot === 1 ? "border-acid bg-acid/10 text-paper" : "border-white/15 text-paper/60"}`}>Robot 1 · {selectedAsset?.name ?? "Choose artwork"}</button>
                  {draft.secondary_robot_asset_id !== null && <button type="button" aria-pressed={selectedRobotSlot === 2} onClick={() => setSelectedRobotSlot(2)} className={`border px-3 py-2 text-sm ${selectedRobotSlot === 2 ? "border-acid bg-acid/10 text-paper" : "border-white/15 text-paper/60"}`}>Robot 2 · {selectedSecondAsset?.name ?? "Choose artwork"}</button>}
                </div>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {assets.map((asset) => <button type="button" key={asset.id} aria-label={`Choose ${asset.name} for robot ${selectedRobotSlot}`} onClick={() => chooseRobotAsset(asset)} disabled={!asset.approved || isLocked} className={`overflow-hidden border text-left ${asset.id === (selectedRobotSlot === 1 ? draft.robot_asset_id : draft.secondary_robot_asset_id) ? "border-acid bg-acid/10" : "border-white/10"} ${!asset.approved || isLocked ? "cursor-default opacity-60" : "hover:border-electric/60"}`}><div className="aspect-square bg-white/[0.025] p-2"><img src={`/api/v1/assets/${asset.id}/image`} alt="" className="h-full w-full object-contain" /></div><span className="block border-t border-white/10 px-3 py-2 text-sm text-paper">{asset.name}{!asset.approved && <span className="ml-2 text-xs text-paper/40">Pending approval</span>}</span></button>)}
                </div>
              </div>
            )}

            {activeSection === "composition" && (
              <div className="mt-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div><p className="text-xs font-bold uppercase tracking-widest text-electric">Robot placement</p><p className="mt-2 text-xs leading-5 text-paper/50">Move and size each robot with the sliders, then save to refresh the real poster preview.</p></div>
                  {!isLocked && draft.secondary_robot_asset_id !== null && <button type="button" className="border border-electric/60 px-3 py-2 text-xs font-bold uppercase text-electric" onClick={() => setDraft({ ...draft, robot_composition: { ...draft.robot_composition, mode: "free", target: "none", position_x: 30, position_y: 70, scale: 0.8 }, secondary_robot_composition: { ...(draft.secondary_robot_composition ?? defaultSecondComposition), mode: "free", target: "none", position_x: 70, position_y: 70, scale: 0.8 } })}>Place side by side</button>}
                </div>
                <RobotPlacementControls title="Robot 1" composition={draft.robot_composition} asset={selectedAsset} template={selectedTemplate} interactionTargets={interactionTargets} disabled={Boolean(isLocked)} onChange={(composition) => setDraft({ ...draft, robot_composition: composition })} />
                {draft.secondary_robot_asset_id !== null && <RobotPlacementControls title="Robot 2" composition={draft.secondary_robot_composition ?? defaultSecondComposition} asset={selectedSecondAsset} template={selectedTemplate} interactionTargets={interactionTargets} disabled={Boolean(isLocked)} initialPosition={{ x: 72, y: 72 }} onChange={(composition) => setDraft({ ...draft, secondary_robot_composition: composition })} />}
              </div>
            )}

            {!isLocked ? <div className="mt-5 flex flex-wrap gap-3"><button type="button" className="bg-acid px-4 py-2 text-xs font-bold uppercase text-white disabled:opacity-40" disabled={Boolean(busy)} onClick={() => void saveComposition()}>Save and refresh preview</button><button type="button" className="border border-electric/60 px-4 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40" disabled={Boolean(busy)} onClick={() => run("Approving visual", `/content/packages/${contentPackage.id}/visual/${concept.id}/approve`, { method: "POST" })}>Approve visual</button></div> : <p className="mt-5 text-sm text-paper/45">Approved visual v{concept.version} is immutable. Edit a copy to keep its poster copy and adjust the robots.</p>}
          </section>
          <section className="border border-white/10 bg-black/20 p-4"><div className="flex items-center justify-between gap-3"><div><p className="text-xs uppercase tracking-widest text-acid">Live render</p><h2 className="mt-1 font-display text-xl uppercase">Preview</h2></div><select aria-label="Poster size" className="border border-white/15 bg-ink px-2 py-2 text-xs text-paper" value={size} onChange={(event) => setSize(event.target.value as typeof size)}><option value="1080x1350">1080 × 1350</option><option value="1080x1080">1080 × 1080</option></select></div><button type="button" className="mt-3 text-xs font-bold uppercase text-electric" onClick={() => setMobilePreview(!mobilePreview)}>{mobilePreview ? "Show full preview" : "Check phone size"}</button>{previewUrl ? <img src={previewUrl} alt={`Poster preview for ${contentPackage.lesson.title}`} className={`mt-4 w-full border border-white/10 ${mobilePreview ? "mx-auto max-w-[360px]" : ""}`} /> : <div className="mt-4 aspect-[4/5] animate-pulse bg-white/5" />}<p className="mt-3 text-xs leading-5 text-paper/40">{mobilePreview ? "Phone-scale check: all poster copy should be readable without zooming." : "Preview is rendered by the same deterministic renderer used for export."}</p><div className="mt-4 border-t border-white/10 pt-4"><div className="flex items-center justify-between"><p className="text-xs font-bold uppercase tracking-widest text-paper/50">Template</p><span className="text-[10px] uppercase tracking-widest text-electric">Selected highlighted</span></div><div className="mt-2 grid grid-cols-3 gap-2">{templates.map((template) => { const isSelected = draft.template_id === template.id; return <button type="button" key={template.id} aria-pressed={isSelected} title={String(template.template_config_json.description ?? template.layout_type)} onClick={() => !isLocked && setDraft({ ...draft, template_id: template.id })} className={`relative min-h-14 border px-2 py-2 text-left text-[10px] font-bold uppercase leading-4 transition ${isSelected ? "border-electric bg-electric/15 text-paper ring-1 ring-electric shadow-[0_0_18px_rgba(87,217,255,0.2)]" : "border-white/10 text-paper/65"} ${isLocked ? "cursor-default" : "hover:border-electric/60 hover:text-paper"}`}>{isSelected && <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-electric" />}<span className="block pr-2">{template.name}</span>{isSelected && <span className="mt-1 block text-[9px] font-normal tracking-wide text-electric">Selected</span>}</button>; })}</div></div>{!isLatestConcept && <p className="mt-3 text-xs text-paper/50">This historical version is read-only, but you can export or download its exact PNG.</p>}<button type="button" className="mt-4 w-full bg-acid px-4 py-3 text-xs font-bold uppercase text-white disabled:opacity-40" disabled={Boolean(busy)} onClick={() => void exportPoster()}>{busy === "Exporting poster" ? "Exporting…" : `Export v${concept.version} PNG`}</button>{exported?.visual_concept_id === concept.id && <a className="mt-3 block text-center text-sm text-electric hover:text-white" href={exported.download_url}>Download {exported.size} PNG ↗</a>}</section>
        </div>
      )}
    </section>
  );
}

function templatePosition(template: PosterTemplate | undefined): { x: number; y: number } {
  if (template?.layout_type === "big_lesson") return { x: 50, y: 86 };
  if (template?.layout_type === "split_statement") return { x: 76, y: 55 };
  return { x: 74, y: 78 };
}

function RobotPlacementControls({
  title, composition, asset, template, interactionTargets, disabled, initialPosition, onChange,
}: {
  title: string;
  composition: RobotComposition;
  asset: Asset | undefined;
  template: PosterTemplate | undefined;
  interactionTargets: string[];
  disabled: boolean;
  initialPosition?: { x: number; y: number };
  onChange: (composition: RobotComposition) => void;
}) {
  const initial = initialPosition ?? templatePosition(template);
  const x = composition.mode === "free" ? composition.position_x ?? initial.x : initial.x;
  const y = composition.mode === "free" ? composition.position_y ?? initial.y : initial.y;
  const freePosition = (changes: Partial<RobotComposition>) => onChange({
    ...composition, mode: "free", target: "none", position_x: x, position_y: y, ...changes,
  });
  const appearance = (changes: Partial<RobotComposition>) => onChange(
    composition.mode === "none"
      ? { ...composition, mode: "free", target: "none", position_x: x, position_y: y, ...changes }
      : { ...composition, ...changes },
  );
  const hasTarget = !["none", "free"].includes(composition.mode);

  return (
    <div className="border border-electric/25 bg-electric/5 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-bold uppercase text-paper">{title} <span className="ml-2 font-normal normal-case text-paper/50">{asset?.name ?? "Choose artwork"}</span></p>
        <span className="text-xs text-paper/45">{composition.mode === "free" ? "Free placement" : composition.mode === "none" ? "Template placement" : `${composition.mode} interaction`}</span>
      </div>
      {composition.mode !== "free" && <p className="mt-2 text-xs text-paper/45">Moving a position slider switches this robot to free placement.</p>}
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <label className="text-xs uppercase tracking-widest text-paper/60">Horizontal · {x}%<input aria-label={`${title} horizontal position`} type="range" min="15" max="85" step="1" value={x} disabled={disabled} onChange={(event) => freePosition({ position_x: Number(event.target.value) })} className="mt-2 w-full accent-[#57d9ff]" /></label>
        <label className="text-xs uppercase tracking-widest text-paper/60">Vertical · {y}%<input aria-label={`${title} vertical position`} type="range" min="15" max="90" step="1" value={y} disabled={disabled} onChange={(event) => freePosition({ position_y: Number(event.target.value) })} className="mt-2 w-full accent-[#57d9ff]" /></label>
        <label className="text-xs uppercase tracking-widest text-paper/60">Size · {Math.round(composition.scale * 100)}%<input aria-label={`${title} size`} type="range" min="0.5" max="1.5" step="0.05" value={composition.scale} disabled={disabled} onChange={(event) => appearance({ scale: Number(event.target.value) })} className="mt-2 w-full accent-[#57d9ff]" /></label>
        <label className="text-xs uppercase tracking-widest text-paper/60">Tilt · {composition.rotation}°<input aria-label={`${title} tilt`} type="range" min="-8" max="8" step="1" value={composition.rotation} disabled={disabled} onChange={(event) => appearance({ rotation: Number(event.target.value) })} className="mt-2 w-full accent-[#57d9ff]" /></label>
      </div>
      <label className="mt-4 flex items-center gap-2 text-xs uppercase tracking-widest text-paper/60"><input aria-label={`Flip ${title.toLowerCase()}`} type="checkbox" checked={composition.flip} disabled={disabled || asset?.metadata_json.allow_flip === false} onChange={(event) => appearance({ flip: event.target.checked })} /> Flip artwork</label>
      <details className="mt-4 border-t border-white/10 pt-3">
        <summary className="cursor-pointer text-xs uppercase tracking-widest text-electric">Interaction options</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <label className="text-xs uppercase text-paper/50">Mode<select aria-label={`${title} interaction mode`} className={`${inputClass} mt-2`} value={composition.mode} disabled={disabled} onChange={(event) => { const mode = event.target.value as RobotComposition["mode"]; onChange({ ...composition, mode, target: mode === "none" || mode === "free" ? "none" : composition.target === "none" ? "motif" : composition.target, position_x: x, position_y: y }); }}>{interactionModes.map((mode) => <option key={mode} value={mode} disabled={mode === "point" && !supportsPoint(asset)}>{mode === "none" ? "Template default" : mode === "free" ? "Free placement" : mode}</option>)}</select></label>
          <label className="text-xs uppercase text-paper/50">Target<select aria-label={`${title} interaction target`} className={`${inputClass} mt-2`} value={interactionTargets.includes(composition.target) ? composition.target : "motif"} disabled={disabled || !hasTarget} onChange={(event) => onChange({ ...composition, target: event.target.value })}>{interactionTargets.map((target) => <option key={target} value={target}>{target}</option>)}</select></label>
          <label className="text-xs uppercase text-paper/50">Side<select aria-label={`${title} interaction side`} className={`${inputClass} mt-2`} value={composition.side} disabled={disabled || !hasTarget} onChange={(event) => onChange({ ...composition, side: event.target.value as RobotComposition["side"] })}><option value="left">left</option><option value="right">right</option><option value="center">asset preference</option></select></label>
          {hasTarget && <><label className="text-xs uppercase text-paper/50">Fine X offset<input aria-label={`${title} X offset`} type="number" min="-360" max="360" className={`${inputClass} mt-2`} value={composition.offset_x} disabled={disabled} onChange={(event) => onChange({ ...composition, offset_x: Number(event.target.value) })} /></label><label className="text-xs uppercase text-paper/50">Fine Y offset<input aria-label={`${title} Y offset`} type="number" min="-360" max="360" className={`${inputClass} mt-2`} value={composition.offset_y} disabled={disabled} onChange={(event) => onChange({ ...composition, offset_y: Number(event.target.value) })} /></label></>}
        </div>
      </details>
    </div>
  );
}
