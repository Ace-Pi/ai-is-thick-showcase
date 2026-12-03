interface PageHeaderProps {
  eyebrow: string;
  title: string;
  description: string;
}

export function PageHeader({ eyebrow, title, description }: PageHeaderProps) {
  return (
    <header className="max-w-3xl">
      <p className="text-xs font-bold uppercase tracking-[0.28em] text-acid">
        {eyebrow}
      </p>
      <h1 className="mt-3 font-display text-4xl uppercase leading-[0.95] sm:text-6xl">
        {title}
      </h1>
      <p className="mt-5 max-w-2xl text-base leading-7 text-paper/65">{description}</p>
    </header>
  );
}
