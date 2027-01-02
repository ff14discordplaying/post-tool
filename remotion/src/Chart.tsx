import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

// データの場面。数字は Python 側で本物のデータから作って渡す(ここでは作文しない)。
export type Series = {name: string; color: string; highlight?: boolean; points: [number, number][]; last: string};
export type Bar = {name: string; color: string; value: number; label: string};
export type ChartSpec = {
  type: 'line' | 'bar' | 'number';
  title: string;      // 画面上の題(例: 合計特殊出生率)
  unit: string;       // 単位(例: 人/女性1人)
  source: string;     // 出どころ(必ず出す)
  series?: Series[];
  bars?: Bar[];
  year?: number;
  big?: {value: string; label: string};
};

const FONT = '"Yu Gothic UI", "Meiryo", "Noto Sans CJK JP", "Noto Sans JP", sans-serif';
const BG = '#0B1220';
const INK = '#E5E7EB';
const MUTE = '#94A3B8';
const outline = (px: number): React.CSSProperties => ({
  WebkitTextStroke: `${px}px #000`, paintOrder: 'stroke fill', textShadow: '0 4px 14px rgba(0,0,0,0.6)',
});

const niceMax = (v: number): number => {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / p;
  const m = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return m * p;
};
const fmt = (v: number): string =>
  Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en-US') : Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(1).replace(/\.0$/, '');

export const ChartScene: React.FC<{chart: ChartSpec; text: string; frames: number; brand: string}> = ({chart, text, frames, brand}) => {
  const frame = useCurrentFrame();
  const {width: W, height: H} = useVideoConfig();
  const wide = W > H;
  const u = W / (wide ? 1920 : 1080);           // 画面の大きさに合わせた倍率
  const fade = interpolate(frame, [0, 8], [0, 1], {extrapolateRight: 'clamp'});
  const draw = interpolate(frame, [8, Math.max(20, Math.min(frames * 0.75, 170))], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  // 描く場所
  const L = (wide ? 170 : 130) * u, R = (wide ? 330 : 230) * u;
  const T = (wide ? 190 : 400) * u, B = (wide ? 300 : 620) * u;
  const cw = W - L - R, ch = H - T - B;

  let body: React.ReactNode = null;
  if (chart.type === 'line' && chart.series?.length) {
    const all = chart.series.flatMap((s) => s.points);
    const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    const y1 = niceMax(Math.max(...ys)), y0 = Math.min(0, Math.min(...ys));
    const X = (x: number) => L + ((x - x0) / Math.max(1, x1 - x0)) * cw;
    const Y = (y: number) => T + ch - ((y - y0) / (y1 - y0)) * ch;
    const ticks = [0, 1, 2, 3, 4].map((i) => y0 + ((y1 - y0) * i) / 4);
    const years = [x0, Math.round((x0 + x1) / 2), x1];
    body = (
      <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0}}>
        <defs>
          <clipPath id="reveal"><rect x={L - 4} y={T - 20} width={cw * draw + 8} height={ch + 40} /></clipPath>
        </defs>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={L} x2={L + cw} y1={Y(t)} y2={Y(t)} stroke="#1F2A44" strokeWidth={2 * u} />
            <text x={L - 16 * u} y={Y(t) + 9 * u} fill={MUTE} fontSize={26 * u} textAnchor="end" fontFamily={FONT}>{fmt(t)}</text>
          </g>
        ))}
        {years.map((yr, i) => (
          <text key={i} x={X(yr)} y={T + ch + 44 * u} fill={MUTE} fontSize={26 * u} textAnchor="middle" fontFamily={FONT}>{yr}</text>
        ))}
        <g clipPath="url(#reveal)">
          {chart.series.map((s) => (
            <polyline key={s.name} fill="none" stroke={s.color} strokeWidth={(s.highlight ? 9 : 5) * u} strokeLinejoin="round" strokeLinecap="round"
              opacity={s.highlight ? 1 : 0.85} points={s.points.map((p) => `${X(p[0])},${Y(p[1])}`).join(' ')} />
          ))}
        </g>
        {chart.series.map((s) => {
          const lp = s.points[s.points.length - 1];
          return (
            <text key={s.name} x={X(lp[0]) + 16 * u} y={Y(lp[1]) + 10 * u} fill={s.color} fontSize={(s.highlight ? 34 : 28) * u} fontWeight={800}
              fontFamily={FONT} opacity={interpolate(draw, [0.9, 1], [0, 1], {extrapolateLeft: 'clamp'})}>
              {s.name} {s.last}
            </text>
          );
        })}
      </svg>
    );
  } else if (chart.type === 'bar' && chart.bars?.length) {
    const mx = niceMax(Math.max(...chart.bars.map((b) => b.value)));
    const gap = ch / chart.bars.length;
    body = (
      <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0}}>
        {chart.bars.map((b, i) => {
          const w = (b.value / mx) * cw * draw;
          const y = T + i * gap + gap * 0.12, h = gap * 0.76;
          return (
            <g key={b.name}>
              <text x={L - 16 * u} y={y + h / 2 + 11 * u} fill={INK} fontSize={32 * u} textAnchor="end" fontWeight={800} fontFamily={FONT}>{b.name}</text>
              <rect x={L} y={y} width={Math.max(2, w)} height={h} rx={8 * u} fill={b.color} />
              <text x={L + w + 14 * u} y={y + h / 2 + 11 * u} fill={INK} fontSize={32 * u} fontWeight={800} fontFamily={FONT}
                opacity={interpolate(draw, [0.85, 1], [0, 1], {extrapolateLeft: 'clamp'})}>{b.label}</text>
            </g>
          );
        })}
      </svg>
    );
  } else if (chart.type === 'number' && chart.big) {
    body = (
      <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', paddingBottom: 140 * u}}>
        <div style={{color: '#FACC15', fontSize: (wide ? 280 : 230) * u, fontWeight: 900, fontFamily: FONT, ...outline(10 * u), opacity: draw}}>{chart.big.value}</div>
        <div style={{color: INK, fontSize: 46 * u, fontWeight: 800, fontFamily: FONT, marginTop: 10 * u}}>{chart.big.label}</div>
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill style={{backgroundColor: BG, opacity: fade}}>
      <div style={{position: 'absolute', top: 60 * u, left: 70 * u, right: 70 * u, color: '#FACC15', fontSize: (wide ? 58 : 60) * u,
        fontWeight: 900, fontFamily: FONT, lineHeight: 1.2}}>{chart.title}</div>
      <div style={{position: 'absolute', top: (wide ? 135 : 150) * u, left: 70 * u, color: MUTE, fontSize: 30 * u, fontFamily: FONT}}>{chart.unit}</div>
      {body}
      <div style={{position: 'absolute', bottom: (wide ? 130 : 330) * u, left: 60 * u, right: 60 * u, textAlign: 'center', color: '#FFFFFF',
        fontSize: (wide ? 50 : 62) * u, fontWeight: 900, lineHeight: 1.35, fontFamily: FONT, ...outline(10 * u)}}>{text}</div>
      <div style={{position: 'absolute', bottom: 30 * u, left: 60 * u, color: MUTE, fontSize: 26 * u, fontFamily: FONT}}>出典: {chart.source}</div>
      <div style={{position: 'absolute', bottom: 30 * u, right: 60 * u, color: '#475569', fontSize: 28 * u, fontWeight: 800, fontFamily: FONT}}>{brand}</div>
    </AbsoluteFill>
  );
};
