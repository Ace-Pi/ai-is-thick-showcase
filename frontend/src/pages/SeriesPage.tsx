import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { Series, SeriesItemStatus } from "../types/knowledge";

export function SeriesPage() {
  const [series, setSeries] = useState<Series | null>(null);
  const [allSeries, setAllSeries] = useState<Series[]>([]);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    const values = await apiRequest<Series[]>("/series");
    setAllSeries(values);
    setSeries((current) => values.find((item) => item.id === current?.id) ?? values[0] ?? null);
  }, []);
  useEffect(() => { load().catch((requestError: Error) => setError(requestError.message)); }, [load]);

  async function move(itemId: number, direction: "up" | "down") {
    if (!series) return;
    try { setSeries(await apiRequest<Series>(`/series/${series.id}/items/${itemId}/move`, { method: "POST", body: JSON.stringify({ direction }) })); }
    catch (requestError) { setError(requestError instanceof Error ? requestError.message : "Series item could not be moved."); }
  }
  async function setStatus(itemId: number, status: SeriesItemStatus) {
    if (!series) return;
    try { await apiRequest(`/series/${series.id}/items/${itemId}`, { method: "PATCH", body: JSON.stringify({ status }) }); await load(); }
    catch (requestError) { setError(requestError instanceof Error ? requestError.message : "Series status could not be changed."); }
  }

  return (
    <section>
      <PageHeader eyebrow="M2 · Series planner" title={series?.name ?? "Series Planner"} description={series?.description ?? "Loading the seeded Season 1 plan…"} />
      <ErrorBanner message={error} />
      {allSeries.length > 1 && <div className="mt-6 max-w-md"><label className="text-xs uppercase tracking-widest text-paper/45">Switch series<select aria-label="Switch series" className={`${inputClass} mt-2`} value={series?.id ?? ""} onChange={(event) => setSeries(allSeries.find((item) => item.id === Number(event.target.value)) ?? null)}>{allSeries.map((item) => <option key={item.id} value={item.id}>{item.name} · Season {item.season}</option>)}</select></label></div>}
      {series && <div className="mt-8"><p className="text-xs uppercase tracking-[0.2em] text-paper/40">Season {series.season} · {series.items.length} items</p><div className="mt-4 space-y-2">{series.items.map((item, index) => <article key={item.id} className="grid items-center gap-4 border border-white/10 bg-white/[0.02] p-4 sm:grid-cols-[42px_1fr_150px_auto]"><span className="font-display text-2xl text-acid">{String(item.position).padStart(2, "0")}</span><div><Link to={`/lessons/${item.lesson.id}`} className="font-bold hover:text-electric">{item.working_title}</Link><p className="mt-1 text-xs text-paper/40">{item.lesson.category} · {item.lesson.project || "No project"}</p></div><select aria-label={`Status for ${item.working_title}`} value={item.status} onChange={(event) => setStatus(item.id, event.target.value as SeriesItemStatus)} className="border border-white/15 bg-ink px-2 py-2 text-sm"><option value="planned">Planned</option><option value="drafting">Drafting</option><option value="approved">Approved</option><option value="ready">Ready</option><option value="published">Published</option></select><div className="flex gap-2"><button aria-label={`Move ${item.working_title} up`} disabled={index === 0} onClick={() => move(item.id, "up")} className="border border-white/15 px-3 py-2 disabled:opacity-20">↑</button><button aria-label={`Move ${item.working_title} down`} disabled={index === series.items.length - 1} onClick={() => move(item.id, "down")} className="border border-white/15 px-3 py-2 disabled:opacity-20">↓</button><Link to={`/content-studio?seriesItem=${item.id}`} className="border border-acid/60 px-3 py-2 text-xs font-bold uppercase text-acid">Create</Link></div></article>)}</div></div>}
    </section>
  );
}
