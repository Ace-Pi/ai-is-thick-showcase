import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import { storyFields, type ExperienceDetail } from "../types/experience";

export function ExperienceDetailPage() {
  const { experienceId } = useParams();
  const [item, setItem] = useState<ExperienceDetail | null>(null);
  const [lessons, setLessons] = useState<{ id: number; title: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [evidence, setEvidence] = useState({ type: "manual_note", title: "", description: "", reference: "", commit_sha: "" });
  const [lessonId, setLessonId] = useState("");
  const [relationship, setRelationship] = useState("demonstrates");
  const base = `/experiences/${experienceId}`;
  const load = useCallback(async () => {
    const detail = await apiRequest<ExperienceDetail>(`/experiences/${experienceId}`);
    setItem(detail);
  }, [experienceId]);
  useEffect(() => { setItem(null); setMessage(""); load().catch(e => setError(e.message)); }, [load]);
  useEffect(() => { apiRequest<{ items: { id: number; title: string }[] }>("/lessons?limit=200").then(x => setLessons(x.items)).catch(e => setError(e.message)); }, []);
  async function action(path: string, method: string, body?: unknown) {
    setBusy(true); setError(null); setMessage("");
    try { await apiRequest(path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) }); await load(); setMessage("Changes saved."); }
    catch (e) { setError(e instanceof Error ? e.message : "Changes could not be saved."); }
    finally { setBusy(false); }
  }
  if (!item) return <section><PageHeader eyebrow="Personal content" title="Experience" description="Loading experience…" /><ErrorBanner message={error} /></section>;
  function field(name: "title" | "project" | "category" | "summary" | typeof storyFields[number], label: string) {
    return <Field key={name} label={label}><textarea aria-label={label} className={`${inputClass} min-h-24`} value={item![name] ?? ""} onChange={e => setItem({ ...item!, [name]: e.target.value })} /></Field>;
  }
  const saveBody = Object.fromEntries(["title", "project", "category", "summary", "status", "evidence_strength", ...storyFields].map(k => [k, item[k as keyof ExperienceDetail]]));
  return <section>
    <Link to="/experiences" className="text-sm text-electric">← Experiences</Link>
    <PageHeader eyebrow={`${item.project ?? "Personal content"} · ${item.status}`} title={item.title} description={item.summary ?? "Complete the account at your own pace."} />
    <ErrorBanner message={error} />{message && <p role="status" className="mt-4 text-electric">{message}</p>}
    <fieldset disabled={busy} className="mt-8 space-y-8">
      <section className="border border-white/10 p-5"><h2 className="font-display text-xl uppercase">Overview</h2><div className="mt-4 grid gap-4 md:grid-cols-2">{field("title", "Title")}{field("project", "Project")}{field("category", "Category")}{field("summary", "Summary")}</div><div className="mt-4 flex gap-3"><button onClick={() => void action(base, "PATCH", saveBody)} className="bg-acid px-4 py-2">Save experience</button><button onClick={() => void action(`${base}/${item.status === "archived" ? "restore" : "archive"}`, "POST")} className="border border-white/20 px-4 py-2">{item.status === "archived" ? "Restore" : "Archive"}</button></div></section>
      <section className="border border-white/10 p-5"><h2 className="font-display text-xl uppercase">The Story</h2><div className="mt-4 grid gap-4 md:grid-cols-2">{storyFields.map(name => field(name, name.replaceAll("_", " ")))}</div><button className="mt-4 bg-acid px-4 py-2" onClick={() => void action(base, "PATCH", saveBody)}>Save story</button></section>
      <section className="border border-white/10 p-5"><h2 className="font-display text-xl uppercase">Evidence</h2>{item.evidence.map(x => <article key={x.id} className="mt-4 border-b border-white/10 pb-4"><h3>{x.title}</h3><p className="whitespace-pre-wrap text-sm text-paper/60">{x.description}</p><p className="text-xs text-paper/50">{x.reference} {x.commit_sha} {x.file_path}</p><button className="mt-2 text-electric" onClick={() => void action(`${base}/evidence/${x.id}`, "DELETE")}>Remove evidence</button></article>)}<form className="mt-4 space-y-3" onSubmit={e => { e.preventDefault(); void action(`${base}/evidence`, "POST", evidence); }}><select aria-label="Evidence type" className={inputClass} value={evidence.type} onChange={e => setEvidence({ ...evidence, type: e.target.value })}>{["manual_note", "github_commit", "screenshot", "image", "video", "log", "document", "conversation"].map(x => <option key={x}>{x}</option>)}</select>{(["title", "description", "reference", "commit_sha"] as const).map(k => <input key={k} aria-label={`Evidence ${k}`} required={k === "title"} className={inputClass} placeholder={k.replaceAll("_", " ")} value={evidence[k]} onChange={e => setEvidence({ ...evidence, [k]: e.target.value })} />)}<button className="border border-electric px-4 py-2">Add evidence</button></form></section>
      <section className="border border-white/10 p-5"><h2 className="font-display text-xl uppercase">Related General Lessons</h2>{item.lesson_links.map(x => <div key={x.id} className="mt-3 flex gap-4"><Link to={`/lessons/${x.lesson_id}`} className="text-electric">{lessons.find(l => l.id === x.lesson_id)?.title ?? `Lesson ${x.lesson_id}`}</Link><span>{x.relationship_type}</span><button onClick={() => void action(`${base}/lesson-links/${x.id}`, "DELETE")}>Remove link</button></div>)}<form className="mt-4 flex flex-wrap gap-3" onSubmit={e => { e.preventDefault(); void action(`${base}/lesson-links`, "POST", { lesson_id: Number(lessonId), relationship_type: relationship }); }}><select required aria-label="General Lesson" className={inputClass} value={lessonId} onChange={e => setLessonId(e.target.value)}><option value="">Choose a Lesson</option>{lessons.map(x => <option key={x.id} value={x.id}>{x.title}</option>)}</select><select aria-label="Relationship" className={inputClass} value={relationship} onChange={e => setRelationship(e.target.value)}>{["demonstrates", "supports", "expands"].map(x => <option key={x}>{x}</option>)}</select><button className="border border-electric px-4 py-2">Add Lesson link</button></form></section>
      <section className="border border-white/10 p-5"><h2 className="font-display text-xl uppercase">Content Packages</h2><p className="mt-3 text-paper/60">Create or resume captions and poster packages in Experience Studio.</p><Link className="mt-4 inline-block text-electric" to={`/experiences/${experienceId}/studio`}>Open Experience Studio →</Link></section>
    </fieldset>
  </section>;
}
