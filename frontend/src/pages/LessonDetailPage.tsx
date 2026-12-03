import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { Evidence, LessonDetail, LessonList, LessonStructureSuggestion, Series, Source } from "../types/knowledge";

const narrativeFields = ["trying_to_do", "what_went_wrong", "what_tried", "what_fixed_it", "why_fix_worked", "what_learned", "where_used"] as const;
type LessonTab = "overview" | "narrative" | "evidence" | "uses";

export function LessonDetailPage() {
  const { lessonId } = useParams();
  const navigate = useNavigate();
  const [lesson, setLesson] = useState<LessonDetail | null>(null);
  const [lessons, setLessons] = useState<LessonList>({ items: [], total: 0 });
  const [sources, setSources] = useState<Source[]>([]);
  const [series, setSeries] = useState<Series[]>([]);
  const [tab, setTab] = useState<LessonTab>("overview");
  const [suggestion, setSuggestion] = useState<LessonStructureSuggestion | null>(null);
  const [selectedSeriesId, setSelectedSeriesId] = useState("");
  const [assisting, setAssisting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const load = useCallback(async () => {
    const [nextLesson, nextSources, nextSeries] = await Promise.all([
      apiRequest<LessonDetail>("/lessons/" + lessonId), apiRequest<Source[]>("/sources"), apiRequest<Series[]>("/series"),
    ]);
    setLesson(nextLesson); setSources(nextSources); setSeries(nextSeries);
  }, [lessonId]);
  useEffect(() => { load().catch((requestError: Error) => setError(requestError.message)); }, [load]);
  useEffect(() => {
    apiRequest<LessonList>("/lessons?limit=200").then(setLessons).catch((requestError: Error) => setError(requestError.message));
  }, []);
  useEffect(() => { setTab("overview"); setSuggestion(null); setMessage(null); }, [lessonId]);

  async function save() {
    if (!lesson) return;
    try {
      await apiRequest("/lessons/" + lesson.id, { method: "PATCH", body: JSON.stringify({
        title: lesson.title, summary: lesson.summary, category: lesson.category, project: lesson.project,
        content_potential: lesson.content_potential, trying_to_do: lesson.trying_to_do,
        what_went_wrong: lesson.what_went_wrong, what_tried: lesson.what_tried,
        what_fixed_it: lesson.what_fixed_it, why_fix_worked: lesson.why_fix_worked,
        what_learned: lesson.what_learned, where_used: lesson.where_used, tags: lesson.tags,
        evidence_strength: lesson.evidence_strength,
      }) });
      setMessage("Lesson saved."); await load();
    } catch (requestError) { setError(requestError instanceof Error ? requestError.message : "Lesson could not be saved."); }
  }
  async function toggleArchive() {
    if (!lesson) return;
    try { await apiRequest("/lessons/" + lesson.id + "/" + (lesson.status === "archived" ? "restore" : "archive"), { method: "POST" }); await load(); }
    catch (requestError) { setError(requestError instanceof Error ? requestError.message : "Lesson state could not be changed."); }
  }
  async function draftNarrative() {
    if (!lesson) return;
    setAssisting(true); setError(null);
    try { setSuggestion(await apiRequest<LessonStructureSuggestion>("/lessons/" + lesson.id + "/structure/generate", { method: "POST" })); }
    catch (requestError) { setError(requestError instanceof Error ? requestError.message : "AI could not draft the lesson fields."); }
    finally { setAssisting(false); }
  }
  function applyMissing() {
    if (!lesson || !suggestion) return;
    const next = { ...lesson };
    narrativeFields.forEach((field) => { if (!next[field] && suggestion[field]) next[field] = suggestion[field]; });
    setLesson(next); setMessage("AI suggestions applied to empty fields. Review and save when ready.");
  }
  async function addToSeries() {
    if (!lesson || !selectedSeriesId) return;
    try {
      await apiRequest("/series/" + selectedSeriesId + "/items", { method: "POST", body: JSON.stringify({ lesson_id: lesson.id, working_title: lesson.title }) });
      setSelectedSeriesId(""); await load();
    } catch (requestError) { setError(requestError instanceof Error ? requestError.message : "Lesson could not be added to the series."); }
  }
  if (!lesson) return <section><PageHeader eyebrow="M2 · Knowledge vault" title="Lesson" description="Loading structured lesson…" /><ErrorBanner message={error} /></section>;
  const usage = lesson.status === "archived" ? "Archived" : lesson.series_use_count ? "In use · " + lesson.series_use_count + " episode" + (lesson.series_use_count === 1 ? "" : "s") + " · " + lesson.series_count + " series" : "Unused";

  return <section>
    <Link to="/lessons" className="text-xs uppercase tracking-wider text-paper/45 hover:text-electric">← Back to lessons</Link>
    <PageHeader eyebrow={lesson.category + " · " + lesson.key} title={lesson.title} description={lesson.summary} />
    <ErrorBanner message={error} />
    {message && <p role="status" className="mt-6 border border-electric/30 bg-electric/10 p-3">{message}</p>}
    <div className="mt-8 flex gap-2 overflow-x-auto border-b border-white/10" role="tablist" aria-label="Lesson sections">
      {(["overview", "narrative", "evidence", "uses"] as LessonTab[]).map((value) => <button key={value} role="tab" aria-selected={tab === value} onClick={() => setTab(value)} className={"shrink-0 px-4 py-3 text-xs font-bold uppercase tracking-wider " + (tab === value ? "border-b-2 border-acid text-paper" : "text-paper/45 hover:text-paper")}>{value === "uses" ? "Episode uses (" + lesson.series_use_count + ")" : value === "evidence" ? "Evidence (" + lesson.evidence.length + ")" : value}</button>)}
    </div>
    {tab === "overview" && <Overview lesson={lesson} lessons={lessons} switchLesson={(id) => navigate("/lessons/" + id)} setLesson={setLesson} usage={usage} save={save} archive={toggleArchive} />}
    {tab === "narrative" && <Narrative lesson={lesson} setLesson={setLesson} assisting={assisting} suggestion={suggestion} draft={draftNarrative} apply={applyMissing} save={save} />}
    {tab === "evidence" && <EvidencePanel lesson={lesson} sources={sources} reload={load} onError={setError} />}
    {tab === "uses" && <Uses lesson={lesson} series={series} selected={selectedSeriesId} setSelected={setSelectedSeriesId} add={addToSeries} />}
  </section>;
}

function Overview({ lesson, lessons, switchLesson, setLesson, usage, save, archive }: { lesson: LessonDetail; lessons: LessonList; switchLesson: (id: number) => void; setLesson: (value: LessonDetail) => void; usage: string; save: () => Promise<void>; archive: () => Promise<void> }) {
  return <div className="mt-8 grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px]">
    <section className="border border-white/10 p-6"><p className="text-xs font-bold uppercase tracking-widest text-electric">Lesson overview</p><div className="mt-5 grid gap-4 md:grid-cols-2">
      <Field label="Lesson"><select aria-label="Switch lesson" className={inputClass} value={lesson.id} onChange={(event) => switchLesson(Number(event.target.value))}>{lessons.items.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></Field>
      <Field label="Category"><input className={inputClass} value={lesson.category} onChange={(event) => setLesson({ ...lesson, category: event.target.value })} /></Field>
      <Field label="Project"><input className={inputClass} value={lesson.project ?? ""} onChange={(event) => setLesson({ ...lesson, project: event.target.value || null })} /></Field>
      <Field label="Content potential"><select className={inputClass} value={lesson.content_potential} onChange={(event) => setLesson({ ...lesson, content_potential: event.target.value as LessonDetail["content_potential"] })}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></Field>
    </div><div className="mt-4"><Field label="Summary"><textarea className={inputClass + " min-h-28"} value={lesson.summary} onChange={(event) => setLesson({ ...lesson, summary: event.target.value })} /></Field></div><div className="mt-4"><Field label="Tags (comma separated)"><input className={inputClass} value={lesson.tags.join(", ")} onChange={(event) => setLesson({ ...lesson, tags: event.target.value.split(",").map((value) => value.trim()).filter(Boolean) })} /></Field></div><div className="mt-6 flex flex-wrap gap-3"><button type="button" onClick={() => void save()} className="bg-acid px-5 py-2.5 text-sm font-bold uppercase">Save overview</button><button type="button" onClick={() => void archive()} className="border border-white/20 px-5 py-2.5 text-sm uppercase">{lesson.status === "archived" ? "Restore" : "Archive"}</button></div></section>
    <aside className="h-fit border border-electric/25 bg-electric/5 p-6"><p className="text-xs font-bold uppercase tracking-widest text-electric">At a glance</p><p className="mt-4 text-lg font-bold text-paper">{usage}</p><dl className="mt-6 space-y-4 text-sm"><div><dt className="uppercase tracking-wider text-paper/40">Evidence</dt><dd className="mt-1 text-paper">{lesson.evidence.length} attached record{lesson.evidence.length === 1 ? "" : "s"}</dd></div><div><dt className="uppercase tracking-wider text-paper/40">Key</dt><dd className="mt-1 break-all text-paper/70">{lesson.key}</dd></div><div><dt className="uppercase tracking-wider text-paper/40">Next step</dt><dd className="mt-1 text-paper/70">Open Narrative for the full incident record.</dd></div></dl></aside>
  </div>;
}

function Narrative({ lesson, setLesson, assisting, suggestion, draft, apply, save }: { lesson: LessonDetail; setLesson: (value: LessonDetail) => void; assisting: boolean; suggestion: LessonStructureSuggestion | null; draft: () => Promise<void>; apply: () => void; save: () => Promise<void> }) {
  return <div className="mt-8 space-y-6"><section className="grid gap-4 border border-electric/25 bg-electric/5 p-5 lg:grid-cols-[1fr_auto] lg:items-center"><div><p className="text-xs font-bold uppercase tracking-widest text-electric">Narrative assistant</p><p className="mt-2 text-sm leading-6 text-paper/60">Draft only missing fields from attached evidence. Every suggestion needs an exact supporting quote and remains editable until saved.</p></div><button type="button" onClick={() => void draft()} disabled={assisting} className="border border-electric/60 px-4 py-3 text-xs font-bold uppercase text-electric disabled:opacity-40">{assisting ? "Drafting…" : "Draft missing fields"}</button>{suggestion && <div className="lg:col-span-2 border-t border-electric/20 pt-4 text-sm text-paper/60"><div className="flex flex-wrap items-center gap-3"><span>Source-backed suggestions are ready.</span><button type="button" onClick={apply} className="bg-electric px-4 py-2 text-xs font-bold uppercase text-ink">Apply to empty fields</button></div><details className="mt-3"><summary className="cursor-pointer text-xs font-bold uppercase tracking-widest text-electric">Review supporting quotes</summary>{narrativeFields.filter((field) => suggestion[field]).map((field) => <p key={field} className="mt-2 text-xs"><span className="mr-2 uppercase text-paper/45">{field.replaceAll("_", " ")}</span>{(suggestion.evidence_quotes[field] ?? []).map((quote) => <span key={quote} className="mr-2 rounded bg-black/30 px-2 py-1">“{quote}”</span>)}</p>)}</details></div>}</section>
    <section className="border border-white/10 p-6"><div className="grid gap-4 lg:grid-cols-2">{narrativeFields.map((field) => <Field key={field} label={field.replaceAll("_", " ")}><textarea className={inputClass + " min-h-32"} value={lesson[field] ?? ""} onChange={(event) => setLesson({ ...lesson, [field]: event.target.value || null })} /></Field>)}</div><div className="mt-6 flex justify-end"><button type="button" onClick={() => void save()} className="bg-acid px-5 py-2.5 text-sm font-bold uppercase">Save narrative</button></div></section>
  </div>;
}

function Uses({ lesson, series, selected, setSelected, add }: { lesson: LessonDetail; series: Series[]; selected: string; setSelected: (value: string) => void; add: () => Promise<void> }) {
  return <section className="mt-8 border border-white/10 p-6"><p className="text-xs font-bold uppercase tracking-widest text-electric">Episode uses</p><p className="mt-2 text-sm text-paper/60">Reuse this lesson wherever it supports an episode. Adding it again creates a separate episode slot; it does not replace an existing use.</p><div className="mt-5 flex flex-wrap gap-3"><select aria-label="Add lesson to series" className={inputClass + " max-w-sm"} value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Add this lesson to a series…</option>{series.map((record) => <option key={record.id} value={record.id}>{record.name} · Season {record.season}</option>)}</select><button type="button" onClick={() => void add()} disabled={!selected} className="border border-acid/60 px-4 py-2 text-xs font-bold uppercase text-acid disabled:opacity-40">Add episode</button></div><div className="mt-6 space-y-2">{lesson.series_uses.map((use) => <Link key={use.id} to="/series" className="flex flex-wrap gap-3 border border-white/10 p-4 text-sm hover:border-electric/40"><span className="text-acid">#{use.position}</span><span>{use.series_name} · Season {use.season}</span><span className="ml-auto uppercase text-paper/40">{use.status}</span></Link>)}{!lesson.series_uses.length && <p className="border border-dashed border-white/15 p-5 text-sm text-paper/45">This lesson is not linked to an episode yet.</p>}</div></section>;
}

function EvidencePanel({ lesson, sources, reload, onError }: { lesson: LessonDetail; sources: Source[]; reload: () => Promise<void>; onError: (value: string | null) => void }) {
  const [form, setForm] = useState({ type: "manual_note", title: "", source_id: "", reference: "", description: "", source_url: "", commit_sha: "", file_path: "" });
  async function create(event: FormEvent) { event.preventDefault(); try { await apiRequest("/lessons/" + lesson.id + "/evidence", { method: "POST", body: JSON.stringify({ ...form, source_id: form.source_id ? Number(form.source_id) : null }) }); setForm({ type: "manual_note", title: "", source_id: "", reference: "", description: "", source_url: "", commit_sha: "", file_path: "" }); await reload(); } catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Evidence could not be attached."); } }
  async function remove(evidence: Evidence) { try { await apiRequest("/lessons/" + lesson.id + "/evidence/" + evidence.id, { method: "DELETE" }); await reload(); } catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Evidence could not be removed."); } }
  return <section className="mt-8 grid gap-6 xl:grid-cols-[1fr_380px]"><div className="space-y-3">{lesson.evidence.map((evidence) => <article key={evidence.id} className="border border-white/10 p-5"><div className="flex gap-3"><div><p className="text-xs uppercase text-electric">{evidence.type.replaceAll("_", " ")}</p><h3 className="mt-1 font-bold">{evidence.title}</h3><p className="mt-2 whitespace-pre-line text-sm leading-6 text-paper/50">{evidence.description || evidence.reference || evidence.commit_sha || evidence.file_path || "No supporting detail"}</p></div><button onClick={() => void remove(evidence)} className="ml-auto h-fit text-xs uppercase text-paper/35 hover:text-red-300">Remove</button></div></article>)}{!lesson.evidence.length && <p className="border border-dashed border-white/15 p-5 text-sm text-paper/45">No evidence attached yet.</p>}</div><form onSubmit={create} className="h-fit border border-white/10 p-5"><h2 className="font-display text-xl uppercase">Attach evidence</h2><div className="mt-4 space-y-3"><Field label="Type"><select className={inputClass} value={form.type} onChange={(event) => setForm({ ...form, type: event.target.value })}>{["manual_note", "github_commit", "conversation", "document", "screenshot", "measurement"].map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></Field><Field label="Title"><input className={inputClass} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} required /></Field><Field label="Registered source"><select className={inputClass} value={form.source_id} onChange={(event) => setForm({ ...form, source_id: event.target.value })}><option value="">None</option>{sources.map((source) => <option key={source.id} value={source.id}>{source.name}</option>)}</select></Field>{(["reference", "description", "source_url", "commit_sha", "file_path"] as const).map((field) => <Field key={field} label={field.replaceAll("_", " ")}><input className={inputClass} value={form[field]} onChange={(event) => setForm({ ...form, [field]: event.target.value })} /></Field>)}</div><button className="mt-4 bg-acid px-4 py-2 text-sm font-bold uppercase">Attach</button></form></section>;
}
