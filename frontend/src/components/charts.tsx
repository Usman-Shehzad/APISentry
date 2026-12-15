"use client";

import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Label, Pie, PieChart, XAxis, YAxis } from "recharts";
import { categoryLabel } from "@/lib/audit";
import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";

const fmtDay = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });

/** Column chart of a count per day. */
export function DailyBars({ data }: { data: { date: string; count: number }[] }) {
  const config = { count: { label: "Actions", color: "var(--chart-1)" } } satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="h-52 w-full">
      <BarChart data={data} margin={{ left: -20, right: 4, top: 8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickLine={false} axisLine={false} tickMargin={8} minTickGap={24} tickFormatter={fmtDay} />
        <YAxis tickLine={false} axisLine={false} allowDecimals={false} width={44} />
        <ChartTooltip
          cursor={{ fill: "var(--muted)", opacity: 0.4 }}
          content={<ChartTooltipContent labelFormatter={(_, p) => fmtDay(String(p?.[0]?.payload?.date))} />}
        />
        <Bar dataKey="count" fill="var(--color-count)" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

const CATEGORY_COLORS: Record<string, string> = {
  api: "#6366f1",
  endpoint: "#0ea5e9",
  spec: "#06b6d4",
  authtest: "#f59e0b",
  jwt: "#f97316",
  finding: "#f43f5e",
  member: "#8b5cf6",
  invitation: "#10b981",
  org: "#64748b",
};

/** Horizontal bars: one row per category, longest first. */
export function CategoryBars({ data }: { data: Record<string, number> }) {
  const rows = Object.entries(data)
    .sort((a, b) => b[1] - a[1])
    .map(([key, n]) => ({ key, label: categoryLabel(key), n }));
  if (!rows.length) return <p className="text-sm text-muted-foreground">Nothing to show yet.</p>;
  const config = { n: { label: "Actions", color: "var(--chart-1)" } } satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="w-full" style={{ height: rows.length * 44 + 16 }}>
      <BarChart data={rows} layout="vertical" margin={{ left: 0, right: 16 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <YAxis dataKey="label" type="category" tickLine={false} axisLine={false} width={120} />
        <XAxis type="number" hide allowDecimals={false} />
        <ChartTooltip cursor={{ fill: "var(--muted)", opacity: 0.4 }} content={<ChartTooltipContent hideLabel />} />
        <Bar dataKey="n" radius={4}>
          {rows.map((r) => (
            <Cell key={r.key} fill={CATEGORY_COLORS[r.key] ?? "var(--chart-1)"} />
          ))}
        </Bar>
      </BarChart>
    </ChartContainer>
  );
}

const SEVERITY_COLORS = {
  critical: "#ef4444",
  high: "#f97316",
  medium: "#f59e0b",
  low: "#0ea5e9",
  info: "#94a3b8",
} as const;

/** Donut of unresolved findings by severity, with the total in the middle. */
export function SeverityDonut({ counts }: { counts: Record<string, number> }) {
  const order = ["critical", "high", "medium", "low", "info"] as const;
  const rows = order.map((s) => ({ severity: s, count: counts[s] ?? 0, fill: SEVERITY_COLORS[s] }));
  const total = rows.reduce((n, r) => n + r.count, 0);
  const config = Object.fromEntries(
    order.map((s) => [s, { label: s.charAt(0).toUpperCase() + s.slice(1), color: SEVERITY_COLORS[s] }]),
  ) satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="mx-auto h-60 w-full max-w-sm">
      <PieChart>
        <ChartTooltip content={<ChartTooltipContent nameKey="severity" hideLabel />} />
        <Pie data={rows.filter((r) => r.count > 0)} dataKey="count" nameKey="severity" innerRadius={62} outerRadius={92} strokeWidth={3} paddingAngle={2}>
          <Label
            content={({ viewBox }) =>
              viewBox && "cx" in viewBox ? (
                <text x={viewBox.cx} y={viewBox.cy} textAnchor="middle" dominantBaseline="middle">
                  <tspan x={viewBox.cx} y={viewBox.cy} className="fill-foreground text-3xl font-semibold">
                    {total}
                  </tspan>
                  <tspan x={viewBox.cx} y={(viewBox.cy ?? 0) + 22} className="fill-muted-foreground text-xs">
                    unresolved
                  </tspan>
                </text>
              ) : null
            }
          />
        </Pie>
        <ChartLegend content={<ChartLegendContent nameKey="severity" />} />
      </PieChart>
    </ChartContainer>
  );
}

/** Endpoints per HTTP method. */
export function MethodBars({ data }: { data: Record<string, number> }) {
  const rows = Object.entries(data).map(([method, n]) => ({ method, n }));
  if (!rows.length) return <p className="text-sm text-muted-foreground">No endpoints yet.</p>;
  const config = { n: { label: "Endpoints", color: "var(--chart-2)" } } satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="h-44 w-full">
      <BarChart data={rows} margin={{ left: -24, right: 4, top: 8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="method" tickLine={false} axisLine={false} tickMargin={8} />
        <YAxis tickLine={false} axisLine={false} allowDecimals={false} />
        <ChartTooltip cursor={{ fill: "var(--muted)", opacity: 0.4 }} content={<ChartTooltipContent hideLabel />} />
        <Bar dataKey="n" fill="var(--color-n)" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

const TREND_ORDER = ["critical", "high", "medium", "low", "info"] as const;

/** Open findings per day, stacked by severity. */
export function TrendChart({ data }: { data: { date: string; open_total: number; by_severity: Record<string, number> }[] }) {
  const rows = data.map((p) => ({ date: p.date, ...Object.fromEntries(TREND_ORDER.map((s) => [s, p.by_severity[s] ?? 0])) }));
  const config = Object.fromEntries(
    TREND_ORDER.map((s) => [s, { label: s.charAt(0).toUpperCase() + s.slice(1), color: SEVERITY_COLORS[s] }]),
  ) satisfies ChartConfig;
  return (
    <ChartContainer config={config} className="h-56 w-full">
      <AreaChart data={rows} margin={{ left: -20, right: 4, top: 8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="date" tickLine={false} axisLine={false} tickMargin={8} minTickGap={24} tickFormatter={fmtDay} />
        <YAxis tickLine={false} axisLine={false} allowDecimals={false} width={44} />
        <ChartTooltip content={<ChartTooltipContent labelFormatter={(_, p) => fmtDay(String(p?.[0]?.payload?.date))} />} />
        {TREND_ORDER.map((s) => (
          <Area key={s} dataKey={s} type="monotone" stackId="open" stroke={SEVERITY_COLORS[s]} fill={SEVERITY_COLORS[s]} fillOpacity={0.35} />
        ))}
        <ChartLegend content={<ChartLegendContent />} />
      </AreaChart>
    </ChartContainer>
  );
}
