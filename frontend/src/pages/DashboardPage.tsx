import { useEffect, useState } from "react";

import { apiRequest } from "../api/client";
import { PageHeader } from "../components/PageHeader";
import { Link } from "react-router-dom";
import type { DashboardSummary } from "../types/knowledge";

export function DashboardPage() {
  const [status, setStatus] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<DashboardSummary>("/series/dashboard")
      .then(setStatus)
      .catch((requestError: Error) => setError(requestError.message));
  }, []);

  const cards = [
    ["Lessons", status?.lesson_count ?? "—"],
    ["Unused", status?.unused_lessons ?? "—"],
    ["Drafts", status?.drafts ?? "—"],
    ["Ready", status?.ready ?? "—"],
    ["Published", status?.published ?? "—"],
  ];
  const experienceCards = [
    ["Experiences", status?.total_experiences ?? "—"],
    ["Needs review", status?.experiences_needing_review ?? "—"],
    ["Ready posters", status?.ready_experience_posters ?? "—"],
    ["Ready carousels", status?.ready_experience_carousels ?? "—"],
    ["Published packages", status?.published_experience_packages ?? "—"],
  ];

  return (
    <section>
      <PageHeader
        eyebrow="Content OS · M7.4"
        title="Plan the next post."
        description="Track General Lesson and Personal Experience packages independently, with one shared schedule and publication history."
      />
      {error && (
        <div role="alert" className="mt-8 border border-red-400/40 bg-red-500/10 p-4 text-red-100">
          Backend unavailable: {error}
        </div>
      )}
      <h2 className="mt-10 font-display text-xl uppercase">General Lessons</h2>
      <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {cards.map(([label, value]) => (
          <div key={label} className="border border-white/10 bg-white/[0.035] p-5">
            <p className="text-xs uppercase tracking-[0.2em] text-paper/45">{label}</p>
            <p className="mt-4 font-display text-4xl uppercase text-electric">{value}</p>
          </div>
        ))}
      </div>
      <div className="mt-10 flex flex-wrap items-end justify-between gap-3"><div><h2 className="font-display text-xl uppercase">Personal Experiences</h2><p className="mt-1 text-sm text-paper/50">Source-backed accounts and their output package states.</p></div><Link className="text-sm text-electric hover:text-white" to="/experiences">Open Experience Library →</Link></div>
      <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {experienceCards.map(([label, value]) => <div key={label} className="border border-white/10 bg-white/[0.035] p-5"><p className="text-xs uppercase tracking-[0.2em] text-paper/45">{label}</p><p className="mt-4 font-display text-4xl uppercase text-electric">{value}</p></div>)}
      </div>
      <section className="mt-8 grid gap-4 lg:grid-cols-2">
        {status?.next_planned_post ? <Link to="/content-planner" className="border border-electric/30 bg-electric/5 p-5 hover:border-electric">
          <p className="text-xs uppercase tracking-wider text-electric">Next Planned Post · {status.next_planned_post.track === "general_lesson" ? "General Lesson" : "Personal Experience"} · {status.next_planned_post.planned_date}</p>
          <p className="mt-2 font-display text-2xl uppercase">{status.next_planned_post.title}</p>
          <p className="mt-1 text-sm text-paper/50">{status.next_planned_post.format} · Package #{status.next_planned_post.package_id}</p>
        </Link> : <Link to="/content-planner" className="border border-electric/30 p-5 hover:border-electric"><p className="text-xs uppercase tracking-wider text-electric">Next Planned Post</p><p className="mt-2 font-display text-xl uppercase">Nothing scheduled</p><p className="mt-1 text-sm text-paper/50">Open the shared Content Planner →</p></Link>}
        {status?.next_planned_item && <Link to="/series" className="border border-white/10 p-5 hover:border-electric"><p className="text-xs uppercase tracking-wider text-paper/50">Next Season 1 item · #{status.next_planned_item.position}</p><p className="mt-2 font-display text-xl uppercase">{status.next_planned_item.working_title}</p><p className="mt-1 text-sm text-electric">Open Series Planner →</p></Link>}
      </section>
    </section>
  );
}
