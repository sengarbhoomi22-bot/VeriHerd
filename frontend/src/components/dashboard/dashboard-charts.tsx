"use client";

import React from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  BarChart,
  Bar,
  Cell,
  PieChart,
  Pie,
} from "recharts";

interface TrendPoint {
  month: string;
  overall: number;
  coverage: number;
}

export function WelfareTrendChart({ data }: { data: TrendPoint[] }) {
  return (
    <div className="h-[240px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E8E7DE" vertical={false} />
          <XAxis
            dataKey="month"
            tick={{ fontSize: 11, fill: "#5B645F" }}
            axisLine={{ stroke: "#E2E1D7" }}
            tickLine={false}
          />
          <YAxis
            domain={[50, 100]}
            tick={{ fontSize: 11, fill: "#5B645F" }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#FFFFFF",
              borderColor: "#E2E1D7",
              borderRadius: "8px",
              fontSize: "12px",
              boxShadow: "0 4px 12px rgba(16,57,46,0.08)",
            }}
          />
          <Line
            type="monotone"
            dataKey="overall"
            name="Provisional Welfare Score"
            stroke="#174B3B"
            strokeWidth={2.5}
            dot={{ r: 3.5, fill: "#174B3B", strokeWidth: 0 }}
            activeDot={{ r: 5, fill: "#10392E" }}
          />
          <Line
            type="monotone"
            dataKey="coverage"
            name="Data Coverage (%)"
            stroke="#A8B9A0"
            strokeWidth={2}
            strokeDasharray="4 4"
            dot={{ r: 3, fill: "#A8B9A0", strokeWidth: 0 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

interface RecoveryBarDatum {
  status: string;
  count: number;
  color: string;
}

export function RecoveryStatusChart({ data }: { data: RecoveryBarDatum[] }) {
  return (
    <div className="h-[220px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 4, right: 18, left: 8, bottom: 4 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#E8E7DE" horizontal={false} />
          <XAxis
            type="number"
            allowDecimals={false}
            tick={{ fontSize: 11, fill: "#5B645F" }}
            axisLine={{ stroke: "#E2E1D7" }}
            tickLine={false}
          />
          <YAxis
            dataKey="status"
            type="category"
            width={118}
            tick={{ fontSize: 11, fill: "#252B28" }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#FFFFFF",
              borderColor: "#E2E1D7",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
          <Bar dataKey="count" name="Cases" radius={[0, 5, 5, 0]} barSize={20}>
            {data.map((entry) => (
              <Cell key={entry.status} fill={entry.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

interface SpeciesSlice {
  name: string;
  value: number;
  color: string;
}

export function SpeciesDistributionChart({ data }: { data: SpeciesSlice[] }) {
  const total = data.reduce((acc, s) => acc + s.value, 0);
  return (
    <div className="flex flex-col sm:flex-row items-center gap-4">
      <div className="h-[180px] w-[180px] shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              innerRadius={52}
              outerRadius={76}
              paddingAngle={2}
              strokeWidth={0}
            >
              {data.map((entry) => (
                <Cell key={entry.name} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                backgroundColor: "#FFFFFF",
                borderColor: "#E2E1D7",
                borderRadius: "8px",
                fontSize: "12px",
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="flex-1 space-y-2.5 w-full">
        {data.map((slice) => {
          const pct = total > 0 ? Math.round((slice.value / total) * 100) : 0;
          return (
            <div key={slice.name} className="space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-2 font-medium text-charcoal">
                  <span
                    className="h-2.5 w-2.5 rounded-sm shrink-0"
                    style={{ backgroundColor: slice.color }}
                  />
                  {slice.name}
                </span>
                <span className="font-semibold text-charcoal tabular-nums">
                  {slice.value} <span className="text-muted-foreground font-normal">({pct}%)</span>
                </span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-muted overflow-hidden">
                <div
                  className="h-full rounded-full transition-all"
                  style={{ width: `${pct}%`, backgroundColor: slice.color }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
