"use client";

// Gráficos discretos de série única: uma cor neutra, sem legenda (o título nomeia a série),
// grade mínima, rótulos pequenos e tooltip no hover.
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const tick = { fontSize: 11, fill: "var(--ink-3)" };
const tooltip = {
  contentStyle: { borderRadius: 6, border: "1px solid var(--line)", background: "var(--surface)", boxShadow: "var(--shadow-pop)", fontSize: 12, padding: "6px 10px" },
  labelStyle: { color: "var(--ink-3)", marginBottom: 2 },
  itemStyle: { color: "var(--ink)", padding: 0 },
  cursor: { fill: "var(--subtle)" },
  isAnimationActive: false,
};

export function VerticalBars({ data, x, y, label, height = 180 }: { data: Record<string, unknown>[]; x: string; y: string; label: string; height?: number }) {
  return (
    <div style={{ height }} role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 4, right: 0, left: 0, bottom: 0 }} barCategoryGap="22%">
          <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="2 3" />
          <XAxis dataKey={x} tick={tick} tickLine={false} axisLine={false} tickMargin={6} interval="preserveStartEnd" minTickGap={8} />
          <YAxis allowDecimals={false} tick={tick} tickLine={false} axisLine={false} width={28} />
          <Tooltip {...tooltip} formatter={(v) => [v as number, label]} />
          <Bar dataKey={y} fill="var(--viz)" radius={[3, 3, 0, 0]} maxBarSize={28} activeBar={{ fill: "var(--viz-hover)" }} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Lista com barras inline — mais legível que um gráfico horizontal para rankings curtos. */
export function RankList({ data, total, format = (v) => String(v) }: { data: { name: string; value: number }[]; total?: number; format?: (v: number) => string }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <ul className="space-y-2.5">
      {data.map((d) => (
        <li key={d.name} className="group text-13">
          <div className="flex items-baseline justify-between gap-3">
            <span className="truncate text-ink-2 group-hover:text-ink">{d.name}</span>
            <span className="tabular-nums text-ink">
              {format(d.value)}
              {total ? <span className="ml-1.5 text-xs text-ink-3">{Math.round((d.value / total) * 100)}%</span> : null}
            </span>
          </div>
          <div className="mt-1 h-1 overflow-hidden rounded-full bg-subtle">
            <div className="h-full rounded-full bg-[var(--viz)] transition-colors group-hover:bg-[var(--viz-hover)]" style={{ width: `${(d.value / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Compatibilidade com o nome antigo. */
export function HorizontalBars({ data }: { data: { name: string; value: number }[]; label?: string }) {
  return <RankList data={data} />;
}
