import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { Candidate, Lesson, LessonList, Source } from "../types/knowledge";

type Tab = "lessons" | "inbox" | "sources";

export function LessonsPage() {
  const [tab, setTab] = useState<Tab>("lessons");
  const [lessons, setLessons] = useState<LessonList>({ items: [], total: 0 });
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [project, setProject] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadLessons = useCallback(async () => {
    const params = new URLSearchParams();
    if (query) params.set("q", query);
    if (status) params.set("status", status);
    if (category) params.set("category", category);
    if (project) params.set("project", project);
    const result = await apiRequest<LessonList>(`/lessons?${params}`);
    setLessons(result);
  }, [query, status, category, project]);

  const loadCandidates = useCallback(async () => {
    setCandidates(await apiRequest<Candidate[]>("/lesson-candidates?status=pending"));
  }, []);

  const loadSources = useCallback(async () => {
    setSources(await apiRequest<Source[]>("/sources"));
  }, []);

  useEffect(() => {
    Promise.all([loadLessons(), loadCandidates(), loadSources()]).catch((requestError: Error) =>
      setError(requestError.message),
    );
  }, [loadLessons, loadCandidates, loadSources]);

  return (
    <section>
      <PageHeader
        eyebrow="M2 · Knowledge vault"
        title="Lessons"
        description="Keep approved lessons, unreviewed candidates and their source records separate and traceable."
      />
      <ErrorBanner message={error} />
      <div className="mt-8 flex gap-2 border-b border-white/10" role="tablist">
        {(["lessons", "inbox", "sources"] as Tab[]).map((value) => (
          <button
            key={value}
            role="tab"
            aria-selected={tab === value}
            onClick={() => setTab(value)}
            className={`px-4 py-3 text-sm font-bold uppercase tracking-wider ${tab === value ? "border-b-2 border-acid text-paper" : "text-paper/45"}`}
          >
            {value}{value === "inbox" ? ` (${candidates.length})` : ""}
          </button>
        ))}
      </div>
      {tab === "lessons" && (
        <LessonsPanel
          lessons={lessons}
          query={query}
          status={status}
          category={category}
          project={project}
          setQuery={setQuery}
          setStatus={setStatus}
          setCategory={setCategory}
          setProject={setProject}
          reload={() => loadLessons().catch((requestError: Error) => setError(requestError.message))}
          onError={setError}
        />
      )}
      {tab === "inbox" && (
        <InboxPanel candidates={candidates} reload={loadCandidates} onError={setError} />
      )}
      {tab === "sources" && (
        <SourcesPanel sources={sources} reload={loadSources} onError={setError} />
      )}
    </section>
  );
}

function LessonsPanel({
  lessons,
  query,
  status,
  category,
  project,
  setQuery,
  setStatus,
  setCategory,
  setProject,
  reload,
  onError,
}: {
  lessons: LessonList;
  query: string;
  status: string;
  category: string;
  project: string;
  setQuery: (value: string) => void;
  setStatus: (value: string) => void;
  setCategory: (value: string) => void;
  setProject: (value: string) => void;
  reload: () => void;
  onError: (value: string | null) => void;
}) {
  const [form, setForm] = useState({ title: "", summary: "", category: "", project: "" });

  async function create(event: FormEvent) {
    event.preventDefault();
    try {
      await apiRequest<Lesson>("/lessons", {
        method: "POST",
        body: JSON.stringify({ ...form, project: form.project || null }),
      });
      setForm({ title: "", summary: "", category: "", project: "" });
      reload();
    } catch (requestError) {
      onError(requestError instanceof Error ? requestError.message : "Lesson could not be created.");
    }
  }

  return (
    <div className="mt-8 grid gap-8 xl:grid-cols-[1fr_360px]">
      <div>
        <form onSubmit={(event) => { event.preventDefault(); reload(); }} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[1fr_150px_150px_150px_auto]">
          <input aria-label="Search lessons" className={inputClass} placeholder="Search lessons" value={query} onChange={(event) => setQuery(event.target.value)} />
          <select aria-label="Lesson status" className={inputClass} value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">Active lessons</option>
            <option value="unused">Unused</option>
            <option value="used">Used</option>
            <option value="archived">Archived</option>
          </select>
          <input aria-label="Lesson category" className={inputClass} placeholder="Category" value={category} onChange={(event) => setCategory(event.target.value)} />
          <input aria-label="Lesson project" className={inputClass} placeholder="Project" value={project} onChange={(event) => setProject(event.target.value)} />
          <button className="mt-2 border border-white/20 px-4 py-2 text-sm font-bold uppercase">Filter</button>
        </form>
        <p className="mt-5 text-xs uppercase tracking-wider text-paper/40">{lessons.total} lessons</p>
        <div className="mt-3 space-y-3">
          {lessons.items.map((lesson) => (
            <Link key={lesson.id} to={`/lessons/${lesson.id}`} className="block border border-white/10 bg-white/[0.025] p-5 transition hover:border-electric/50">
              <div className="flex flex-wrap items-center gap-2 text-xs uppercase tracking-wider text-paper/40">
                <span>{lesson.category}</span><span>·</span><span>{lesson.project || "No project"}</span><span>·</span><span>{lesson.series_use_count ? `${lesson.series_use_count} episode${lesson.series_use_count === 1 ? "" : "s"} across ${lesson.series_count} ${lesson.series_count === 1 ? "series" : "series"}` : "Not in a series"}</span><span className="ml-auto text-acid">{lesson.status}</span>
              </div>
              <h2 className="mt-3 font-display text-xl uppercase">{lesson.title}</h2>
              <p className="mt-2 line-clamp-2 text-sm leading-6 text-paper/55">{lesson.summary}</p>
            </Link>
          ))}
        </div>
      </div>
      <form onSubmit={create} className="h-fit border border-white/10 bg-white/[0.025] p-5">
        <h2 className="font-display text-xl uppercase">Create approved lesson</h2>
        <div className="mt-5 space-y-4">
          {(["title", "summary", "category", "project"] as const).map((key) => (
            <Field key={key} label={key}>
              {key === "summary" ? (
                <textarea className={`${inputClass} min-h-24`} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} required />
              ) : (
                <input className={inputClass} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} required={key !== "project"} />
              )}
            </Field>
          ))}
        </div>
        <button className="mt-5 bg-acid px-4 py-2 text-sm font-bold uppercase">Add to vault</button>
      </form>
    </div>
  );
}

function InboxPanel({ candidates, reload, onError }: { candidates: Candidate[]; reload: () => Promise<void>; onError: (value: string | null) => void }) {
  const [roughText, setRoughText] = useState("");
  const [extracting, setExtracting] = useState(false);
  async function capture(event: FormEvent) {
    event.preventDefault();
    try {
      await apiRequest("/lesson-candidates", { method: "POST", body: JSON.stringify({ rough_text: roughText }) });
      setRoughText("");
      await reload();
    } catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Candidate could not be captured."); }
  }
  async function extract() {
    if (!roughText.trim()) return;
    setExtracting(true);
    try {
      await apiRequest("/ai/tasks/lesson-extraction", { method: "POST", body: JSON.stringify({ rough_text: roughText }) });
      setRoughText("");
      await reload();
    } catch (requestError) { onError(requestError instanceof Error ? requestError.message : "AI extraction failed. Capture manually or change the model."); }
    finally { setExtracting(false); }
  }
  return (
    <div className="mt-8">
      <form onSubmit={capture} className="border border-white/10 bg-white/[0.025] p-5">
        <Field label="Rough lesson note">
          <textarea className={`${inputClass} min-h-28`} value={roughText} onChange={(event) => setRoughText(event.target.value)} required />
        </Field>
        <p className="mt-2 text-xs text-paper/40">AI may structure the note, but nothing enters the vault until you accept it.</p>
        <div className="mt-4 flex flex-wrap gap-3"><button className="border border-white/20 px-4 py-2 text-sm font-bold uppercase">Capture manually</button><button type="button" onClick={extract} disabled={extracting || !roughText.trim()} className="bg-acid px-4 py-2 text-sm font-bold uppercase disabled:opacity-40">{extracting ? "Extracting…" : "Extract with AI"}</button></div>
      </form>
      <div className="mt-5 space-y-4">
        {candidates.map((candidate) => <CandidateCard key={candidate.id} candidate={candidate} reload={reload} onError={onError} />)}
        {!candidates.length && <p className="py-10 text-center text-paper/40">Inbox clear.</p>}
      </div>
    </div>
  );
}

function CandidateCard({ candidate, reload, onError }: { candidate: Candidate; reload: () => Promise<void>; onError: (value: string | null) => void }) {
  const suggestion = candidate.suggested_lesson_json ?? {};
  const [lesson, setLesson] = useState({
    title: String(suggestion.title ?? ""), summary: String(suggestion.summary ?? candidate.rough_text), category: String(suggestion.category ?? "uncategorized"), project: String(suggestion.project ?? ""),
  });
  async function accept() {
    try {
      await apiRequest(`/lesson-candidates/${candidate.id}/accept`, { method: "POST", body: JSON.stringify({ lesson: { ...lesson, project: lesson.project || null } }) });
      await reload();
    } catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Candidate could not be accepted."); }
  }
  async function dismiss() {
    try { await apiRequest(`/lesson-candidates/${candidate.id}/dismiss`, { method: "POST" }); await reload(); }
    catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Candidate could not be dismissed."); }
  }
  return (
    <article className="border border-white/10 p-5">
      <p className="text-sm leading-6 text-paper/60">{candidate.rough_text}</p>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        {(["title", "category", "project"] as const).map((key) => <input key={key} aria-label={`Candidate ${key}`} className={inputClass} placeholder={key} value={lesson[key]} onChange={(event) => setLesson({ ...lesson, [key]: event.target.value })} />)}
        <textarea aria-label="Candidate summary" className={`${inputClass} md:col-span-2`} value={lesson.summary} onChange={(event) => setLesson({ ...lesson, summary: event.target.value })} />
      </div>
      <div className="mt-4 flex gap-3"><button onClick={accept} className="bg-acid px-4 py-2 text-sm font-bold uppercase">Accept to vault</button><button onClick={dismiss} className="border border-white/20 px-4 py-2 text-sm uppercase">Dismiss</button></div>
    </article>
  );
}

function SourcesPanel({ sources, reload, onError }: { sources: Source[]; reload: () => Promise<void>; onError: (value: string | null) => void }) {
  const [form, setForm] = useState({ type: "manual", name: "", external_id: "" });
  async function create(event: FormEvent) {
    event.preventDefault();
    try { await apiRequest("/sources", { method: "POST", body: JSON.stringify({ ...form, external_id: form.external_id || null, metadata_json: {} }) }); setForm({ type: "manual", name: "", external_id: "" }); await reload(); }
    catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Source could not be created."); }
  }
  async function remove(id: number) {
    try { await apiRequest(`/sources/${id}`, { method: "DELETE" }); await reload(); }
    catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Source could not be removed."); }
  }
  return (
    <div className="mt-8 grid gap-8 xl:grid-cols-[1fr_360px]">
      <div className="space-y-3">{sources.map((source) => <SourceCard key={source.id} source={source} reload={reload} remove={remove} onError={onError} />)}</div>
      <form onSubmit={create} className="h-fit border border-white/10 p-5"><h2 className="font-display text-xl uppercase">Register source</h2><div className="mt-4 space-y-3">{(["type", "name", "external_id"] as const).map((key) => <Field key={key} label={key.replace("_", " ")}><input className={inputClass} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} required={key !== "external_id"} /></Field>)}</div><button className="mt-5 bg-acid px-4 py-2 text-sm font-bold uppercase">Add source</button></form>
    </div>
  );
}

function SourceCard({ source, reload, remove, onError }: { source: Source; reload: () => Promise<void>; remove: (id: number) => Promise<void>; onError: (value: string | null) => void }) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ type: source.type, name: source.name, external_id: source.external_id ?? "" });
  async function save() {
    try {
      await apiRequest(`/sources/${source.id}`, { method: "PATCH", body: JSON.stringify({ ...form, external_id: form.external_id || null }) });
      setEditing(false);
      await reload();
    } catch (requestError) { onError(requestError instanceof Error ? requestError.message : "Source could not be updated."); }
  }
  return (
    <article className="border border-white/10 p-5">
      {editing ? <div className="grid gap-3 sm:grid-cols-3">{(["type", "name", "external_id"] as const).map((key) => <input key={key} aria-label={`Edit source ${key}`} className={inputClass} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} />)}</div> : <div><p className="text-xs uppercase text-electric">{source.type}</p><h2 className="mt-1 font-display text-lg uppercase">{source.name}</h2><p className="mt-1 text-xs text-paper/40">{source.external_id || "Local/manual source"}</p></div>}
      <div className="mt-3 flex gap-3">{editing ? <><button onClick={save} className="text-xs font-bold uppercase text-electric">Save</button><button onClick={() => setEditing(false)} className="text-xs uppercase text-paper/40">Cancel</button></> : <button onClick={() => setEditing(true)} className="text-xs uppercase text-paper/50">Edit</button>}<button onClick={() => remove(source.id)} className="text-xs uppercase text-paper/40 hover:text-red-300">Remove</button></div>
    </article>
  );
}
