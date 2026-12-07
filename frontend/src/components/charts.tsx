"use client";

// Gráficos de série única: uma cor (série 1), sem legenda (o título nomeia a série),
// tooltip ao passar o mouse, grade discreta e barras com cantos de 4px.
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const tooltipStyle = {
  contentStyle: { borderRadius: 8, border: "1px solid var(--viz-grid)", background: "var(--tooltip-bg, #fff)", fontSize: 12 },
  labelStyle: { color: "var(--viz-text)" },
  itemStyle: { color: "inherit" },
  cursor: { fill: "var(--viz-grid)", opacity: 0.4 },
};

export function VerticalBars({ data, x, y, label, height = 220 }: { data: Record<string, unknown>[]; x: string; y: string; label: string; height?: number }) {
  return (
    <div style={{ height }} role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }} barCategoryGap={2}>
          <CartesianGrid vertical={false} stroke="var(--viz-grid)" />
          <XAxis dataKey={x} tick={{ fontSize: 11, fill: "var(--viz-text)" }} tickLine={false} axisLine={{ stroke: "var(--viz-grid)" }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "var(--viz-text)" }} tickLine={false} axisLine={false} />
          <Tooltip {...tooltipStyle} formatter={(v) => [v as number, label]} />
          <Bar dataKey={y} fill="var(--viz-series-1)" radius={[4, 4, 0, 0]} maxBarSize={36} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function HorizontalBars({ data, label }: { data: { name: string; value: number }[]; label: string }) {
  const height = Math.max(120, data.length * 30 + 20);
  return (
    <div style={{ height }} role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 24, left: 8, bottom: 0 }} barCategoryGap={4}>
          <CartesianGrid horizontal={false} stroke="var(--viz-grid)" />
          <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "var(--viz-text)" }} tickLine={false} axisLine={false} />
          <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 11, fill: "var(--viz-text)" }} tickLine={false} axisLine={false} />
          <Tooltip {...tooltipStyle} formatter={(v) => [v as number, label]} />
          <Bar dataKey="value" fill="var(--viz-series-1)" radius={[0, 4, 4, 0]} maxBarSize={20} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
