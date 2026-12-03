import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { ContentPackage, Publication } from "../types/content";
import type { PosterExport } from "../types/visual";

const statusTone: Record<ContentPackage["status"], string> = {
  drafting: "border-white/20 text-paper/60",
  approved: "border-electric/50 text-electric",
  ready: "border-acid/50 text-acid",
  published: "border-mint/50 text-mint",
};

export function FinalPackagePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const packageId = searchParams.get("package");
  const [packages, setPackages] = useState<ContentPackage[]>([]);
  const [contentPackage, setContentPackage] = useState<ContentPackage | null>(null);
  const [platform, setPlatform] = useState<Publication["platform"]>("linkedin");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const summaries = await apiRequest<ContentPackage[]>("/content/packages");
    setPackages(summaries);
    if (packageId) setContentPackage(await apiRequest<ContentPackage>(`/content/packages/${packageId}`));
  }, [packageId]);

  useEffect(() => { void load().catch((reason: Error) => setError(reason.message)); }, [load]);

  const latestBrief = useMemo(() => contentPackage?.brief_versions.at(-1) ?? null, [contentPackage]);
  const approvedVisuals = useMemo(() => contentPackage?.visual_concepts.filter((item) => item.status === "approved") ?? [], [contentPackage]);
  const selectedVisual = useMemo(() => approvedVisuals.find((item) => item.id === contentPackage?.selected_visual_concept_id) ?? null, [approvedVisuals, contentPackage?.selected_visual_concept_id]);
  const selectedPoster = useMemo(() => contentPackage?.poster_exports.filter((item) => item.visual_concept_id === selectedVisual?.id).at(-1) ?? null, [contentPackage, selectedVisual]);

  async function run(label: string, path: string, options?: RequestInit) {
    setBusy(label); setError(null);
    try { setContentPackage(await apiRequest<ContentPackage>(path, options)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : `${label} failed.`); }
    finally { setBusy(null); }
  }

  async function savePublication() {
    if (!contentPackage || !url.trim()) return;
    await run("Saving publication", `/content/packages/${contentPackage.id}/publications`, {
      method: "POST", body: JSON.stringify({ platform, url: url.trim() }),
    });
    setUrl("");
  }

  async function selectFinalVisual(visualConceptId: number) {
    if (!contentPackage) return;
    await run("Selecting final visual", `/content/packages/${contentPackage.id}/selected-visual`, {
      method: "PATCH", body: JSON.stringify({ visual_concept_id: visualConceptId }),
    });
  }

  async function exportSelectedVisual() {
    if (!contentPackage || !selectedVisual) return;
    setBusy("Exporting final visual"); setError(null);
    try {
      const result = await apiRequest<PosterExport>(`/content/packages/${contentPackage.id}/poster/export`, {
        method: "POST", body: JSON.stringify({ size: "1080x1350", visual_concept_id: selectedVisual.id }),
      });
      setContentPackage((current) => current ? { ...current, poster_exports: [...current.poster_exports.filter((item) => item.id !== result.id), result] } : current);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Final visual export failed."); }
    finally { setBusy(null); }
  }

  if (!contentPackage) return <section>
    <PageHeader eyebrow="M6 · Final Package" title="Review the whole post." description="One deliberate place to check approved copy, the visual, and the export before it becomes Ready." />
    <ErrorBanner message={error} />
    <div className="mt-8 max-w-xl border border-white/10 bg-white/[0.02] p-6"><Field label="Content package"><select className={inputClass} value={packageId ?? ""} onChange={(event) => event.target.value && setSearchParams({ package: event.target.value })}><option value="">Choose a package</option>{packages.map((item) => <option key={item.id} value={item.id}>{item.lesson.title} · {item.status}</option>)}</select></Field><p className="mt-4 text-sm text-paper/45">Approve copy and the visual in their studios first, then return here to take the package across the finish line.</p></div>
  </section>;

  return <section>
    <PageHeader eyebrow="M6 · Final Package" title={contentPackage.lesson.title} description="Review the approved components together. Publishing stays manual: record the actual URL only after you publish on the platform." />
    <ErrorBanner message={error} />
    <div className="mt-6 flex flex-wrap items-center gap-3 text-sm"><Link className="text-electric hover:text-white" to={`/content-studio?seriesItem=${contentPackage.series_item?.id ?? ""}`}>Copy studio</Link><Link className="text-electric hover:text-white" to={`/visual-studio?package=${contentPackage.id}`}>Visual studio</Link><label className="ml-auto text-xs uppercase tracking-widest text-paper/45">Switch package<select aria-label="Switch final package" className={inputClass + " mt-2 block min-w-56"} value={contentPackage.id} onChange={(event) => setSearchParams({ package: event.target.value })}>{packages.map((item) => <option key={item.id} value={item.id}>{item.lesson.title} · {item.status}</option>)}</select></label><span className={`border px-3 py-1 text-xs font-bold uppercase ${statusTone[contentPackage.status]}`}>{contentPackage.status}</span></div>
    <div className="mt-8 grid gap-6 xl:grid-cols-[minmax(0,1fr)_390px]">
      <div className="space-y-6">
        <section className="border border-white/10 bg-white/[0.02] p-6"><p className="text-xs font-bold uppercase tracking-widest text-acid">Approved brief</p>{latestBrief ? <div className="mt-4 grid gap-3 text-sm leading-6 text-paper/70">{Object.entries(latestBrief.content).map(([label, value]) => <p key={label}><span className="font-bold capitalize text-paper">{label.replaceAll("_", " ")}: </span>{value}</p>)}</div> : <p className="mt-3 text-sm text-paper/45">No brief yet.</p>}</section>
        <section className="border border-white/10 bg-white/[0.02] p-6"><p className="text-xs font-bold uppercase tracking-widest text-acid">Platform copy</p><div className="mt-4 grid gap-4 lg:grid-cols-2">{(["linkedin", "x"] as const).map((name) => { const draft = contentPackage.draft_versions.filter((item) => item.platform === name).at(-1); return <article key={name} className="border border-white/10 p-4"><p className="text-xs font-bold uppercase text-electric">{name} · {draft?.status ?? "missing"}</p><h3 className="mt-3 font-medium text-paper">{draft?.content.title}</h3><p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-paper/65">{draft?.content.body ?? "No draft yet."}</p></article>; })}</div></section>
        <section className="border border-white/10 bg-white/[0.02] p-6"><p className="text-xs font-bold uppercase tracking-widest text-acid">Manual publication</p><p className="mt-2 text-sm text-paper/50">Add a live post URL after it has been manually published. The app never publishes for you.</p>{contentPackage.publications.length > 0 && <ul className="mt-4 space-y-2 text-sm">{contentPackage.publications.map((item) => <li key={item.id}><span className="mr-2 uppercase text-paper/45">{item.platform}</span><a className="text-electric hover:text-white" href={item.url} target="_blank" rel="noreferrer">{item.url}</a></li>)}</ul>}{["ready", "published"].includes(contentPackage.status) && <div className="mt-5 grid gap-3 sm:grid-cols-[140px_1fr_auto]"><select className={inputClass} value={platform} onChange={(event) => setPlatform(event.target.value as Publication["platform"])}><option value="linkedin">LinkedIn</option><option value="x">X</option></select><input className={inputClass} value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://…" /><button type="button" className="border border-electric/60 px-4 text-xs font-bold uppercase text-electric disabled:opacity-40" disabled={Boolean(busy) || !url.trim()} onClick={() => void savePublication()}>Save URL</button></div>}</section>
      </div>
      <aside className="border border-white/10 bg-black/20 p-4"><p className="text-xs font-bold uppercase tracking-widest text-acid">Final visual</p><label className="mt-4 block text-xs uppercase tracking-widest text-paper/50">Selected approved version<select className={`${inputClass} mt-2`} value={contentPackage.selected_visual_concept_id ?? ""} disabled={Boolean(busy) || contentPackage.status !== "drafting"} onChange={(event) => event.target.value && void selectFinalVisual(Number(event.target.value))}><option value="">Choose an approved visual</option>{approvedVisuals.map((visual) => <option key={visual.id} value={visual.id}>V{visual.version} · approved</option>)}</select></label>{selectedPoster ? <><img className="mt-4 w-full border border-white/10" src={selectedPoster.download_url} alt={`Poster for ${contentPackage.lesson.title}`} /><a className="mt-3 block text-center text-sm text-electric hover:text-white" href={selectedPoster.download_url}>Download V{selectedVisual?.version} PNG ↗</a></> : selectedVisual ? <div className="mt-4 border border-white/10 p-4"><p className="text-sm leading-6 text-paper/55">V{selectedVisual.version} is selected. Create its PNG to include it in this final package.</p><button type="button" className="mt-3 w-full border border-electric/60 px-4 py-3 text-xs font-bold uppercase text-electric disabled:opacity-40" disabled={Boolean(busy)} onClick={() => void exportSelectedVisual()}>{busy === "Exporting final visual" ? "Exporting…" : `Export V${selectedVisual.version} PNG`}</button></div> : <p className="mt-4 text-sm text-paper/45">Choose an approved visual to include it here.</p>}<div className="mt-6 space-y-3"><button type="button" className="w-full border border-electric/60 px-4 py-3 text-xs font-bold uppercase text-electric disabled:opacity-40" disabled={Boolean(busy) || contentPackage.status === "approved" || contentPackage.status === "ready" || contentPackage.status === "published"} onClick={() => void run("Approving package", `/content/packages/${contentPackage.id}/approve`, { method: "POST" })}>Approve package</button><button type="button" className="w-full bg-acid px-4 py-3 text-xs font-bold uppercase text-white disabled:opacity-40" disabled={Boolean(busy) || contentPackage.status !== "approved"} onClick={() => void run("Marking Ready", `/content/packages/${contentPackage.id}/ready`, { method: "POST" })}>Mark Ready</button><button type="button" className="w-full border border-mint/60 px-4 py-3 text-xs font-bold uppercase text-mint disabled:opacity-40" disabled={Boolean(busy) || contentPackage.status !== "ready" || contentPackage.publications.length === 0} onClick={() => void run("Marking Published", `/content/packages/${contentPackage.id}/publish`, { method: "POST" })}>Mark Published</button></div></aside>
    </div>
  </section>;
}
