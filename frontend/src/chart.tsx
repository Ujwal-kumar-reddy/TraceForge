import { useState } from "react";
import type { Bucket } from "./types";
export function Chart({ data }: { data: Bucket[] }) {
  const [index, set] = useState<number | null>(null);
  if (!data.length)
    return (
      <p className="empty">A timeline needs events with valid timestamps.</p>
    );
  const width = 700,
    height = 142,
    pad = 6,
    peak = Math.max(...data.map((b) => b.total), 1);
  const x = (i: number) =>
    pad + (i * (width - 2 * pad)) / Math.max(1, data.length - 1);
  const y = (n: number) => height - 8 - ((height - 20) * n) / peak;
  const line = (key: "total" | "errors") =>
    data.map((b, i) => (i ? "L" : "M") + x(i) + " " + y(b[key])).join(" ");
  const active = data[Math.min(index ?? 0, data.length - 1)];
  return (
    <div className="chart">
      <div className="chartkey">
        <span>
          <i className="dot mint" />
          Volume
        </span>
        <span>
          <i className="dot amber" />
          Errors
        </span>
      </div>
      <svg
        role="img"
        aria-label="Total events and errors per observed minute. Use the range below to inspect values."
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          set(
            Math.min(
              data.length - 1,
              Math.max(
                0,
                Math.round(
                  ((e.clientX - box.left) / box.width) * (data.length - 1),
                ),
              ),
            ),
          );
        }}
      >
        <defs>
          <pattern
            id="hatch"
            width="6"
            height="6"
            patternUnits="userSpaceOnUse"
          >
            <path d="M0 6L6 0" stroke="#81ad9a" opacity=".15" />
          </pattern>
        </defs>
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <line
            key={v}
            x1="0"
            x2={width}
            y1={y(v * peak)}
            y2={y(v * peak)}
            className="gridline"
          />
        ))}
        <path
          d={
            line("total") + ` L${x(data.length - 1)} ${y(0)} L${pad} ${y(0)} Z`
          }
          fill="url(#hatch)"
        />
        <path d={line("total")} className="volume" />
        <path d={line("errors")} className="errors" />
        {data.map((b, i) =>
          b.anomaly ? (
            <circle key={i} cx={x(i)} cy={y(b.total)} r="4" fill="#e8ad66" />
          ) : null,
        )}
        {index !== null && (
          <line
            x1={x(index)}
            x2={x(index)}
            y1="0"
            y2={height}
            stroke="#c9c8bc"
            strokeDasharray="3 3"
          />
        )}
      </svg>
      <div className="axis">
        <span>{data[0].time.replace("T", " ")}Z</span>
        <span>{data.at(-1)?.time.slice(11)}Z</span>
      </div>
      <label className="scrub">
        Inspect minute{" "}
        <input
          type="range"
          aria-label="Inspect minute"
          min="0"
          max={data.length - 1}
          value={index ?? 0}
          onChange={(e) => set(+e.target.value)}
        />
        <output>
          {active.time.slice(11)} · {active.total} events / {active.errors}{" "}
          errors{active.spike ? " · spike" : ""}
          {active.anomaly_score === null
            ? " · unscored"
            : active.anomaly
              ? " · anomaly"
              : ""}
        </output>
      </label>
    </div>
  );
}
