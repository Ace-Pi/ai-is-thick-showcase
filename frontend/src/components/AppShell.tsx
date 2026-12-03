import { NavLink, Outlet, useLocation } from "react-router-dom";

const dashboardNavigation = [["Dashboard", "/"]] as const;

const standaloneNavigation = [
  ["Content Planner", "/content-planner"],
  ["Assets", "/assets"],
  ["Settings", "/settings"],
] as const;

const navigationGroups = [
  {
    label: "Lessons",
    path: "/lessons",
    routes: ["/lessons", "/series", "/content-studio", "/visual-studio", "/final-package", "/library"],
    links: [
      ["Series Planner", "/series"],
      ["Content Studio", "/content-studio"],
      ["Visual Studio", "/visual-studio"],
      ["Final Package", "/final-package"],
      ["Content Library", "/library"],
    ],
  },
  {
    label: "Experiences",
    path: "/experiences",
    routes: ["/experiences", "/experience-studio"],
    links: [["Experience Studio", "/experience-studio"]],
  },
] as const;

const mobileNavigation = [
  ...dashboardNavigation,
  ["Lessons", "/lessons"] as const,
  ...navigationGroups[0].links,
  ["Experiences", "/experiences"] as const,
  ...navigationGroups[1].links,
  ...standaloneNavigation,
];

function routeMatches(pathname: string, route: string) {
  return pathname === route || pathname.startsWith(`${route}/`);
}

function linkClass(isActive: boolean, layout = "block") {
  return `${layout} border-l-2 px-3 py-2 text-sm transition ${
    isActive
      ? "border-acid rounded-r-md bg-white/5 text-white"
      : "border-transparent text-paper/60 hover:text-paper"
  }`;
}

export function AppShell() {
  const { pathname } = useLocation();
  const activeGroup = navigationGroups.find((group) => group.routes.some((route) => routeMatches(pathname, route)))?.label;

  return (
    <div className="min-h-screen bg-ink text-paper">
      <header className="border-b border-white/10 px-5 py-4 lg:hidden">
        <span className="font-display text-lg uppercase">AI Is Thick</span>
      </header>
      <div className="mx-auto grid min-h-screen max-w-[1600px] lg:grid-cols-[260px_1fr]">
        <aside className="hidden border-r border-white/10 px-5 py-8 lg:block">
          <p className="font-display text-2xl uppercase leading-none">
            AI Is Thick
            <span className="mt-2 block text-xs tracking-[0.32em] text-acid">
              Content OS
            </span>
          </p>
          <nav aria-label="Primary" className="mt-10 space-y-1">
            {dashboardNavigation.map(([label, path]) => (
              <NavLink
                key={path}
                end
                to={path}
                className={({ isActive }) => linkClass(isActive)}
              >
                {label}
              </NavLink>
            ))}
            {navigationGroups.map((group) => {
              const isExpanded = activeGroup === group.label;
              return (
                <section key={group.path} aria-label={`${group.label} navigation`}>
                  <NavLink
                    to={group.path}
                    aria-expanded={isExpanded}
                    className={({ isActive }) => linkClass(isActive, "flex items-center justify-between")}
                  >
                    <span>{group.label}</span>
                    <span aria-hidden="true" className="text-xs text-paper/40">{isExpanded ? "⌄" : "›"}</span>
                  </NavLink>
                  {isExpanded && (
                    <div className="ml-3 border-l border-white/10 py-1 pl-2">
                      {group.links.map(([label, path]) => (
                        <NavLink
                          key={path}
                          to={path}
                          className={({ isActive }) => `${linkClass(isActive)} py-1.5 text-[13px]`}
                        >
                          {label}
                        </NavLink>
                      ))}
                    </div>
                  )}
                </section>
              );
            })}
            {standaloneNavigation.map(([label, path]) => (
              <NavLink
                key={path}
                to={path}
                className={({ isActive }) => linkClass(isActive)}
              >
                {label}
              </NavLink>
            ))}
          </nav>
        </aside>
        <main className="min-w-0 px-5 py-8 sm:px-8 lg:px-12 lg:py-10">
          <Outlet />
        </main>
      </div>
      <nav
        aria-label="Mobile primary"
        className="fixed inset-x-0 bottom-0 flex gap-2 overflow-x-auto border-t border-white/10 bg-ink/95 p-3 lg:hidden"
      >
        {mobileNavigation.map(([label, path]) => (
          <NavLink
            key={path}
            end={path === "/"}
            to={path}
            className="shrink-0 rounded-full border border-white/15 px-3 py-1.5 text-xs text-paper/70"
          >
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
