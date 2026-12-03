import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, Field, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { Experience } from "../types/experience";
import type { ExperienceLibraryItem } from "../types/experienceContent";

const packageStatuses = ["drafting", "approved", "ready", "published"] as const;
const completedPackageStatuses = new Set(["approved", "ready", "published"]);

function isComplete(item: ExperienceLibraryItem) {
  return item.packages.length > 0 && item.packages.every((packageItem) => completedPackageStatuses.has(packageItem.status));
}

export function ExperiencesPage() {
  const [items, setItems] = useState<ExperienceLibraryItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [query, setQuery] = useState("");
  const [recordStatus, setRecordStatus] = useState("");
  const [project, setProject] = useState("");
  const [category, setCategory] = useState("");
  const [evidenceStrength, setEvidenceStrength] = useState("");
  const [packageStatus, setPackageStatus] = useState("");
  const [expandedIds, setExpandedIds] = useState<Set<number>>(() => new Set());

  async function load() {
    try {
      setItems(await apiRequest<ExperienceLibraryItem[]>("/experiences/library"));
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load Experiences.");
    }
  }

  useEffect(() => { void load(); }, []);

  async function create(event: FormEvent) {
    event.preventDefault();
    try {
      const item = await apiRequest<Experience>("/experiences", {
        method: "POST",
        body: JSON.stringify({ title }),
      });
      setTitle("");
      location.assign(`/experiences/${item.id}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create Experience.");
    }
  }

  async function toggleArchive(item: ExperienceLibraryItem) {
    const action = item.status === "archived" ? "restore" : "archive";
    try {
      await apiRequest(`/experiences/${item.id}/${action}`, { method: "POST" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update Experience status.");
    }
  }

  function toggleExpanded(id: number) {
    setExpandedIds((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const filtered = items.filter((item) => {
    const searchText = `${item.title} ${item.summary ?? ""} ${item.project ?? ""} ${item.category ?? ""}`.toLowerCase();
    return (!query || searchText.includes(query.toLowerCase()))
      && (!recordStatus || item.status === recordStatus)
      && (!project || item.project === project)
      && (!category || item.category === category)
      && (!evidenceStrength || item.evidence_strength === evidenceStrength)
      && (!packageStatus || item.packages.some((packageItem) => packageItem.status === packageStatus));
  });
  const projects = [...new Set(items.map((item) => item.project).filter((value): value is string => Boolean(value)))].sort();
  const categories = [...new Set(items.map((item) => item.category).filter((value): value is string => Boolean(value)))].sort();

  return <section>
    <PageHeader eyebrow="M7.4 · Experience Library" title="Experiences" description="Browse source-backed accounts, their package readiness and manual publication links." />
    <ErrorBanner message={error} />
    <form onSubmit={create} className="mt-6 flex flex-wrap items-end gap-3">
      <Field label="New experience"><input required className={inputClass} value={title} onChange={(event) => setTitle(event.target.value)} /></Field>
      <button className="bg-acid px-4 py-3 text-sm font-bold uppercase">Create</button>
    </form>

    <div className="mt-8 grid gap-3 md:grid-cols-3 xl:grid-cols-6">
      <Field label="Search"><input className={inputClass} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Title, project or summary" /></Field>
      <Field label="Record status"><select className={inputClass} value={recordStatus} onChange={(event) => setRecordStatus(event.target.value)}><option value="">All records</option><option value="draft">Draft</option><option value="active">Active</option><option value="archived">Archived</option></select></Field>
      <Field label="Project"><select className={inputClass} value={project} onChange={(event) => setProject(event.target.value)}><option value="">All projects</option>{projects.map((value) => <option key={value}>{value}</option>)}</select></Field>
      <Field label="Category"><select className={inputClass} value={category} onChange={(event) => setCategory(event.target.value)}><option value="">All categories</option>{categories.map((value) => <option key={value}>{value}</option>)}</select></Field>
      <Field label="Evidence completeness"><select className={inputClass} value={evidenceStrength} onChange={(event) => setEvidenceStrength(event.target.value)}><option value="">All evidence states</option><option value="recorded">Evidence recorded</option><option value="needs_supporting_evidence">Needs supporting evidence</option><option value="needs_personal_clarification">Needs personal clarification</option></select></Field>
      <Field label="Package status"><select className={inputClass} value={packageStatus} onChange={(event) => setPackageStatus(event.target.value)}><option value="">All package statuses</option>{packageStatuses.map((status) => <option key={status} value={status}>{status}</option>)}</select></Field>
    </div>
    <p className="mt-4 text-xs uppercase tracking-widest text-paper/45">{filtered.length} of {items.length} Experiences</p>

    <div className="mt-3 grid gap-3">
      {filtered.map((item) => {
        const expanded = expandedIds.has(item.id);
        const complete = isComplete(item);

        return <article key={item.id} className="border border-white/10">
          <div className="flex flex-wrap items-center gap-3 px-4 py-3">
            <button
              type="button"
              aria-expanded={expanded}
              aria-controls={`experience-details-${item.id}`}
              aria-label={`${expanded ? "Collapse" : "Expand"} ${item.title}`}
              className="flex min-w-0 flex-1 items-center gap-3 text-left"
              onClick={() => toggleExpanded(item.id)}
            >
              <span aria-hidden="true" className="w-4 shrink-0 text-center text-electric">{expanded ? "−" : "+"}</span>
              <span className="min-w-0 flex-1">
                <span title={item.title} className="block truncate font-display text-base uppercase hover:text-electric">{item.title}</span>
                <span className="mt-1 block truncate text-xs uppercase text-paper/45">{item.project || "No project"}{item.category ? ` · ${item.category}` : ""}</span>
              </span>
              <span className={complete
                ? "shrink-0 border border-mint/40 bg-mint/10 px-2.5 py-1 text-xs font-bold uppercase text-mint"
                : "shrink-0 border border-white/15 px-2.5 py-1 text-xs uppercase text-paper/65"}>
                {complete ? "Complete" : `Experience · ${item.status}`}
              </span>
              <span className="shrink-0 text-xs text-paper/45">{item.packages.length} {item.packages.length === 1 ? "package" : "packages"}</span>
            </button>
            <button type="button" className="border border-white/15 px-3 py-1.5 text-xs uppercase text-paper/65 hover:border-electric" onClick={() => void toggleArchive(item)}>{item.status === "archived" ? "Restore" : "Archive"}</button>
          </div>

          <div id={`experience-details-${item.id}`} hidden={!expanded} className="border-t border-white/10 px-4 py-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="max-w-3xl text-sm text-paper/65">{item.summary || "Draft experience"}</p>
                <p className="mt-2 text-xs uppercase text-paper/45">Experience record: {item.status} · {item.evidence_strength?.replaceAll("_", " ") || "Evidence not reviewed"}</p>
              </div>
              <Link to={`/experiences/${item.id}`} className="text-sm text-electric hover:text-white">Open experience →</Link>
            </div>

            <div className="mt-4 border-t border-white/10 pt-4">
              <p className="text-xs font-bold uppercase tracking-widest text-paper/45">Content packages</p>
              {item.packages.length ? <div className="mt-3 space-y-3">{item.packages.map((packageItem) => <div key={packageItem.id} className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="uppercase">{packageItem.format} · #{packageItem.id}</span>
                  <span className={completedPackageStatuses.has(packageItem.status)
                    ? "border border-mint/35 px-2 py-1 text-xs uppercase text-mint"
                    : "border border-white/15 px-2 py-1 text-xs uppercase text-paper/65"}>{packageItem.status}</span>
                  {packageItem.publications.map((publication) => <a key={publication.id} className="text-mint underline underline-offset-4" href={publication.url} target="_blank" rel="noreferrer">{publication.platform} post ↗</a>)}
                </div>
                <Link className="text-sm text-electric hover:text-white" to={`/experiences/${item.id}/studio?package=${packageItem.id}&stage=Package%20Review`}>Open package →</Link>
              </div>)}</div> : <p className="mt-3 text-sm text-paper/50">No content package yet. <Link className="text-electric" to={`/experiences/${item.id}/studio?stage=Format%20Selection`}>Create one in Experience Studio →</Link></p>}
            </div>
          </div>
        </article>;
      })}
      {!filtered.length && <p className="border border-white/10 p-6 text-sm text-paper/45">No Experiences match these filters.</p>}
    </div>
  </section>;
}
