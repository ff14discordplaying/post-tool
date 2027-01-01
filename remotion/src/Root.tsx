import React from 'react';
import {Composition} from 'remotion';
import {Main, Props} from './Main';

const FPS = 30;
const sample: Props = {
  title: 'サンプル', folder: '',
  scenes: [{text: 'ここに文が出ます', audio: '', frames: 90}],
};

export const Root: React.FC = () => (
  <Composition
    id="Main"
    component={Main}
    width={1080}
    height={1920}
    fps={FPS}
    durationInFrames={90}
    defaultProps={sample}
    calculateMetadata={({props}) => ({
      durationInFrames: Math.max(1, props.scenes.reduce((n, s) => n + s.frames, 0)),
    })}
  />
);
