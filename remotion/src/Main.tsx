import React from 'react';
import {AbsoluteFill, Audio, Img, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';

import {ChartScene, ChartSpec} from './Chart';

export type Scene = {text: string; text_en?: string; audio: string; frames: number; image?: string; credit?: string; chart?: ChartSpec};
export type Props = {title: string; folder: string; scenes: Scene[]; bgm?: string; brand?: string};

// 背景は画像(なければ濃い青)。文字は白+黒ふち。乱数や時刻は使わない(同じ絵が出る)。
const BG = '#0F172A';
const FONT = '"Yu Gothic UI", "Meiryo", "Noto Sans CJK JP", "Noto Sans JP", sans-serif';
const outline = (px: number): React.CSSProperties => ({
  WebkitTextStroke: `${px}px #000`,
  paintOrder: 'stroke fill',
  textShadow: '0 6px 18px rgba(0,0,0,0.6)',
});

const SceneView: React.FC<{scene: Scene; folder: string; title: string; brand: string}> = ({scene, folder, title, brand}) => {
  const frame = useCurrentFrame();
  if (scene.chart) {   // データの場面(グラフ・数字)。縦でも横でも描ける
    return (
      <AbsoluteFill>
        {scene.audio ? <Audio src={staticFile(`${folder}/${scene.audio}`)} /> : null}
        <ChartScene chart={scene.chart} text={scene.text} text_en={scene.text_en} frames={scene.frames} brand={brand} />
      </AbsoluteFill>
    );
  }
  const zoom = interpolate(frame, [0, scene.frames], [1, 1.1], {extrapolateRight: 'clamp'});
  const fade = interpolate(frame, [0, 6], [0, 1], {extrapolateRight: 'clamp'});
  const {width: VW, height: VH} = useVideoConfig();
  const wide = VW > VH;   // 横動画(1920x1080)では、字幕を下に置く
  const size = wide ? (scene.text.length > 50 ? 50 : scene.text.length > 34 ? 58 : 68)
    : (scene.text.length > 34 ? 70 : scene.text.length > 22 ? 82 : 96);
  const titleStyle: React.CSSProperties = wide
    ? {position: 'absolute', top: 40, left: 64, right: 64, textAlign: 'left', color: '#FACC15', fontSize: 40, fontWeight: 900, fontFamily: FONT, ...outline(8)}
    : {position: 'absolute', top: 150, left: 60, right: 60, textAlign: 'center', color: '#FACC15', fontSize: 64, fontWeight: 900, fontFamily: FONT, ...outline(12)};
  const textStyle: React.CSSProperties = wide
    ? {position: 'absolute', bottom: 96, left: 120, right: 120, textAlign: 'center', color: '#FFFFFF', fontSize: size, fontWeight: 900,
       lineHeight: 1.35, textWrap: 'balance' as any, fontFamily: FONT, opacity: fade, ...outline(10)}
    : {position: 'absolute', top: '52%', left: 60, right: 60, textAlign: 'center', color: '#FFFFFF', fontSize: size, fontWeight: 900,
       lineHeight: 1.35, textWrap: 'balance' as any, fontFamily: FONT, opacity: fade, ...outline(14)};
  return (
    <AbsoluteFill style={{backgroundColor: BG, overflow: 'hidden'}}>
      {scene.audio ? <Audio src={staticFile(`${folder}/${scene.audio}`)} /> : null}
      {scene.image ? (
        <AbsoluteFill style={{transform: `scale(${zoom})`}}>
          <Img src={staticFile(`${folder}/${scene.image}`)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
        </AbsoluteFill>
      ) : null}
      <AbsoluteFill style={{backgroundColor: 'rgba(0,0,0,0.38)'}} />
      <div style={titleStyle}>{title}</div>
      <div style={textStyle}>{scene.text}</div>
      {scene.credit ? (
        <div style={{position: 'absolute', bottom: wide ? 24 : 70, left: 40, right: 40, textAlign: 'center', color: '#FFFFFF',
          fontSize: wide ? 22 : 28, fontFamily: FONT, textShadow: '0 2px 8px #000, 0 0 4px #000'}}>{scene.credit}</div>
      ) : null}
    </AbsoluteFill>
  );
};

const BGM_VOLUME = 0.32; // 声より十分小さく(声は約 -16 LUFS、BGM は約 -26dBFS の曲に 0.32 をかける)

export const Main: React.FC<Props> = ({scenes, folder, title, bgm, brand}) => {
  let start = 0;
  const total = scenes.reduce((n, s) => n + s.frames, 0);
  return (
    <AbsoluteFill style={{backgroundColor: BG}}>
      {bgm ? (
        <Audio
          src={staticFile(`${folder}/${bgm}`)}
          loop
          volume={(f) => BGM_VOLUME * interpolate(f, [0, 20, total - 45, total], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}
        />
      ) : null}
      {scenes.map((s, i) => {
        const from = start;
        start += s.frames;
        return (
          <Sequence key={i} from={from} durationInFrames={s.frames}>
            <SceneView scene={s} folder={folder} title={title} brand={brand || ''} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};