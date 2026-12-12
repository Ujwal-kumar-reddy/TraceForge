import { useState } from "react";
import type { Bucket, Inspect } from "./types";
export function Chart({
  data,
  scores,
  inspect,
}: {
  data: Bucket[];
  scores: boolean;
  inspect: Inspect;
}) {
  const [i, set] = useState(0);
  const rows = scores ? data.filter((b) => b.anomaly_score != null) : data;
  if (!rows.length)
    return (
      <p>
        {scores
          ? "No scored minutes."
          : "Timestamps are needed to draw a timeline."}
      </p>
    );
  const value = (b: Bucket) => (scores ? b.anomaly_score! : b.total);
  const peak = Math.max(...rows.map(value), scores ? 0.01 : 1);
  const x = (j: number) =>
      rows.length === 1 ? 350 : 5 + (j * 690) / (rows.length - 1),
    y = (n: number) => 151 - (140 * n) / peak;
  const line = (fn: (b: Bucket) => number) =>
    rows.map((b, j) => (j ? "L" : "M") + x(j) + " " + y(fn(b))).join(" ");
  const b = rows[i] || rows[0];
  const select = (n: number) => inspect({ minute: rows[n].time });
  function point(e: React.MouseEvent<SVGSVGElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    return Math.min(
      rows.length - 1,
      Math.max(
        0,
        Math.round(
          ((((e.clientX - box.left) * 700) / box.width - 5) / 690) *
            (rows.length - 1),
        ),
      ),
    );
  }
  return (
    <div className="chart">
      <div className="legend">
        <i className="INFO" />
        {scores ? "Score" : "All events"}
        {!scores && (
          <>
            <i className="ERROR" />
            Errors
          </>
        )}
        <i className="WARN" />
        Unusual minute
      </div>
      <div className="plot">
        <div>
          {[1, 0.75, 0.5, 0.25, 0].map((n) => (
            <span key={n}>{+(n * peak).toFixed(scores ? 2 : 1)}</span>
          ))}
        </div>
        <svg
          role="img"
          aria-label="Per observed minute. Use Inspect minute below to read exact values."
          viewBox="0 0 700 156"
          preserveAspectRatio="none"
          onPointerMove={(e) => set(point(e))}
          onClick={(e) => select(point(e))}
        >
          <defs>
            <linearGradient id="fade" x2="0" y2="1">
              <stop stopColor="#69aa84" stopOpacity=".45" />
              <stop offset="100%" stopColor="#69aa84" stopOpacity=".06" />
            </linearGradient>
          </defs>
          {[1, 0.75, 0.5, 0.25, 0].map((n) => (
            <path
              key={n}
              d={"M0 " + y(n * peak) + "h700"}
              stroke="#dfe6df"
              strokeDasharray="4 4"
            />
          ))}
          <path
            d={
              line(value) +
              " L" +
              x(rows.length - 1) +
              " 151 L" +
              x(0) +
              " 151Z"
            }
            fill="url(#fade)"
          />
          <path
            d={line(value)}
            fill="none"
            stroke="#297455"
            strokeWidth="2.5"
          />
          {!scores && (
            <path
              d={line((b) => b.errors)}
              fill="none"
              stroke="#bc5340"
              strokeWidth="2.5"
            />
          )}
          {rows.map(
            (b, j) =>
              b.anomaly && (
                <circle
                  key={j}
                  cx={x(j)}
                  cy={y(value(b))}
                  r="5"
                  stroke="white"
                  fill="#ad650b"
                />
              ),
          )}
          <path
            d={"M" + x(i) + " 0v151"}
            stroke="#758379"
            strokeDasharray="3 4"
          />
          <circle cx={x(i)} cy={y(value(b))} r="4" fill="#214e3b" />
        </svg>
      </div>
      <div className="axis">
        {[
          ...new Set(
            [0, 0.25, 0.5, 0.75, 1].map((n) =>
              Math.round((rows.length - 1) * n),
            ),
          ),
        ].map((j) => (
          <span key={j}>{rows[j].time.slice(11)}</span>
        ))}
      </div>
      <input
        type="range"
        aria-label="Inspect minute"
        min={0}
        max={rows.length - 1}
        value={i}
        onChange={(e) => set(+e.target.value)}
      />
      <button className="plain readout" onClick={() => select(i)}>
        {b.time.replace("T", " ")} UTC · {b.total} events · {b.errors} errors{" "}
        {scores ? " · score " + b.anomaly_score?.toFixed(3) : ""}
        {b.anomaly ? " · unusual" : ""}
        {b.spike ? " · spike" : ""} ↗
      </button>
    </div>
  );
}
