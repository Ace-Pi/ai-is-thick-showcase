import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { ContentPlannerData, ContentScheduleEntry, SchedulePackageOption } from "../types/planner";

const button = "border border-electric/60 px-3 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40";

function localDate() {
  const today = new Date();
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
}

function optionKey(item: SchedulePackageOption) {
  return `${item.track}:${item.package_id}`;
}

function scheduledPackageUrl(item: ContentScheduleEntry) {
  return item.track === "personal_experience" && item.experience_id
    ? `/experiences/${item.experience_id}/studio?package=${item.package_id}&stage=Package%20Review`
    : `/final-package?package=${item.package_id}`;
}

export function ContentPlannerPage() {
  const [data, setData] = useState<ContentPlannerData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selection, setSelection] = useState("");
  const [plannedDate, setPlannedDate] = useState(localDate);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setData(await apiRequest<ContentPlannerData>("/content-planner"));
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load Content Planner.");
    }
  }

  useEffect(() => { void load(); }, []);

  async function schedule(event: FormEvent) {
    event.preventDefault();
    const option = data?.available_packages.find((item) => optionKey(item) === selection);
    if (!option) return;
    setBusy(true);
    try {
      await apiRequest("/content-planner/entries", {
        method: "POST",
        body: JSON.stringify({ track: option.track, package_id: option.package_id, planned_date: plannedDate, notes: notes || null }),
      });
      setSelection("");
      setNotes("");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not schedule this package.");
    } finally {
      setBusy(false);
    }
  }

  async function update(entry: ContentScheduleEntry, planned_date: string, nextNotes: string | null) {
    setBusy(true);
    try {
      await apiRequest(`/content-planner/entries/${entry.id}`, {
        method: "PATCH",
        body: JSON.stringify({ planned_date, notes: nextNotes }),
      });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update this schedule entry.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(entry: ContentScheduleEntry) {
    setBusy(true);
    try {
      await apiRequest(`/content-planner/entries/${entry.id}`, { method: "DELETE" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not remove this schedule entry.");
    } finally {
      setBusy(false);
    }
  }

  return <section>
    <PageHeader eyebrow="M7.4 · Shared planning" title="Content Planner" description="Choose a Ready package from either track, set your own cadence and keep manual publication history together." />
    <ErrorBanner message={error} />

    <form onSubmit={(event) => void schedule(event)} className="mt-8 grid items-end gap-3 border border-white/10 bg-white/[0.02] p-5 md:grid-cols-[minmax(0,2fr)_180px_minmax(180px,1fr)_auto]">
      <Field label="Ready package"><select aria-label="Ready package" required className={inputClass} value={selection} onChange={(event) => setSelection(event.target.value)}><option value="">Choose a package</option>{data?.available_packages.map((item) => <option key={optionKey(item)} value={optionKey(item)}>{item.track === "general_lesson" ? "General Lesson" : "Personal Experience"} · {item.title} · {item.format}</option>)}</select></Field>
      <Field label="Planned date"><input aria-label="Planned date" type="date" required className={inputClass} value={plannedDate} onChange={(event) => setPlannedDate(event.target.value)} /></Field>
      <Field label="Notes"><input aria-label="Schedule notes" className={inputClass} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Optional" /></Field>
      <button className="bg-acid px-4 py-3 text-xs font-bold uppercase text-white disabled:opacity-40" disabled={busy || !data?.available_packages.length}>Add to schedule</button>
    </form>
    {!data?.available_packages.length && <p className="mt-3 text-sm text-paper/50">No unscheduled Ready packages. Finish and mark a package Ready in its Studio to add it here.</p>}

    <section className="mt-10">
      <div className="flex flex-wrap items-end justify-between gap-3"><div><h2 className="font-display text-2xl uppercase">Schedule</h2><p className="mt-1 text-sm text-paper/50">Dates are set manually; there is no automatic posting cadence.</p></div><span className="text-xs uppercase text-paper/45">{data?.entries.length ?? 0} entries</span></div>
      <div className="mt-4 grid gap-3">{data?.entries.map((entry) => <ScheduleCard key={entry.id} entry={entry} disabled={busy} update={update} remove={remove} />)}
        {data && data.entries.length === 0 && <p className="border border-white/10 p-5 text-sm text-paper/50">Nothing scheduled yet. Ready packages will appear in the selector above.</p>}
      </div>
    </section>

    <section className="mt-10">
      <div className="flex flex-wrap items-end justify-between gap-3"><div><h2 className="font-display text-2xl uppercase">Publication history</h2><p className="mt-1 text-sm text-paper/50">Recorded links across General Lessons and Personal Experiences.</p></div><span className="text-xs uppercase text-paper/45">{data?.publications.length ?? 0} publications</span></div>
      <div className="mt-4 divide-y divide-white/10 border border-white/10">{data?.publications.map((item, index) => <article key={`${item.track}-${item.package_id}-${item.platform}-${item.published_at}-${index}`} className="flex flex-wrap items-center justify-between gap-3 p-4">
        <div><p className="font-bold">{item.title}</p><p className="mt-1 text-xs uppercase text-paper/45">{item.track === "general_lesson" ? "General Lesson" : "Personal Experience"} · {item.format} · {item.platform} · {new Date(item.published_at).toLocaleDateString()}</p></div>
        <a className="max-w-full break-all text-sm text-electric underline underline-offset-4" href={item.url} target="_blank" rel="noreferrer">Open published post ↗</a>
      </article>)}
        {data && data.publications.length === 0 && <p className="p-5 text-sm text-paper/50">No manual publication URLs recorded yet.</p>}
      </div>
    </section>
  </section>;
}

function ScheduleCard({ entry, disabled, update, remove }: {
  entry: ContentScheduleEntry;
  disabled: boolean;
  update: (entry: ContentScheduleEntry, plannedDate: string, notes: string | null) => Promise<void>;
  remove: (entry: ContentScheduleEntry) => Promise<void>;
}) {
  const [plannedDate, setPlannedDate] = useState(entry.planned_date);
  const [notes, setNotes] = useState(entry.notes ?? "");
  useEffect(() => { setPlannedDate(entry.planned_date); setNotes(entry.notes ?? ""); }, [entry.planned_date, entry.notes]);
  const isDirty = plannedDate !== entry.planned_date || notes !== (entry.notes ?? "");
  return <article className="grid gap-4 border border-white/10 bg-white/[0.02] p-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(160px,.7fr)_180px_minmax(180px,1fr)_auto] lg:items-center">
    <div><Link className="font-bold hover:text-electric" to={scheduledPackageUrl(entry)}>{entry.title}</Link><p className="mt-1 text-xs uppercase text-paper/45">{entry.track === "general_lesson" ? "General Lesson" : "Personal Experience"} · {entry.format} · Package {entry.package_status}</p></div>
    <span className={`w-fit border px-2 py-1 text-xs uppercase ${entry.status === "published" ? "border-mint/40 text-mint" : "border-electric/30 text-electric"}`}>{entry.status}</span>
    <Field label="Planned date"><input aria-label={`Date for ${entry.title}`} type="date" className={inputClass} value={plannedDate} disabled={entry.status !== "planned" || disabled} onChange={(event) => setPlannedDate(event.target.value)} /></Field>
    <Field label="Notes"><input aria-label={`Notes for ${entry.title}`} className={inputClass} value={notes} disabled={entry.status !== "planned" || disabled} onChange={(event) => setNotes(event.target.value)} /></Field>
    <div className="flex gap-2"><button className={button} disabled={disabled || entry.status !== "planned" || !plannedDate || !isDirty} onClick={() => void update(entry, plannedDate, notes || null)}>Save</button><button className="border border-red-400/40 px-3 py-2 text-xs uppercase text-red-200 disabled:opacity-40" disabled={disabled || entry.status !== "planned"} onClick={() => void remove(entry)}>Remove</button></div>
  </article>;
}
