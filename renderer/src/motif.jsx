import React from 'react';
import {AbsoluteFill, Composition} from 'remotion';

const WIDTH = 960;
const HEIGHT = 206;

const COLORS = {
  ink: '#0d0d0f',
  cream: '#f3eadb',
  pink: '#ff2d8d',
  amber: '#ffb347',
  paleAmber: '#ffe2a7',
  blue: '#70b0ff',
  mint: '#61e2d2',
  muted: '#93a9c9',
};

const DEFAULT_MOTIF = {
  kind: 'agent_flow',
  title: 'LLM / TOOLKIT / RESULT',
  caption: 'The model is only useful when the environment makes the result checkable.',
  nodes: [
    {id: 'llm', label: 'LLM', role: 'agent'},
    {id: 'tools', label: 'Tools', role: 'tool'},
    {id: 'result', label: 'Quality result', role: 'result'},
  ],
  edges: [
    {source: 'llm', target: 'tools'},
    {source: 'tools', target: 'result'},
  ],
  accent_node: 'tools',
};

const ROLE_RANK = {context: 0, before: 0, agent: 1, mcp: 2, tool: 2, neutral: 2, verify: 3, result: 3, after: 3};

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function orderedNodes(motif) {
  if (motif.kind !== 'agent_flow') return motif.nodes;
  return motif.nodes
    .map((node, index) => ({node, index}))
    .sort((a, b) => (ROLE_RANK[a.node.role] ?? 2) - (ROLE_RANK[b.node.role] ?? 2) || a.index - b.index)
    .map(({node}) => node);
}

function positionsFor(motif) {
  const nodes = orderedNodes(motif);
  const positions = {};
  if (motif.kind === 'agent_flow') {
    const hasContext = nodes.some((node) => node.role === 'context' || node.role === 'before');
    const start = hasContext ? 0.11 : 0.19;
    const end = hasContext ? 0.89 : 0.81;
    const step = nodes.length > 1 ? (end - start) / (nodes.length - 1) : 0;
    nodes.forEach((node, index) => {
      positions[node.id] = {x: start + step * index, y: 0.5};
    });
    return positions;
  }

  if (motif.kind === 'before_after') {
    const before = nodes.filter((node) => node.role === 'before');
    const after = nodes.filter((node) => node.role === 'after');
    const placePanel = (panel, x, chaotic = false) => panel.forEach((node, index) => {
      const wobble = chaotic ? (index % 2 === 0 ? -0.045 : 0.035) : 0;
      const step = panel.length === 2 ? 0.34 : 0.23;
      positions[node.id] = {x: x + wobble, y: 0.5 + (index - (panel.length - 1) / 2) * step};
    });
    placePanel(before, 0.27, true);
    placePanel(after, 0.73);
    return positions;
  }
  if (motif.kind === 'verification_loop') {
    nodes.forEach((node, index) => {
      const angle = -Math.PI / 2 + (Math.PI * 2 * index) / nodes.length;
      positions[node.id] = {x: 0.5 + Math.cos(angle) * 0.29, y: 0.52 + Math.sin(angle) * 0.31};
    });
    return positions;
  }
  if (motif.kind === 'tool_stack') {
    nodes.forEach((node, index) => {
      positions[node.id] = {x: 0.5, y: 0.16 + (0.68 * index) / Math.max(1, nodes.length - 1)};
    });
    return positions;
  }
  if (motif.kind === 'context_boundary') {
    const inside = nodes.filter((node) => node.role !== 'outside');
    const outside = nodes.filter((node) => !inside.includes(node));
    inside.forEach((node, index) => { positions[node.id] = {x: 0.39, y: 0.3 + (0.42 * index) / Math.max(1, inside.length - 1)}; });
    outside.forEach((node, index) => { positions[node.id] = {x: 0.83, y: 0.42 + index * 0.2}; });
    return positions;
  }
  nodes.forEach((node, index) => { positions[node.id] = {x: clamp(0.14 + index * 0.2, 0.1, 0.9), y: 0.56}; });
  return positions;
}

function Edge({edge, edgeIndex, positions, chaotic}) {
  const source = positions[edge.source];
  const target = positions[edge.target];
  if (!source || !target) return null;
  const sourceX = source.x * WIDTH;
  const sourceY = source.y * HEIGHT;
  const targetX = target.x * WIDTH;
  const targetY = target.y * HEIGHT;
  const distance = Math.max(1, Math.hypot(targetX - sourceX, targetY - sourceY));
  // A full connector and arrowhead becomes visual noise when compact cards are
  // intentionally stacked close together. Position communicates that order.
  if (distance < 130 && !edge.label) return null;
  // Node cards are 194px wide at their minimum (158px content + 36px padding).
  // Start/end at their edges so a connector never appears to run behind a node.
  const inset = Math.min(97, Math.max(0, distance / 2 - 8));
  const offsetX = ((targetX - sourceX) / distance) * inset;
  const offsetY = ((targetY - sourceY) / distance) * inset;
  const x1 = sourceX + offsetX;
  const y1 = sourceY + offsetY;
  const x2 = targetX - offsetX;
  const y2 = targetY - offsetY;
  const length = Math.sqrt(((x2 - x1) ** 2) + ((y2 - y1) ** 2));
  const angle = Math.atan2(y2 - y1, x2 - x1) * (180 / Math.PI);
  const marker = edge.label;
  const markerWidth = Math.min(150, Math.max(96, distance * 0.58));
  const markerY = Math.min(sourceY, targetY) - 54;
  return (
    <React.Fragment key={`${edge.source}-${edge.target}-${edgeIndex}`}>
      <div style={{position: 'absolute', left: x1, top: y1, width: length, height: 5, borderRadius: 99, background: chaotic ? `repeating-linear-gradient(90deg, ${COLORS.pink} 0 12px, transparent 12px 20px)` : `linear-gradient(90deg, ${COLORS.blue}, ${COLORS.mint})`, transformOrigin: '0 50%', transform: `rotate(${angle}deg)`, boxShadow: chaotic ? '0 0 14px rgba(255,45,141,.32)' : '0 0 14px rgba(112,176,255,.25)'}} />
      <div style={{position: 'absolute', left: x2 - 13, top: y2 - 11, width: 0, height: 0, borderTop: '11px solid transparent', borderBottom: '11px solid transparent', borderLeft: `17px solid ${chaotic ? COLORS.pink : COLORS.mint}`, transform: `rotate(${angle}deg)`}} />
      {marker && <div style={{position: 'absolute', left: (x1 + x2) / 2, top: markerY, transform: 'translate(-50%, -100%)', width: markerWidth, padding: '5px 8px', border: `2px solid ${COLORS.blue}`, borderRadius: 10, background: 'rgba(13,13,15,.96)', color: COLORS.cream, fontFamily: 'Arial, sans-serif', fontSize: 12, fontWeight: 800, lineHeight: '14px', textAlign: 'center', overflowWrap: 'anywhere', boxShadow: '0 3px 10px rgba(0,0,0,.35)'}}>{marker}</div>}
    </React.Fragment>
  );
}

function Node({node, position, accentNode, compact, chaotic, index}) {
  const isAccent = node.id === accentNode || node.role === 'mcp' || node.role === 'tool';
  const isAmberAccent = isAccent && !['before', 'after', 'result', 'verify'].includes(node.role);
  const border = node.role === 'before' ? COLORS.pink : node.role === 'after' || node.role === 'result' || node.role === 'verify' ? COLORS.mint : isAmberAccent ? COLORS.amber : COLORS.cream;
  const textColor = isAmberAccent ? COLORS.paleAmber : border;
  const rotation = chaotic ? (index % 2 === 0 ? -4 : 3) : 0;
  return (
    <div style={{position: 'absolute', left: `${position.x * 100}%`, top: `${position.y * 100}%`, transform: `translate(-50%, -50%) rotate(${rotation}deg)`, minWidth: compact ? 174 : 158, maxWidth: compact ? 210 : 194, minHeight: compact ? 46 : 62, padding: compact ? '8px 12px 7px' : '15px 18px 13px', border: `3px solid ${border}`, borderRadius: compact ? 12 : 18, background: 'rgba(13,13,15,.88)', color: textColor, fontFamily: 'Arial, sans-serif', fontSize: compact ? 22 : 21, fontWeight: 800, letterSpacing: '0.015em', textAlign: 'center', lineHeight: 1.04, boxShadow: `0 8px 0 ${border}55, 0 0 22px ${border}22`}}>{node.label}</div>
  );
}

function LayoutDecoration({motif}) {
  if (motif.kind === 'before_after') return <>
    <div style={{position: 'absolute', left: '2%', top: '15%', width: '46%', height: '78%', border: `2px solid ${COLORS.pink}66`, borderRadius: 18, background: `${COLORS.pink}0d`}} />
    <div style={{position: 'absolute', left: '52%', top: '15%', width: '46%', height: '78%', border: `2px solid ${COLORS.mint}66`, borderRadius: 18, background: `${COLORS.mint}0d`}} />
    <div style={{position: 'absolute', left: '25%', top: 2, transform: 'translateX(-50%)', whiteSpace: 'nowrap', color: COLORS.pink, fontSize: 16, fontWeight: 900, fontFamily: 'Arial, sans-serif', letterSpacing: '0.06em'}}>{motif.before_label || 'BEFORE'}</div>
    <div style={{position: 'absolute', left: '75%', top: 2, transform: 'translateX(-50%)', whiteSpace: 'nowrap', color: COLORS.mint, fontSize: 16, fontWeight: 900, fontFamily: 'Arial, sans-serif', letterSpacing: '0.06em'}}>{motif.after_label || 'AFTER'}</div>
  </>;
  if (motif.kind === 'context_boundary') return <div style={{position: 'absolute', left: '4%', top: '9%', width: '58%', height: '82%', border: `2px dashed ${COLORS.blue}`, borderRadius: 24, background: `${COLORS.blue}0c`, color: COLORS.blue, fontSize: 12, fontWeight: 900, fontFamily: 'Arial, sans-serif', letterSpacing: '0.1em', padding: '10px 14px'}}>{motif.boundary_label || 'BOUNDARY'}</div>;
  if (motif.kind === 'verification_loop') return <div style={{position: 'absolute', left: '20%', top: '4%', width: '60%', height: '92%', border: `2px dashed ${COLORS.mint}88`, borderRadius: '50%', color: COLORS.mint, fontSize: 12, fontWeight: 900, fontFamily: 'Arial, sans-serif', letterSpacing: '0.1em', textAlign: 'center', paddingTop: 9}}>VERIFY · LEARN · RETRY</div>;
  if (motif.kind === 'tool_stack') return <div style={{position: 'absolute', left: '31%', top: '4%', width: '38%', height: '92%', border: `2px solid ${COLORS.pink}55`, borderRadius: 18, background: `${COLORS.pink}0b`}} />;
  return null;
}

function Motif({motif = DEFAULT_MOTIF}) {
  const safeMotif = motif?.nodes?.length >= 2 ? motif : DEFAULT_MOTIF;
  const positions = positionsFor(safeMotif);
  const nodeById = Object.fromEntries(safeMotif.nodes.map((node) => [node.id, node]));
  return (
    <AbsoluteFill style={{background: 'transparent', overflow: 'hidden'}}>
      <LayoutDecoration motif={safeMotif} />
      {safeMotif.edges.map((edge, index) => <Edge key={`${edge.source}-${edge.target}-${index}`} edge={edge} edgeIndex={index} positions={positions} chaotic={safeMotif.kind === 'before_after' && nodeById[edge.source]?.role === 'before'} />)}
      {safeMotif.nodes.map((node, index) => <Node key={node.id} node={node} position={positions[node.id]} accentNode={safeMotif.accent_node} compact={safeMotif.kind !== 'agent_flow'} chaotic={safeMotif.kind === 'before_after' && node.role === 'before'} index={index} />)}
    </AbsoluteFill>
  );
}

export function MotifStill({motif}) {
  return <Motif motif={motif} />;
}

export function MotifComposition() {
  return (
    <Composition
      id="MotifStill"
      component={MotifStill}
      durationInFrames={1}
      fps={1}
      width={WIDTH}
      height={HEIGHT}
      defaultProps={{motif: DEFAULT_MOTIF}}
    />
  );
}
