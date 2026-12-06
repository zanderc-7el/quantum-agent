import { useId } from "react";
import type { ReactNode } from "react";
import type { BlochTrack, Catalog, LocalState } from "./model";
import type { DrawingZoom, Net } from "./schematicData";

export type Instrument = "vna" | "awg" | "chip" | "adc";
type Coord = [number, number];
export type Signals = Record<Net, boolean>;
export type DrawingProps = {
  width: number;
  zoom: DrawingZoom;
  vna: boolean;
  program: boolean;
  standby: boolean;
  target: string;
  paths: Signals;
  active: Signals;
  moving: boolean;
  station: Catalog["station"];
  onInspect: (device: Instrument) => void;
  vector?: LocalState;
  time: number;
  statePath?: BlochTrack;
  targetIndex: number;
};
const ink: Record<Net, string> = {
  in: "var(--sd-in)",
  out: "var(--sd-out)",
  xy: "var(--sd-xy)",
  bias: "var(--sd-bias)",
};
const names: Record<Instrument, string> = {
  vna: "矢量网分",
  awg: "微波源 / AWG",
  chip: "低温芯片",
  adc: "接收 / ADC",
};
const titles: Record<Instrument, string> = { vna: "VNA", awg: "AWG", chip: "DUT", adc: "ADC" };
const dFor = (pts: Coord[]) =>
  pts.map(([x, y], k) => (k ? "L" : "M") + x.toFixed(2) + " " + y.toFixed(2)).join(" ");

function Wire({
  points,
  net,
  scene,
  arrow,
}: {
  points: Coord[];
  net: Net;
  scene: DrawingProps;
  arrow?: [number, number, number];
}) {
  const active = scene.active[net],
    d = dFor(points);
  let start = points[0],
    end = points[1],
    longest = 0;
  points.slice(1).forEach((b, i) => {
    const a = points[i],
      l = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (l > longest) {
      start = a;
      end = b;
      longest = l;
    }
  });
  const [x, y, angle] = arrow ?? [
    start[0] + (end[0] - start[0]) * 0.57,
    start[1] + (end[1] - start[1]) * 0.57,
    (Math.atan2(end[1] - start[1], end[0] - start[0]) * 180) / Math.PI,
  ];
  return (
    <g
      className={"sd-wire" + (active ? " live" : " idle")}
      data-net={net}
      data-active={active}
      style={{ color: ink[net] }}
    >
      <path d={d} className="wire-base" />
      <path
        d="M-5 -3.3L0 0L-5 3.3"
        transform={"translate(" + x + " " + y + ") rotate(" + angle + ")"}
        className="wire-arrow"
      />
      {active && scene.moving && <path d={d} className="wire-motion" />}
    </g>
  );
}
function InstrumentGlyph({ name, x, y }: { name: Instrument; x: number; y: number }) {
  return (
    <g transform={"translate(" + x + " " + y + ")"} className="sd-glyph">
      {name === "chip" ? (
        <>
          <rect x="5" y="1" width="23" height="19" rx="2" />
          {[8, 13, 18, 23].map((v) => (
            <path key={v} d={"M" + v + " -2v3m0 19v3"} />
          ))}
          <path d="M8 8h5v4h4V5h4v5h4" />
        </>
      ) : (
        <>
          <rect x="0" y="0" width="35" height="20" rx="2" />
          <circle cx="30" cy="6" r="1.5" />
          <circle cx="30" cy="12" r="1.5" />
          <rect x="3" y="3" width="21" height="13" rx="1" />
          {name === "vna" ? (
            <path d="M5 6h4q2 0 3 5t3 -1q1 -4 4 -4h3" stroke={ink.in} />
          ) : name === "awg" ? (
            <path d="M5 12h3V6h7v6h7" stroke={ink.xy} />
          ) : (
            <path d="M5 13h4v-3h4V8h4V5h5" stroke={ink.out} />
          )}
        </>
      )}
    </g>
  );
}
function Device({
  scene,
  id,
  x,
  y,
  w,
  h,
  pins,
}: {
  scene: DrawingProps;
  id: Instrument;
  x: number;
  y: number;
  w: number;
  h: number;
  pins: Coord[];
}) {
  const idle =
    scene.standby ||
    (id === "vna"
      ? !scene.vna
      : id === "adc"
        ? scene.vna || scene.program
        : id === "awg"
          ? scene.vna
          : false);
  return (
    <g
      role="button"
      tabIndex={0}
      aria-label={"查看" + names[id]}
      data-device={id}
      data-idle={idle}
      className={"sd-device" + (idle ? " idle" : "")}
      transform={"translate(" + x + " " + y + ")"}
      onClick={() => scene.onInspect(id)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          scene.onInspect(id);
        }
      }}
    >
      <title>
        {names[id]} · {idle ? "待机" : id === "chip" ? "查看芯片详图" : "查看端口"}
      </title>
      <rect className="device-face" width={w} height={h} rx="4" />
      <InstrumentGlyph name={id} x={w < 90 ? 5 : 11} y={9} />
      <text x={w - 8} y={21} textAnchor="end" className="sd-code">
        {idle ? "待机" : id === "chip" ? scene.target : titles[id]}
      </text>
      <text x={w / 2} y={h - 9} textAnchor="middle" className="device-label">
        {w < 87 && id === "awg" ? "源 / AWG" : names[id]}
      </text>
      {pins.map(([px, py], k) => (
        <circle key={k} className="sd-pin" cx={px - x} cy={py - y} r="3.5" />
      ))}
    </g>
  );
}
function Zone({ x, y, w, h, label }: { x: number; y: number; w: number; h: number; label: string }) {
  return (
    <g>
      <rect className="sd-zone" x={x} y={y} width={w} height={h} rx="4" />
      <text x={x + 8} y={y - 7} className="sd-code">
        {label}
      </text>
    </g>
  );
}
function Overview(p: DrawingProps) {
  const W = p.width,
    sm = W < 580,
    w = sm ? Math.min(104, (W - 46) / 3) : Math.min(162, W * 0.18),
    h = sm ? 51 : 60;
  const x = sm ? 9 : Math.max(27, W * 0.047),
    cx = (W - w) / 2,
    rx = W - x - w;
  const aY = 180,
    vY = 48,
    cY = 118,
    dY = 180;
  const v1: Coord = [x + w, vY + h * 0.59],
    v2: Coord = [x + w * 0.52, vY],
    cin: Coord = [cx, cY + h * 0.37],
    cxy: Coord = [cx, cY + h * 0.72],
    co: Coord = [cx + w, cY + h * 0.51];
  const ai: Coord = [x + w, aY + h * 0.3],
    ax: Coord = [x + w, aY + h * 0.68],
    adc: Coord = [rx, dY + h * 0.47],
    m = (x + w + cx) / 2,
    mr = (rx + cx + w) / 2,
    outer = rx + 0.5 * w;
  return (
    <>
      <Zone x={cx - 7} y={cY - 12} w={w + 14} h={h + 25} label="低温端" />
      {p.vna ? (
        <>
          <Wire scene={p} net="in" points={[v1, [m, v1[1]], [m, cin[1]], cin]} />
          <Wire scene={p} net="out" points={[co, [outer, co[1]], [outer, 24], [v2[0], 24], v2]} />
          <text className="sd-net-name" x={m + 5} y={v1[1] + 19}>
            a₁
          </text>
          <text className="sd-net-name" x={outer - 10} y={18}>
            b₂
          </text>
        </>
      ) : (
        <>
          {p.paths.in && <Wire scene={p} net="in" points={[ai, [m - 6, ai[1]], [m - 6, cin[1]], cin]} />}
          {p.paths.xy && <Wire scene={p} net="xy" points={[ax, [m + 5, ax[1]], [m + 5, cxy[1]], cxy]} />}
          {p.paths.out && <Wire scene={p} net="out" points={[co, [mr, co[1]], [mr, adc[1]], adc]} />}
          {p.paths.bias && (
            <Wire
              scene={p}
              net="bias"
              points={[
                [x + w * 0.62, aY + h],
                [x + w * 0.62, 255],
                [cx + w * 0.62, 255],
                [cx + w * 0.62, cY + h],
              ]}
            />
          )}
          {p.paths.in && (
            <text className="sd-net-name" x={m - 7} y={cin[1] - 7} textAnchor="end">
              {sm ? "In" : "Read in"}
            </text>
          )}
          {p.paths.xy && (
            <text className="sd-net-name" x={m + 9} y={ax[1] + 12}>
              XY
            </text>
          )}
          {p.paths.out && (
            <text className="sd-net-name" x={mr + 4} y={co[1] - 7}>
              {sm ? "Out" : "Read out"}
            </text>
          )}
          {p.paths.bias && (
            <text className="sd-net-name" x={m} y={248}>
              Z / 耦合
            </text>
          )}
        </>
      )}
      <Device scene={p} id="vna" x={x} y={vY} w={w} h={h} pins={p.vna ? [v1, v2] : []} />
      <Device
        scene={p}
        id="awg"
        x={x}
        y={aY}
        w={w}
        h={h}
        pins={p.vna ? [] : [...(p.paths.in ? [ai] : []), ...(p.paths.xy ? [ax] : [])]}
      />
      <Device
        scene={p}
        id="chip"
        x={cx}
        y={cY}
        w={w}
        h={h}
        pins={[
          ...(p.vna || p.paths.in ? [cin] : []),
          ...(p.paths.xy ? [cxy] : []),
          ...(p.vna || p.paths.out ? [co] : []),
        ]}
      />
      <Device scene={p} id="adc" x={rx} y={dY} w={w} h={h} pins={p.paths.out && !p.vna ? [adc] : []} />
    </>
  );
}
type PartKind = "source" | "att" | "rx" | "adc" | "chip" | "bias";
function Part({
  x,
  y,
  w,
  a,
  b,
  type,
  onClick,
}: {
  x: number;
  y: number;
  w: number;
  a: string;
  b: string;
  type: PartKind;
  onClick?: () => void;
}) {
  const symbols: Record<PartKind, ReactNode> = {
    source: <path d="M-13 0q4 -9 8 0t8 0t8 0" />,
    att: (
      <>
        <rect x="-11" y="-4" width="22" height="8" />
        <path d="M-12 8l24 -16m-5 0h5v5" />
      </>
    ),
    rx: <path d="M-12 -7L3 0l-15 7z M3 0h10" />,
    adc: <path d="M-13 5h7v-9h10v9h9" />,
    chip: <path d="M-13 0h4v5h4v-11h5V4h5V0h8" />,
    bias: <path d="M-13 4h7l3 -8h7l3 8h6" />,
  };
  return (
    <g
      transform={"translate(" + x + " " + y + ")"}
      className={onClick ? "sd-device" : "sd-part"}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      aria-label={onClick ? (type === "chip" ? "查看芯片详图" : "查看 XY 控制波形") : undefined}
      onClick={onClick}
      onKeyDown={(e) => {
        if (onClick && (e.key === " " || e.key === "Enter")) {
          e.preventDefault();
          onClick();
        }
      }}
    >
      <rect className="device-face" x={-w / 2} y="-25" width={w} height="50" rx="2" />
      <g className="sd-glyph" transform="translate(0 -15)">
        {symbols[type]}
      </g>
      <text textAnchor="middle" y="5" className="part-label">
        {a}
      </text>
      <text textAnchor="middle" y="20" className="sd-code">
        {b}
      </text>
    </g>
  );
}
function Connections(p: DrawingProps) {
  const W = p.width,
    small = W < 600,
    bw = small ? Math.min(90, W * 0.254) : Math.min(140, W * 0.18),
    left = bw / 2 + 10,
    mid = W * 0.49,
    right = W - left;
  const port = (n: string) => {
    const address = p.station.ports[n];
    return address ? "槽 " + address[0] + " · 通道 " + address[1] : "端口未登记";
  };
  const lanes: { y: number; net: Net; label: string; port: string; part: string; kind: PartKind }[] = [];
  if (p.vna)
    lanes.push({ y: 87, net: "in", label: "网分 P1", port: "入射 a₁", part: "探测线衰减器", kind: "att" });
  else {
    if (p.paths.xy)
      lanes.push({
        y: 57,
        net: "xy",
        label: "XY 源 / AWG",
        port: port("XY"),
        part: "XY 线衰减器",
        kind: "att",
      });
    if (p.paths.in)
      lanes.push({
        y: 119,
        net: "in",
        label: "Read in",
        port: port("Read in"),
        part: "读出线衰减器",
        kind: "att",
      });
    if (p.paths.bias)
      lanes.push({
        y: p.program ? 122 : 182,
        net: "bias",
        label: "偏置 / 耦合",
        port: "编译控制",
        part: "偏置滤波",
        kind: "bias",
      });
  }
  const ry = 233,
    cy = p.vna ? 119 : 126,
    ex = right - bw / 2;
  return (
    <>
      <Zone
        x={mid - bw / 2 - 8}
        y={26}
        w={right + bw / 2 - mid + bw / 2 + 14}
        h={244}
        label="低温链路 · 拓扑示意"
      />
      {lanes.map(({ net, y }, i) => {
        const elbow = ex - (small ? 7 : 24) - i * 7,
          ey = cy - 15 + 12 * i;
        return (
          <Wire
            key={net}
            scene={p}
            net={net}
            arrow={[(left + mid) / 2, y, 0]}
            points={[
              [left + bw / 2, y],
              [elbow, y],
              [elbow, ey],
              [ex, ey],
            ]}
          />
        );
      })}
      {p.paths.out && (
        <Wire
          scene={p}
          net="out"
          arrow={[(left + mid) / 2, ry, 180]}
          points={[
            [right, cy + 25],
            [right, ry],
            [left + bw / 2, ry],
          ]}
        />
      )}
      {lanes.map((a) => (
        <g key={a.net}>
          <Part
            x={left}
            y={a.y}
            w={bw}
            a={a.label}
            b={a.port}
            type="source"
            onClick={a.net === "xy" ? () => p.onInspect("awg") : undefined}
          />
          <Part
            x={mid}
            y={a.y}
            w={bw}
            a={a.part}
            b={a.net === "bias" ? "控制支路" : "冷端输入"}
            type={a.kind}
          />
        </g>
      ))}
      <Part
        x={right}
        y={cy}
        w={bw}
        a="低温芯片"
        b={p.target}
        type="chip"
        onClick={() => p.onInspect("chip")}
      />
      {p.paths.out && (
        <>
          <Part x={mid} y={ry} w={bw} a="隔离 / 放大" b="返回链" type="rx" />
          <Part
            x={left}
            y={ry}
            w={bw}
            a={p.vna ? "网分 P2" : "下变频 / ADC"}
            b={p.vna ? "透射 b₂" : port("Read out")}
            type="adc"
          />
        </>
      )}
      {p.program && (
        <text className="sd-code" x={left - bw / 2} y={244}>
          编译预览 · 无 ADC 采集
        </text>
      )}
    </>
  );
}
function project(x: number, y: number, z: number, cx: number, cy: number, r: number): Coord {
  return [cx + r * (0.8 * x + 0.6 * y), cy + r * (0.24 * x - 0.32 * y - Math.sqrt(0.84) * z)];
}
function Chip(p: DrawingProps) {
  const W = p.width,
    small = W < 590,
    left = small ? 10 : 30,
    cwid = W * (small ? 0.45 : 0.42),
    rx = left + cwid - 7,
    top = small ? 53 : 44,
    bot = top + 164;
  const qx = left + cwid * 0.43,
    qy = top + 113,
    ry = top + 42,
    cap = rx - (small ? 7 : 28),
    hy = (ry + qy) / 2;
  const cx = W * 0.755,
    cy = 128,
    r = small ? Math.min(55, W * 0.145) : Math.min(86, W * 0.12);
  const projectHere = (v: LocalState): Coord => project(v[0] / v[3], v[1] / v[3], v[2] / v[3], cx, cy, r);
  function ring(plane: number) {
    return dFor(
      Array.from({ length: 91 }, (_, k) => {
        const t = (k * Math.PI) / 45,
          a = Math.cos(t),
          b = Math.sin(t);
        return plane === 0
          ? project(a, b, 0, cx, cy, r)
          : plane === 1
            ? project(a, 0, b, cx, cy, r)
            : project(0, a, b, cx, cy, r);
      }),
    );
  }
  const weight = p.vector?.[3] ?? 0,
    tip = p.vector && weight > 1e-8 ? projectHere(p.vector) : undefined;
  const path =
    p.statePath?.kind === "samples"
      ? p.statePath.frames
          .filter(([t]) => t <= p.time)
          .map(([, v]) => v[p.targetIndex])
          .filter((v) => v && v[3] > 1e-8)
          .map(projectHere)
      : [];
  const marker = useId().replace(/:/g, "");
  return (
    <>
      <Zone x={left} y={top} w={cwid} h={164} label={"芯片等效电路 · " + p.target} />
      {p.paths.in && (
        <Wire
          scene={p}
          net="in"
          points={[
            [left + 5, ry],
            [qx - 14, ry],
          ]}
        />
      )}
      {p.paths.out && (
        <Wire
          scene={p}
          net="out"
          points={[
            [qx + 15, ry],
            [rx, ry],
          ]}
        />
      )}
      <g className="sd-glyph">
        <path d={"M" + (qx - 14) + " " + ry + "h5v8h5v-15h5v15h5v-8h9"} />
        <path d={"M" + cap + " " + ry + "V" + (hy - 3) + "m-6 0h12m-12 6h12m-6 0V" + qy + "H" + (qx + 7)} />
        <path
          d={
            "M" +
            (qx - 7) +
            " " +
            (qy - 6) +
            "l14 12m-14 0l14 -12 M" +
            (qx - 17) +
            " " +
            qy +
            "h10m14 0h10 M" +
            (qx - 17) +
            " " +
            qy +
            "v16h14m6 0h14v-16 M" +
            (qx - 3) +
            " " +
            (qy + 10) +
            "v12m6 -12v12"
          }
        />
        <circle cx={cap} cy={ry} r="1.8" fill="currentColor" />
      </g>
      {p.paths.xy && (
        <Wire
          scene={p}
          net="xy"
          points={[
            [left + 5, qy],
            [qx - 17, qy],
          ]}
        />
      )}
      {p.paths.bias && (
        <Wire
          scene={p}
          net="bias"
          points={[
            [left + 7, bot - 10],
            [qx - 24, bot - 10],
            [qx - 24, qy + 20],
          ]}
        />
      )}
      {p.paths.in && (
        <text className="sd-code" x={left + 8} y={ry - 8}>
          {p.vna ? "a₁" : "In"}
        </text>
      )}
      {p.paths.out && (
        <text className="sd-code" x={rx} y={ry - 8} textAnchor="end">
          {p.vna ? "b₂" : "Out"}
        </text>
      )}
      <text className="part-label" x={qx} y={ry + 26} textAnchor="middle">
        读出腔
      </text>
      <text className="sd-code" x={qx} y={bot - 8} textAnchor="middle">
        {p.target}
      </text>
      {!small && (
        <text className="sd-code" x={cap - 9} y={hy + 4} textAnchor="end">
          耦合电容
        </text>
      )}
      <text x={cx} y={25} textAnchor="middle" className="part-label">
        布洛赫球 · 旋转系
      </text>
      <g
        data-bloch-weight={weight}
        data-bloch-z={p.vector && weight > 1e-8 ? p.vector[2] / weight : undefined}
      >
        <circle cx={cx} cy={cy} r={r} className="device-face" />
        {[0, 1, 2].map((n) => (
          <path key={n} d={ring(n)} className="sphere-grid" strokeDasharray={n ? "3 3" : undefined} />
        ))}
        {[
          [1, 0, 0, "x"],
          [0, 1, 0, "y"],
          [0, 0, 1, "|0⟩"],
        ].map(([a, b, c, label]) => {
          const [x, y] = project(+a, +b, +c, cx, cy, r),
            [x0, y0] = project(-a, -b, -c, cx, cy, r);
          return (
            <g key={label}>
              <line x1={x0} y1={y0} x2={x} y2={y} className="sphere-grid" />
              <text
                x={x + (c ? 0 : 5)}
                y={y + (c ? -7 : 2)}
                textAnchor={c ? "middle" : "start"}
                className="sd-code"
              >
                {label}
              </text>
            </g>
          );
        })}
        <text x={cx} y={cy + r * Math.sqrt(0.84) + 16} textAnchor="middle" className="sd-code">
          |1⟩
        </text>
        <defs>
          <marker id={marker} markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
            <path d="M0 0L6 3L0 6z" fill={ink.xy} />
          </marker>
        </defs>
        {path.length > 1 && <path d={dFor(path)} className="sphere-trail" />}
        {tip && Math.hypot(tip[0] - cx, tip[1] - cy) > 2 && (
          <path d={dFor([[cx, cy], tip])} className="sphere-vector" markerEnd={"url(#" + marker + ")"} />
        )}
        <circle cx={cx} cy={cy} r="2.3" fill="var(--sd-ink)" />
      </g>
    </>
  );
}
export default function SchematicSheet(p: DrawingProps) {
  return (
    <svg
      className="sd-canvas"
      role="group"
      aria-label={p.zoom === 1 ? "设备与信号走向" : p.zoom === 2 ? "端口接线图" : "低温芯片与布洛赫球"}
      viewBox={"0 0 " + p.width + " " + (p.zoom === 4 ? 241 : 281)}
      style={{ height: p.zoom === 4 ? 241 : 281 }}
    >
      {p.zoom === 1 ? <Overview {...p} /> : p.zoom === 2 ? <Connections {...p} /> : <Chip {...p} />}
    </svg>
  );
}
