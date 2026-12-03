import { PageHeader } from "../components/PageHeader";

interface PlaceholderPageProps {
  title: string;
  milestone: string;
  description: string;
}

export function PlaceholderPage({ title, milestone, description }: PlaceholderPageProps) {
  return (
    <section>
      <PageHeader eyebrow={`${milestone} · planned`} title={title} description={description} />
      <div className="mt-10 max-w-3xl border border-dashed border-white/20 bg-white/[0.025] p-8">
        <p className="font-display text-xl uppercase text-paper/80">Foundation route ready</p>
        <p className="mt-3 text-sm leading-6 text-paper/55">
          This screen is deliberately a placeholder in M1. Its workflow and controls will
          arrive in {milestone}.
        </p>
      </div>
    </section>
  );
}
