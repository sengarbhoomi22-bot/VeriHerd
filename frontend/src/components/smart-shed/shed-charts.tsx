"use client";

import React from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";

interface ActivityChartDatum {
  label: string;
  feedingHrs: number;
  lyingHrs: number;
  standingHrs: number;
}

export function BehaviorBudgetChart({ data }: { data: ActivityChartDatum[] }) {
  return (
    <div className="h-[250px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E8E7DE" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: "#252B28" }}
            axisLine={{ stroke: "#E2E1D7" }}
            tickLine={false}
          />
          <YAxis
            unit="h"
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
          <Bar
            dataKey="feedingHrs"
            name="Feeding (hrs)"
            stackId="a"
            fill="#174B3B"
            radius={[0, 0, 0, 0]}
          />
          <Bar
            dataKey="lyingHrs"
            name="Lying / Rest (hrs)"
            stackId="a"
            fill="#A8B9A0"
          />
          <Bar
            dataKey="standingHrs"
            name="Standing (hrs)"
            stackId="a"
            fill="#D8B36A"
            radius={[4, 4, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
