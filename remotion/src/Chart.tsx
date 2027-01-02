import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

// データの場面。数字は Python 側で本物のデータから作って渡す(ここでは作文しない)。
// 見た目は「新聞・雑誌の図」: 生成り色の紙、墨の文字、1色だけの強調(朱)、細い線、直接ラベル。
// 海外の人にも読めるよう、題・単位・国名・字幕は、日本語と英語を並べる。
export type Series = {name: string; name_en?: string; color: string; highlight?: boolean; points: [number, number][]; last: string};
export type Bar = {name: string; name_en?: string; color: string; value: number; label: string; highlight?: boolean};
export type ChartSpec = {
  type: 'line' | 'bar' | 'number' | 'card' | 'timeline' | 'list';
  items?: {a: string; b: string}[];   // timeline: a=年や見出し b=短い説明 / list: b=項目
  title: string;
  title_en?: string;
  unit: string;
  unit_en?: string;
  source: string;
  series?: Series[];
  bars?: Bar[];
  year?: number;
  big?: {value: string; label: string; label_en?: string};
};

const SANS = '"Yu Gothic UI", "Meiryo", "Noto Sans CJK JP", "Noto Sans JP", sans-serif';
const SERIF = '"Yu Mincho", "YuMincho", "Noto Serif CJK JP", "Noto Serif JP", serif';
const PAPER = '#F4F0E6';
const INK = '#1B1B1B';
const MUTE = '#6F6B62';
const RULE = '#D9D2C1';
const ACCENT = '#D7263D';
const OTHERS = ['#5B7A8C', '#A39A7F', '#8C6A5A', '#6E9A9A', '#9A9A9A', '#7C6F9A', '#B08A3E'];

const niceMax = (v: number): number => {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / p;
  const m = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return m * p;
};
const fmt = (v: number): string =>
  Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en-US') : Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(1).replace(/\.0$/, '');

export const ChartScene: React.FC<{chart: ChartSpec; text: string; text_en?: string; frames: number; brand: string}> = ({chart, text, text_en, frames, brand}) => {
  const frame = useCurrentFrame();
  const {width: W, height: H} = useVideoConfig();
  const wide = W > H;
  const u = W / (wide ? 1920 : 1080);
  const fade = interpolate(frame, [0, 8], [0, 1], {extrapolateRight: 'clamp'});
  const draw = interpolate(frame, [8, Math.max(20, Math.min(frames * 0.75, 170))], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const capIn = interpolate(frame, [4, 14], [0, 1], {extrapolateRight: 'clamp'});

  const L = (wide ? 150 : 110) * u, R = (wide ? 380 : 290) * u;
  const T = (wide ? 270 : 420) * u, B = (wide ? 360 : 560) * u;
  const cw = W - L - R, ch = H - T - B;
  const other = (i: number) => OTHERS[i % OTHERS.length];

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
    let oi = 0;
    const styled = chart.series.map((s) => ({s, col: s.highlight ? ACCENT : other(oi++)}));
    body = (
      <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0}}>
        <defs><clipPath id="reveal"><rect x={L - 4} y={T - 30} width={cw * draw + 8} height={ch + 60} /></clipPath></defs>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={L} x2={L + cw} y1={Y(t)} y2={Y(t)} stroke={i === 0 ? INK : RULE} strokeWidth={(i === 0 ? 2 : 1.5) * u} />
            <text x={L - 14 * u} y={Y(t) + 8 * u} fill={MUTE} fontSize={24 * u} textAnchor="end" fontFamily={SANS}>{fmt(t)}</text>
          </g>
        ))}
        {years.map((yr, i) => (
          <text key={i} x={X(yr)} y={T + ch + 42 * u} fill={MUTE} fontSize={24 * u} textAnchor={i === 0 ? 'start' : i === 2 ? 'end' : 'middle'} fontFamily={SANS}>{yr}</text>
        ))}
        <g clipPath="url(#reveal)">
          {styled.filter((x) => !x.s.highlight).concat(styled.filter((x) => x.s.highlight)).map(({s, col}) => (
            <polyline key={s.name} fill="none" stroke={col} strokeWidth={(s.highlight ? 6 : 3) * u} strokeLinejoin="round" strokeLinecap="round"
              points={s.points.map((p) => `${X(p[0])},${Y(p[1])}`).join(' ')} />
          ))}
        </g>
        {styled.map(({s, col}) => {
          const lp = s.points[s.points.length - 1];
          const op = interpolate(draw, [0.9, 1], [0, 1], {extrapolateLeft: 'clamp'});
          const x = X(lp[0]) + 20 * u, y = Y(lp[1]);
          return (
            <g key={s.name} opacity={op}>
              <circle cx={X(lp[0])} cy={y} r={(s.highlight ? 9 : 6) * u} fill={col} />
              <text x={x} y={y + 4 * u} fill={col} fontSize={(s.highlight ? 30 : 25) * u} fontWeight={s.highlight ? 900 : 700} fontFamily={SANS}>
                {s.name}  {s.last}
              </text>
              {s.name_en ? <text x={x} y={y + 30 * u} fill={col} fontSize={20 * u} fontFamily={SANS}>{s.name_en}</text> : null}
            </g>
          );
        })}
      </svg>
    );
  } else if (chart.type === 'bar' && chart.bars?.length) {
    const Lb = (wide ? 400 : 300) * u, Rb = (wide ? 200 : 150) * u;
    const cwb = W - Lb - Rb;
    const mx = niceMax(Math.max(...chart.bars.map((b) => b.value)));
    const gap = Math.min(ch / chart.bars.length, 150 * u);
    body = (
      <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0}}>
        <line x1={Lb} x2={Lb} y1={T} y2={T + gap * chart.bars.length} stroke={INK} strokeWidth={2 * u} />
        {chart.bars.map((b, i) => {
          const w = (b.value / mx) * cwb * draw;
          const y = T + i * gap + gap * 0.16, h = gap * 0.68;
          const hi = b.color === '#FACC15';   // データ側で日本を黄色にしている。ここでは朱に置きかえる
          return (
            <g key={b.name}>
              <text x={Lb - 16 * u} y={y + h / 2 + (b.name_en ? 2 : 10) * u} fill={INK} fontSize={30 * u} textAnchor="end" fontWeight={700} fontFamily={SANS}>{b.name}</text>
              {b.name_en ? <text x={Lb - 16 * u} y={y + h / 2 + 26 * u} fill={MUTE} fontSize={20 * u} textAnchor="end" fontFamily={SANS}>{b.name_en}</text> : null}
              <rect x={Lb} y={y} width={Math.max(2, w)} height={h} fill={hi ? ACCENT : other(i)} />
              <text x={Lb + w + 14 * u} y={y + h / 2 + 10 * u} fill={hi ? ACCENT : INK} fontSize={32 * u} fontWeight={900} fontFamily={SANS}
                opacity={interpolate(draw, [0.85, 1], [0, 1], {extrapolateLeft: 'clamp'})}>{b.label}</text>
            </g>
          );
        })}
      </svg>
    );
  } else if (chart.type === 'card' && chart.big) {   // 写真のかわりの、見出しカード(文字だけのデザイン)
    const slide = interpolate(frame, [0, 16], [40, 0], {extrapolateRight: 'clamp'});
    body = (
      <AbsoluteFill style={{justifyContent: 'center', padding: `0 ${(wide ? 160 : 90) * u}px ${(wide ? 120 : 200) * u}px`}}>
        <div style={{width: 120 * u, height: 8 * u, background: ACCENT, marginBottom: 36 * u}} />
        <div style={{color: INK, fontSize: (wide ? 120 : 96) * u, fontWeight: 900, fontFamily: SERIF, lineHeight: 1.2,
          transform: `translateY(${slide * u}px)`, opacity: fade}}>{chart.big.value}</div>
      </AbsoluteFill>
    );
  } else if ((chart.type === 'timeline' || chart.type === 'list') && chart.items?.length) {
    const n = chart.items.length;
    const rowH = Math.min(ch / n, (wide ? 120 : 150) * u);
    const x0 = (wide ? 200 : 120) * u;
    body = (
      <AbsoluteFill>
        {chart.type === 'timeline' ? (
          <div style={{position: 'absolute', left: x0 + 150 * u, top: T, width: 4 * u, height: rowH * n, background: RULE}} />
        ) : null}
        {chart.items.map((it, i) => {
          const a = interpolate(frame, [10 + i * 10, 22 + i * 10], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
          return (
            <div key={i} style={{position: 'absolute', left: x0, top: T + i * rowH, height: rowH, display: 'flex', alignItems: 'center',
              opacity: a, transform: `translateX(${(1 - a) * 30 * u}px)`}}>
              {chart.type === 'timeline' ? (
                <>
                  <div style={{width: 130 * u, textAlign: 'right', color: ACCENT, fontSize: 40 * u, fontWeight: 900, fontFamily: SERIF}}>{it.a}</div>
                  <div style={{width: 24 * u, height: 24 * u, borderRadius: 24 * u, background: ACCENT, margin: `0 ${28 * u}px`, marginLeft: 14 * u}} />
                  <div style={{color: INK, fontSize: 38 * u, fontWeight: 700, fontFamily: SANS, maxWidth: W - x0 - 330 * u}}>{it.b}</div>
                </>
              ) : (
                <>
                  <div style={{width: 20 * u, height: 20 * u, background: ACCENT, marginRight: 28 * u, flexShrink: 0}} />
                  <div style={{color: INK, fontSize: 42 * u, fontWeight: 700, fontFamily: SANS, maxWidth: W - x0 - 140 * u}}>{it.b}</div>
                </>
              )}
            </div>
          );
        })}
      </AbsoluteFill>
    );
  } else if (chart.type === 'number' && chart.big) {
    body = (
      <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', paddingBottom: 120 * u}}>
        <div style={{color: ACCENT, fontSize: (wide ? 300 : 240) * u, fontWeight: 900, fontFamily: SERIF, opacity: draw, lineHeight: 1}}>{chart.big.value}</div>
        <div style={{width: 120 * u, height: 4 * u, background: INK, margin: `${24 * u}px 0`}} />
        <div style={{color: INK, fontSize: 44 * u, fontWeight: 700, fontFamily: SANS}}>{chart.big.label}</div>
        {chart.big.label_en ? <div style={{color: MUTE, fontSize: 30 * u, fontFamily: SANS, marginTop: 6 * u}}>{chart.big.label_en}</div> : null}
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill style={{backgroundColor: PAPER, opacity: fade}}>
      <div style={{position: 'absolute', top: 64 * u, left: 70 * u, display: 'flex', alignItems: 'center', gap: 14 * u}}>
        <div style={{width: 18 * u, height: 18 * u, background: ACCENT}} />
        <div style={{color: MUTE, fontSize: 26 * u, fontWeight: 700, letterSpacing: 2 * u, fontFamily: SANS}}>{brand}  /  THE NUMBERS BEHIND</div>
      </div>
      <div style={{position: 'absolute', top: 108 * u, left: 70 * u, right: 70 * u, color: INK, fontSize: (wide ? 60 : 62) * u,
        fontWeight: 900, fontFamily: SERIF, lineHeight: 1.2}}>{chart.title}</div>
      {chart.title_en ? (
        <div style={{position: 'absolute', top: (wide ? 182 : 190) * u, left: 70 * u, right: 70 * u, color: INK, fontSize: 30 * u, fontWeight: 700, fontFamily: SANS}}>{chart.title_en}</div>
      ) : null}
      <div style={{position: 'absolute', top: (wide ? 226 : 236) * u, left: 70 * u, right: 70 * u, color: MUTE, fontSize: 24 * u, fontFamily: SANS}}>
        {chart.unit}{chart.unit_en ? `  /  ${chart.unit_en}` : ''}
      </div>
      {body}
      <div style={{position: 'absolute', bottom: (wide ? 96 : 200) * u, left: 70 * u, right: 70 * u, display: 'flex', gap: 22 * u,
        opacity: capIn, transform: `translateY(${(1 - capIn) * 12 * u}px)`}}>
        <div style={{width: 8 * u, background: ACCENT, flexShrink: 0}} />
        <div>
          <div style={{color: INK, fontSize: (wide ? 42 : 48) * u, fontWeight: 700, lineHeight: 1.4, fontFamily: SANS}}>{text}</div>
          {text_en ? <div style={{color: MUTE, fontSize: (wide ? 28 : 32) * u, lineHeight: 1.35, fontFamily: SANS, marginTop: 8 * u}}>{text_en}</div> : null}
        </div>
      </div>
      <div style={{position: 'absolute', bottom: 64 * u, left: 70 * u, right: 70 * u, height: 1.5 * u, background: RULE}} />
      {chart.source ? <div style={{position: 'absolute', bottom: 22 * u, left: 70 * u, color: MUTE, fontSize: 22 * u, fontFamily: SANS}}>出典 / Source: {chart.source}</div> : null}
    </AbsoluteFill>
  );
};
