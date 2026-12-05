import { useState } from "react";
import { shortDate } from "../../utils/insights";

export interface DailyBarDatum {
  date: string; // YYYY-MM-DD (giờ Việt Nam)
  value: number;
  detail?: string;
}

const WIDTH = 720;
const HEIGHT = 240;
const PAD = { top: 16, right: 8, bottom: 28, left: 64 };
const GAP = 2;

function niceMax(value: number): number {
  if (value <= 0) return 1;
  const exponent = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * exponent >= value) ?? 10;
  return step * exponent;
}

/** Biểu đồ cột một chuỗi: đầu cột bo 4px, khe 2px, tooltip khi rê chuột/chạm. */
export default function DailyBarChart({
  data,
  label,
  formatValue,
}: {
  data: DailyBarDatum[];
  label: string;
  formatValue: (value: number) => string;
}) {
  const [active, setActive] = useState<number | null>(null);
  if (data.length === 0) return <p>Chưa có dữ liệu trong khoảng ngày này.</p>;

  const max = niceMax(Math.max(...data.map((d) => d.value)));
  const plotW = WIDTH - PAD.left - PAD.right;
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const slot = plotW / data.length;
  const barW = Math.max(1, slot - GAP);
  const y = (value: number) => PAD.top + plotH - (value / max) * plotH;
  const ticks = [0, max / 2, max];
  const labelIdx = new Set([
    0,
    Math.floor((data.length - 1) / 2),
    data.length - 1,
  ]);
  const current = active === null ? null : data[active];

  return (
    <div className="insights-chart" onMouseLeave={() => setActive(null)}>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={label}>
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              className={tick === 0 ? "baseline" : "grid"}
              x1={PAD.left}
              x2={WIDTH - PAD.right}
              y1={y(tick)}
              y2={y(tick)}
            />
            <text
              className="axis-label"
              x={PAD.left - 8}
              y={y(tick)}
              textAnchor="end"
              dominantBaseline="middle"
            >
              {formatValue(tick)}
            </text>
          </g>
        ))}
        {data.map((d, i) => {
          const x = PAD.left + i * slot + GAP / 2;
          const top = y(d.value);
          const h = PAD.top + plotH - top;
          const r = Math.min(4, barW / 2, h);
          const base = PAD.top + plotH;
          return (
            <g key={d.date}>
              {d.value > 0 && (
                <path
                  className={
                    active === null || active === i ? "bar" : "bar dim"
                  }
                  d={`M${x},${base} V${top + r} Q${x},${top} ${x + r},${top} H${x + barW - r} Q${x + barW},${top} ${x + barW},${top + r} V${base} Z`}
                />
              )}
              {labelIdx.has(i) && (
                <text
                  className="axis-label"
                  x={x + barW / 2}
                  y={HEIGHT - 8}
                  textAnchor="middle"
                >
                  {shortDate(d.date)}
                </text>
              )}
              <rect
                className="hit"
                x={PAD.left + i * slot}
                y={PAD.top}
                width={slot}
                height={plotH}
                onMouseEnter={() => setActive(i)}
                onTouchStart={() => setActive(i)}
              />
            </g>
          );
        })}
      </svg>
      {current && active !== null && (
        <div
          className="insights-tooltip"
          role="status"
          style={{
            left: `${((PAD.left + (active + 0.5) * slot) / WIDTH) * 100}%`,
          }}
        >
          <strong>{shortDate(current.date)}</strong>
          {formatValue(current.value)}
          {current.detail && <div>{current.detail}</div>}
        </div>
      )}
    </div>
  );
}
