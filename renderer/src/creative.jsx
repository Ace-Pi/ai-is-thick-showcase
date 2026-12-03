import React from 'react';
import {AbsoluteFill, Composition} from 'remotion';
import {layoutLabels} from './label-layout.mjs';

export const CreativeStill = ({svg, labels = [], canvasWidth = 960, canvasHeight = 206}) => (
  <AbsoluteFill style={{backgroundColor: 'transparent'}}>
    <AbsoluteFill dangerouslySetInnerHTML={{__html: svg}} />
    {layoutLabels(labels, canvasWidth, canvasHeight).map(({label, x, y, width, height, fontSize}) => (
      <div key={label.id} data-motif-label={label.id} style={{
        position: 'absolute', left: x, top: y, width, height, boxSizing: 'border-box',
        display: 'flex', alignItems: 'center', justifyContent: {left: 'flex-start', center: 'center', right: 'flex-end'}[label.align || 'center'],
        padding: '6px 12px', borderRadius: 8, background: 'rgba(13,13,15,.94)',
        color: label.emphasis ? '#61e2d2' : '#f3eadb', border: '1px solid rgba(97,226,210,.5)',
        fontFamily: 'Arial, sans-serif', fontWeight: 700, fontSize, lineHeight: 1.15,
        textAlign: label.align || 'center', overflowWrap: 'anywhere',
      }}>{label.text}</div>
    ))}
  </AbsoluteFill>
);

export const CreativeComposition = () => (
  <Composition id="CreativeStill" component={CreativeStill} durationInFrames={1} fps={30}
    width={960} height={206}
    calculateMetadata={({props}) => ({width: props.canvasWidth || 960, height: props.canvasHeight || 206})}
    defaultProps={{svg: '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="206" viewBox="0 0 960 206" />', labels: []}} />
);
