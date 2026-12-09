import { categoryLabel } from "@/lib/audit";

/** Column chart of a count per day. Plain SVG: no chart library, so nothing extra to ship. */
export function DailyBars({ data }: { data: { date: string; count: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.count));
  const step = 10;
  const fmt = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });
  const middle = data[Math.floor(data.length / 2)];
  return (
    <figure className="flex flex-col gap-2">
      <div className="relative">
        <span className="absolute -top-1 left-0 text-[10px] text-zinc-400">{max}</span>
        <svg
          viewBox={`0 0 ${data.length * step} 100`}
          preserveAspectRatio="none"
          className="h-40 w-full text-foreground"
          role="img"
          aria-label={`Actions per day, ${data.length} days, peak ${max}`}
        >
          {[25, 50, 75].map((y) => (
            <line key={y} x1="0" x2={data.length * step} y1={y} y2={y} stroke="currentColor" strokeOpacity="0.08" strokeWidth="0.5" vectorEffect="non-scaling-stroke" />
          ))}
          {data.map((d, i) => {
            const h = d.count ? Math.max(4, (d.count / max) * 96) : 1.2;
            return (
              <rect
                key={d.date}
                x={i * step + 1.4}
                y={100 - h}
                width={step - 2.8}
                height={h}
                rx="1.2"
                className={d.count ? "fill-accent/80 transition hover:fill-accent" : "fill-zinc-400/25"}
              >
                <title>{`${fmt(d.date)}: ${d.count} action${d.count === 1 ? "" : "s"}`}</title>
              </rect>
            );
          })}
        </svg>
      </div>
      <figcaption className="flex justify-between text-xs text-zinc-500">
        <span>{fmt(data[0].date)}</span>
        <span>{fmt(middle.date)}</span>
        <span>{fmt(data[data.length - 1].date)}</span>
      </figcaption>
    </figure>
  );
}

const BAR_COLORS: Record<string, string> = {
  api: "bg-indigo-500",
  endpoint: "bg-sky-500",
  spec: "bg-cyan-500",
  authtest: "bg-amber-500",
  jwt: "bg-orange-500",
  finding: "bg-rose-500",
  member: "bg-violet-500",
  invitation: "bg-emerald-500",
  org: "bg-zinc-500",
};

/** Horizontal bars: one row per category, longest first. */
export function CategoryBars({ data }: { data: Record<string, number> }) {
  const rows = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...rows.map(([, n]) => n));
  if (!rows.length) return <p className="text-sm text-zinc-500">Nothing to show yet.</p>;
  return (
    <ul className="flex flex-col gap-3">
      {rows.map(([key, n]) => (
        <li key={key} className="flex flex-col gap-1">
          <div className="flex items-center justify-between text-sm">
            <span>{categoryLabel(key)}</span>
            <span className="font-medium tabular-nums">{n}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
            <div className={`h-full rounded-full ${BAR_COLORS[key] ?? "bg-accent"}`} style={{ width: `${(n / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
