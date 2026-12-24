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
  Legend,
} from "recharts";

interface WelfareTrendDatum {
  month: string;
  reproductive: number;
  calfCare: number;
  feeding: number;
  housing: number;
  overall: number;
  coverage: number;
}

export function WelfarePrinciplesTrendChart({ data }: { data: WelfareTrendDatum[] }) {
  return (
    <div className="h-[280px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, left: -14, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E8E7DE" vertical={false} />
          <XAxis
            dataKey="month"
            tick={{ fontSize: 11, fill: "#5B645F" }}
            axisLine={{ stroke: "#E2E1D7" }}
            tickLine={false}
          />
          <YAxis
            domain={[40, 100]}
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
            }}
          />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
          <Line
            type="monotone"
            dataKey="reproductive"
            name="Reproductive Health"
            stroke="#174B3B"
            strokeWidth={2}
            dot={{ r: 2.5 }}
          />
          <Line
            type="monotone"
            dataKey="calfCare"
            name="Calf Care"
            stroke="#4F7896"
            strokeWidth={2}
            dot={{ r: 2.5 }}
          />
          <Line
            type="monotone"
            dataKey="feeding"
            name="Feeding"
            stroke="#7B9971"
            strokeWidth={2}
            dot={{ r: 2.5 }}
          />
          <Line
            type="monotone"
            dataKey="housing"
            name="Housing & Comfort"
            stroke="#C28A1A"
            strokeWidth={2}
            dot={{ r: 2.5 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
