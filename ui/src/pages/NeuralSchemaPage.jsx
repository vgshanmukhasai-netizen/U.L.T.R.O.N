import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  Brain,
  Cpu,
  Eye,
  Mail,
  Network,
  Play,
  RotateCcw,
  Shield,
  Sparkles,
  Zap,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

const PERSONALITY_PALETTES = {
  sovereign: { gold: [255, 166, 43], bright: [255, 224, 150], red: [208, 42, 52] },
  architect: { gold: [255, 202, 100], bright: [255, 244, 198], red: [217, 118, 28] },
  overdrive: { gold: [242, 146, 36], bright: [255, 220, 170], red: [232, 46, 58] },
  sentinel: { gold: [224, 159, 62], bright: [255, 234, 184], red: [190, 40, 50] },
};

const LAYER_META = {
  core: { label: 'CORE', color: [255, 224, 150], hex: '#FFE096' },
  sensory: { label: 'SENSORY', color: [104, 210, 255], hex: '#68D2FF' },
  cognition: { label: 'COGNITION', color: [255, 178, 64], hex: '#FFB240' },
  memory: { label: 'MEMORY', color: [168, 134, 255], hex: '#A886FF' },
  memory_fact: { label: 'MEMORY', color: [168, 134, 255], hex: '#A886FF' },
  prediction: { label: 'PREDICTION', color: [255, 202, 100], hex: '#FFCA64' },
  execution: { label: 'EXECUTION', color: [232, 74, 86], hex: '#E84A56' },
  security: { label: 'SECURITY', color: [220, 48, 60], hex: '#DC303C' },
  signal: { label: 'SIGNAL', color: [255, 178, 64], hex: '#FFB240' },
};

const LAYER_FILTERS = [
  { id: 'all', label: 'ALL' },
  { id: 'sensory', label: 'SENSORY' },
  { id: 'cognition', label: 'COGNITION' },
  { id: 'memory', label: 'MEMORY' },
  { id: 'execution', label: 'EXECUTION' },
];

function nodeMatchesFilter(node, filter) {
  if (filter === 'all' || node.layer === 'core') return true;
  if (filter === 'memory') {
    return node.id === 'memory_graph' || node.id === 'instant_dataset' || node.layer === 'memory_fact';
  }
  if (filter === 'cognition') {
    return node.layer === 'cognition' || node.layer === 'prediction';
  }
  return node.layer === filter;
}

function buildOfflineSchema({ telemetry, memory, agents, predictions, personality, sleeping }) {
  const sys = telemetry?.system || {};
  const brain = telemetry?.brain || {};
  const vision = telemetry?.vision || {};
  const google = telemetry?.google || {};
  const predInfo = telemetry?.predictor || {};
  const predMetrics = predInfo.metrics || {};
  const sec = telemetry?.security || {};
  const voice = telemetry?.voice || {};
  const memStatus = memory?.status || telemetry?.memory || {};
  const facts = Array.isArray(memory?.profile?.facts) ? memory.profile.facts : [];
  const activeAgentNames = Array.isArray(agents)
    ? agents.filter((a) => a.active).map((a) => a.name)
    : telemetry?.active_agents || [];
  const activeModel = telemetry?.active_model || brain.gemini_model || 'gemini-2.5-flash';
  const preds = Array.isArray(predictions) ? predictions.slice(0, 3) : [];
  const fullAuto = Boolean(predInfo.full_control_auto);

  const nodes = [
    {
      id: 'ultron_core',
      label: 'U.L.T.R.O.N CORE',
      subtitle: personality?.name || 'ULTRON PRIME',
      layer: 'core',
      status: sleeping ? 'SLEEPING' : 'ACTIVE',
      active: !sleeping,
      metrics: {
        personality: personality?.name || 'ULTRON PRIME',
        cpu_percent: Math.round(sys.cpu_percent || 0),
        ram_percent: Math.round(sys.ram_percent || 0),
        sleeping: Boolean(sleeping),
      },
      nav_page: 'overview',
    },
    {
      id: 'voice_io',
      label: 'Voice & Wake',
      subtitle: voice.stt_engine || 'faster-whisper',
      layer: 'sensory',
      status: voice.wake_enabled || voice.tts_enabled ? 'ACTIVE' : 'STANDBY',
      active: Boolean(voice.wake_enabled || voice.tts_enabled),
      metrics: {
        stt_engine: voice.stt_engine || 'faster-whisper',
        tts_enabled: Boolean(voice.tts_enabled),
        wake_enabled: Boolean(voice.wake_enabled),
        tts_voice: voice.tts_voice || 'en-US-ChristopherNeural',
      },
      nav_page: 'overview',
    },
    {
      id: 'screen_copilot',
      label: 'Screen Copilot',
      subtitle: vision.active_window ? String(vision.active_window).slice(0, 28) : vision.enabled ? 'Watching' : 'Standby',
      layer: 'sensory',
      status: vision.enabled ? 'ACTIVE' : 'STANDBY',
      active: Boolean(vision.enabled),
      metrics: {
        enabled: Boolean(vision.enabled),
        paused: Boolean(vision.paused),
        active_window: vision.active_window || 'Idle',
        has_pending_proposal: Boolean(vision.pending_proposal),
      },
      nav_page: 'vision',
    },
    {
      id: 'google_workspace',
      label: 'Gmail & Calendar',
      subtitle: `${google.unread_count || 0} unread · ${google.upcoming_events_count || 0} events`,
      layer: 'sensory',
      status: google.gmail_connected || google.calendar_connected ? 'ACTIVE' : 'STANDBY',
      active: Boolean(google.gmail_connected || google.calendar_connected),
      metrics: {
        gmail_connected: Boolean(google.gmail_connected),
        gmail_method: google.gmail_method || 'none',
        unread_count: Number(google.unread_count || 0),
        calendar_connected: Boolean(google.calendar_connected),
        upcoming_events_count: Number(google.upcoming_events_count || 0),
      },
      nav_page: 'settings',
    },
    {
      id: 'instant_dataset',
      label: 'Instant Recall',
      subtitle: `${telemetry?.dataset?.intents || 0} intents · ${telemetry?.dataset?.learned || 0} learned`,
      layer: 'sensory',
      status: 'ACTIVE',
      active: true,
      metrics: {
        intents: telemetry?.dataset?.intents || 0,
        learned: telemetry?.dataset?.learned || 0,
      },
      nav_page: 'memory',
    },
    {
      id: 'llm_brain',
      label: 'Dual-LLM Brain',
      subtitle: activeModel,
      layer: 'cognition',
      status: brain.gemini_configured || brain.ollama_reachable ? 'ACTIVE' : 'STANDBY',
      active: Boolean(brain.gemini_configured || brain.ollama_reachable),
      metrics: {
        active_model: activeModel,
        provider_preference: brain.active_preference || 'gemini',
        gemini_configured: Boolean(brain.gemini_configured),
        ollama_reachable: Boolean(brain.ollama_reachable),
      },
      nav_page: 'settings',
    },
    {
      id: 'memory_graph',
      label: 'Memory Store',
      subtitle: `${String(memStatus.backend || 'local').toUpperCase()} · ${facts.length} facts`,
      layer: 'cognition',
      status: 'ACTIVE',
      active: true,
      metrics: {
        backend: memStatus.backend || 'local_json',
        connected: Boolean(memStatus.connected),
        facts_count: facts.length,
        messages_count: memStatus.messages_count || 0,
      },
      nav_page: 'memory',
    },
    {
      id: 'predictor',
      label: 'Action Predictor',
      subtitle: `${predMetrics.precision_percent || 0}% precision · ${preds.length} queued`,
      layer: 'cognition',
      status: preds.length || predMetrics.total_recorded ? 'ACTIVE' : 'STANDBY',
      active: Boolean(preds.length || predMetrics.total_recorded),
      metrics: {
        precision_percent: predMetrics.precision_percent || 0,
        total_recorded: predMetrics.total_recorded || 0,
        full_control_auto: fullAuto,
        queued_predictions: preds.length,
      },
      nav_page: 'vision',
    },
    {
      id: 'action_agent',
      label: 'ReAct Action Agent',
      subtitle: `${activeAgentNames.length} active agents`,
      layer: 'execution',
      status: activeAgentNames.length ? 'ACTIVE' : 'STANDBY',
      active: activeAgentNames.length > 0,
      metrics: {
        active_agents: activeAgentNames,
        active_count: activeAgentNames.length,
      },
      nav_page: 'agents',
    },
    {
      id: 'security_gate',
      label: 'SecurityGate',
      subtitle: fullAuto ? 'FULL AUTO' : sec.require_high_approval !== false ? 'GUARDED' : 'PERMISSIVE',
      layer: 'execution',
      status: 'ACTIVE',
      active: true,
      metrics: {
        mode: fullAuto ? 'Full Auto' : sec.require_high_approval !== false ? 'Guarded' : 'Permissive',
        require_high_approval: sec.require_high_approval !== false,
        full_autonomous: Boolean(sec.full_autonomous),
      },
      nav_page: 'settings',
    },
    {
      id: 'os_control',
      label: 'Windows OS Control',
      subtitle: 'Apps · Browser · Input',
      layer: 'execution',
      status: 'ACTIVE',
      active: true,
      metrics: {
        os: `${sys.os_name || 'Windows'} ${sys.os_release || '11'}`,
        hostname: sys.hostname || 'SHANNU-OS',
      },
      nav_page: 'automation',
    },
    {
      id: 'autonomous_tasks',
      label: 'Autonomous Scheduler',
      subtitle: 'Cron & Timers',
      layer: 'execution',
      status: 'STANDBY',
      active: false,
      metrics: { tasks_count: 0, jobs_count: 0 },
      nav_page: 'tasks',
    },
  ];

  const edges = [
    { id: 'e-voice-core', source: 'voice_io', target: 'ultron_core', label: 'audio stream', kind: 'sensory', weight: 0.9, active: true },
    { id: 'e-vision-core', source: 'screen_copilot', target: 'ultron_core', label: 'live frame', kind: 'sensory', weight: 0.85, active: Boolean(vision.enabled) },
    { id: 'e-google-core', source: 'google_workspace', target: 'ultron_core', label: 'inbox & events', kind: 'sensory', weight: 0.8, active: Boolean(google.gmail_connected || google.calendar_connected) },
    { id: 'e-dataset-core', source: 'instant_dataset', target: 'ultron_core', label: 'fast recall', kind: 'sensory', weight: 0.75, active: true },
    { id: 'e-core-brain', source: 'ultron_core', target: 'llm_brain', label: 'intent routing', kind: 'cognition', weight: 1.0, active: true },
    { id: 'e-core-memory', source: 'ultron_core', target: 'memory_graph', label: 'store/recall', kind: 'memory', weight: 0.9, active: true },
    { id: 'e-memory-brain', source: 'memory_graph', target: 'llm_brain', label: 'context fusion', kind: 'memory', weight: 0.9, active: true },
    { id: 'e-core-predictor', source: 'ultron_core', target: 'predictor', label: 'habit stream', kind: 'cognition', weight: 0.85, active: preds.length > 0 },
    { id: 'e-vision-predictor', source: 'screen_copilot', target: 'predictor', label: 'window context', kind: 'cognition', weight: 0.8, active: Boolean(vision.enabled) },
    { id: 'e-brain-agent', source: 'llm_brain', target: 'action_agent', label: 'ReAct tool plan', kind: 'execution', weight: 0.95, active: true },
    { id: 'e-pred-agent', source: 'predictor', target: 'action_agent', label: 'next action', kind: 'execution', weight: 0.8, active: preds.length > 0 },
    { id: 'e-agent-sec', source: 'action_agent', target: 'security_gate', label: 'risk check', kind: 'security', weight: 0.95, active: true },
    { id: 'e-sec-os', source: 'security_gate', target: 'os_control', label: 'authorized exec', kind: 'execution', weight: 0.95, active: true },
    { id: 'e-agent-google', source: 'action_agent', target: 'google_workspace', label: 'mail/cal read', kind: 'execution', weight: 0.7, active: Boolean(google.gmail_connected || google.calendar_connected) },
    { id: 'e-core-tasks', source: 'ultron_core', target: 'autonomous_tasks', label: 'cron triggers', kind: 'signal', weight: 0.7, active: false },
    { id: 'e-tasks-os', source: 'autonomous_tasks', target: 'os_control', label: 'scheduled run', kind: 'execution', weight: 0.7, active: false },
  ];

  facts.slice(-6).forEach((fact, idx) => {
    const id = `mem_fact_${idx}`;
    nodes.push({
      id,
      label: fact.length <= 34 ? fact : `${fact.slice(0, 31)}...`,
      subtitle: 'Memory Fact',
      layer: 'memory_fact',
      status: 'STORED',
      active: true,
      metrics: { fact, index: idx },
      nav_page: 'memory',
    });
    edges.push({
      id: `e-${id}`,
      source: id,
      target: 'memory_graph',
      label: 'memory synapse',
      kind: 'memory',
      weight: 0.65,
      active: true,
    });
  });

  preds.forEach((pred) => {
    const id = `pred_${pred.prediction_id}`;
    const conf = Number(pred.confidence || 0);
    nodes.push({
      id,
      label: pred.title.length <= 34 ? pred.title : `${pred.title.slice(0, 31)}...`,
      subtitle: `${Math.round(conf * 100)}% confidence`,
      layer: 'prediction',
      status: 'READY',
      active: true,
      metrics: {
        prediction_id: pred.prediction_id,
        confidence: conf,
        reason: pred.reason,
        source: pred.source,
      },
      nav_page: 'vision',
    });
    edges.push({
      id: `e-${id}`,
      source: 'predictor',
      target: id,
      label: `${Math.round(conf * 100)}%`,
      kind: 'cognition',
      weight: Math.max(0.45, conf),
      active: true,
    });
  });

  return {
    nodes,
    edges,
    pulses: [],
    summary: {
      total_nodes: nodes.length,
      total_edges: edges.length,
      active_nodes: nodes.filter((n) => n.active).length,
      personality,
      active_model: activeModel,
      facts_count: facts.length,
      predictions_count: preds.length,
    },
  };
}

function computeBasePositions(nodes) {
  const pos = new Map();
  const baseCoords = {
    ultron_core: [0, 0],
    voice_io: [-255, -145],
    screen_copilot: [-275, -45],
    google_workspace: [-275, 55],
    instant_dataset: [-240, 150],
    llm_brain: [0, -165],
    memory_graph: [-85, 165],
    predictor: [105, 160],
    action_agent: [225, -70],
    security_gate: [275, 35],
    os_control: [235, 145],
    autonomous_tasks: [145, -150],
  };

  const memFacts = nodes.filter((n) => n.layer === 'memory_fact');
  const predNodes = nodes.filter((n) => n.layer === 'prediction');

  nodes.forEach((n) => {
    if (baseCoords[n.id]) {
      pos.set(n.id, { x: baseCoords[n.id][0], y: baseCoords[n.id][1] });
    }
  });

  memFacts.forEach((n, idx) => {
    const span = Math.max(1, memFacts.length - 1);
    const ratio = memFacts.length === 1 ? 0.5 : idx / span;
    const angle = Math.PI * (0.45 + ratio * 0.48);
    const radius = 105 + (idx % 2) * 24;
    pos.set(n.id, {
      x: -85 + Math.cos(angle) * radius,
      y: 165 + Math.sin(angle) * radius * 0.72,
    });
  });

  predNodes.forEach((n, idx) => {
    const span = Math.max(1, predNodes.length - 1);
    const ratio = predNodes.length === 1 ? 0.5 : idx / span;
    const angle = Math.PI * (0.12 + ratio * 0.42);
    const radius = 112;
    pos.set(n.id, {
      x: 105 + Math.cos(angle) * radius,
      y: 160 + Math.sin(angle) * radius * 0.75,
    });
  });

  return pos;
}

function getEdgeControlPoint(ax, ay, bx, by) {
  const mx = (ax + bx) * 0.5;
  const my = (ay + by) * 0.5;
  const dx = bx - ax;
  const dy = by - ay;
  const len = Math.hypot(dx, dy) || 1;
  const bend = Math.min(28, len * 0.11);
  return {
    cx: mx - (dy / len) * bend,
    cy: my + (dx / len) * bend,
  };
}

function quadBezierPoint(ax, ay, cx, cy, bx, by, t) {
  const u = 1 - t;
  return {
    x: u * u * ax + 2 * u * t * cx + t * t * bx,
    y: u * u * ay + 2 * u * t * cy + t * t * by,
  };
}

function formatMetricValue(val) {
  if (typeof val === 'boolean') return val ? 'YES' : 'NO';
  if (Array.isArray(val)) return val.length ? val.join(', ') : 'None';
  if (val === null || val === undefined || val === '') return '—';
  return String(val);
}

export default function NeuralSchemaPage({
  backendLive = false,
  telemetry = {},
  memory = {},
  agents = [],
  predictions = [],
  voiceState = 'idle',
  personality = null,
  sleeping = false,
  neuralPulses = [],
  onNavigate,
  onSendChat,
  onExecutePrediction,
  onToggleScreenWatch,
}) {
  const containerRef = useRef(null);
  const canvasRef = useRef(null);

  const [schema, setSchema] = useState(() =>
    buildOfflineSchema({ telemetry, memory, agents, predictions, personality, sleeping })
  );
  const [selectedId, setSelectedId] = useState('ultron_core');
  const [hoveredId, setHoveredId] = useState(null);
  const [layerFilter, setLayerFilter] = useState('all');
  const [zoom, setZoom] = useState(1.0);
  const [localPulses, setLocalPulses] = useState([]);
  const [canvasSize, setCanvasSize] = useState({ width: 720, height: 480 });

  // Mutable animation & interaction refs for smooth 60fps canvas without React re-render churn
  const schemaRef = useRef(schema);
  const selectedIdRef = useRef(selectedId);
  const hoveredIdRef = useRef(hoveredId);
  const layerFilterRef = useRef(layerFilter);
  const zoomRef = useRef(zoom);
  const panRef = useRef({ x: 0, y: 0 });
  const nodeOffsetsRef = useRef(new Map());
  const dragStateRef = useRef({ mode: null, nodeId: null, startX: 0, startY: 0, moved: false });
  const activeImpulsesRef = useRef([]);
  const nodeEnergyRef = useRef(new Map());
  const seenPulseIdsRef = useRef(new Set());
  const screenPositionsRef = useRef(new Map());
  const voiceStateRef = useRef(voiceState);
  const sleepingRef = useRef(sleeping);
  const paletteRef = useRef(PERSONALITY_PALETTES[personality?.id] || PERSONALITY_PALETTES.sovereign);

  useEffect(() => {
    schemaRef.current = schema;
  }, [schema]);

  useEffect(() => {
    selectedIdRef.current = selectedId;
  }, [selectedId]);

  useEffect(() => {
    hoveredIdRef.current = hoveredId;
  }, [hoveredId]);

  useEffect(() => {
    layerFilterRef.current = layerFilter;
  }, [layerFilter]);

  useEffect(() => {
    zoomRef.current = zoom;
  }, [zoom]);

  useEffect(() => {
    voiceStateRef.current = voiceState;
  }, [voiceState]);

  useEffect(() => {
    sleepingRef.current = sleeping;
  }, [sleeping]);

  useEffect(() => {
    paletteRef.current = PERSONALITY_PALETTES[personality?.id] || PERSONALITY_PALETTES.sovereign;
  }, [personality]);

  const spawnCanvasPulse = useCallback((source, target, kind = 'signal', intensity = 1.0) => {
    if (!source || !target) return;
    activeImpulsesRef.current.push({
      source,
      target,
      kind,
      intensity: Math.max(0.5, Math.min(1.5, Number(intensity) || 1.0)),
      t: 0,
      speed: 0.024 + Math.random() * 0.012,
      burst: true,
    });
    const cur = nodeEnergyRef.current.get(source) || 0;
    nodeEnergyRef.current.set(source, Math.min(1.4, cur + 0.65));
    if (activeImpulsesRef.current.length > 90) {
      activeImpulsesRef.current.splice(0, activeImpulsesRef.current.length - 90);
    }
  }, []);

  const refreshSchema = useCallback(async () => {
    if (!backendLive) {
      setSchema(buildOfflineSchema({ telemetry, memory, agents, predictions, personality, sleeping }));
      return;
    }
    try {
      const data = await apiGet('/api/neural/schema');
      if (Array.isArray(data?.nodes) && Array.isArray(data?.edges)) {
        setSchema(data);
        if (Array.isArray(data.pulses)) {
          data.pulses.slice(0, 8).forEach((p) => {
            if (p?.id && !seenPulseIdsRef.current.has(p.id)) {
              seenPulseIdsRef.current.add(p.id);
              spawnCanvasPulse(p.source, p.target, p.kind, p.intensity);
            }
          });
        }
      }
    } catch {
      setSchema(buildOfflineSchema({ telemetry, memory, agents, predictions, personality, sleeping }));
    }
  }, [backendLive, telemetry, memory, agents, predictions, personality, sleeping, spawnCanvasPulse]);

  useEffect(() => {
    const timer = setTimeout(() => {
      refreshSchema();
    }, 60);
    return () => clearTimeout(timer);
  }, [refreshSchema]);

  // Trigger visual pulses whenever new WebSocket neural_pulse events arrive
  useEffect(() => {
    if (!Array.isArray(neuralPulses)) return;
    neuralPulses.forEach((p) => {
      if (p?.id && !seenPulseIdsRef.current.has(p.id)) {
        seenPulseIdsRef.current.add(p.id);
        spawnCanvasPulse(p.source, p.target, p.kind, p.intensity);
      }
    });
  }, [neuralPulses, spawnCanvasPulse]);

  // Responsive container ResizeObserver with integer rounding
  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (!rect) return;
      const w = Math.max(320, Math.round(rect.width));
      const h = Math.max(260, Math.round(rect.height));
      setCanvasSize((prev) => (prev.width === w && prev.height === h ? prev : { width: w, height: h }));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Main 60fps interactive Neural Schema renderer
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const { width, height } = canvasSize;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    let tick = 0;
    let rafId = 0;
    let ambientTimer = 0;

    const render = () => {
      if (sleepingRef.current || document.hidden) {
        rafId = 0;
        return;
      }

      tick += 0.016;
      ambientTimer += 1;
      const currentSchema = schemaRef.current;
      const nodes = currentSchema.nodes || [];
      const edges = currentSchema.edges || [];
      const filter = layerFilterRef.current;
      const selected = selectedIdRef.current;
      const hovered = hoveredIdRef.current;
      const focusNodeId = hovered || selected;
      const pal = paletteRef.current;
      const curZoom = zoomRef.current;
      const pan = panRef.current;

      const basePositions = computeBasePositions(nodes);
      const fitScale = Math.min(width / 760, height / 490) * curZoom;
      const cx = width * 0.5 + pan.x;
      const cy = height * 0.48 + pan.y;

      const screenMap = new Map();
      const visibleIds = new Set();
      nodes.forEach((n, idx) => {
        const base = basePositions.get(n.id) || { x: 0, y: 0 };
        const offset = nodeOffsetsRef.current.get(n.id) || { x: 0, y: 0 };
        const breath = n.id === 'ultron_core' ? 0 : Math.sin(tick * 1.4 + idx * 0.7) * 2.2;
        const sx = cx + (base.x + offset.x) * fitScale;
        const sy = cy + (base.y + offset.y) * fitScale + breath;
        const radius =
          n.id === 'ultron_core'
            ? Math.max(22, 28 * Math.min(1.15, fitScale))
            : n.layer === 'memory_fact' || n.layer === 'prediction'
            ? Math.max(8, 10.5 * Math.min(1.15, fitScale))
            : Math.max(13, 16 * Math.min(1.15, fitScale));
        screenMap.set(n.id, { node: n, x: sx, y: sy, r: radius });
        if (nodeMatchesFilter(n, filter)) {
          visibleIds.add(n.id);
        }
      });
      screenPositionsRef.current = screenMap;

      // Ambient synaptic micro-impulses proportional to voice/cognitive activity
      const ambientRate = voiceStateRef.current === 'thinking' ? 14 : voiceStateRef.current === 'idle' ? 32 : 18;
      if (ambientTimer % ambientRate === 0 && edges.length > 0) {
        const activeEdges = edges.filter((e) => e.active && visibleIds.has(e.source) && visibleIds.has(e.target));
        const pickPool = activeEdges.length ? activeEdges : edges;
        const chosen = pickPool[Math.floor(Math.random() * pickPool.length)];
        if (chosen) {
          activeImpulsesRef.current.push({
            source: chosen.source,
            target: chosen.target,
            kind: chosen.kind,
            intensity: 0.65,
            t: 0,
            speed: 0.016 + Math.random() * 0.01,
            burst: false,
          });
        }
      }

      ctx.clearRect(0, 0, width, height);

      // Holographic polar grid backdrop
      ctx.save();
      ctx.strokeStyle = `rgba(${pal.gold[0]}, ${pal.gold[1]}, ${pal.gold[2]}, 0.065)`;
      ctx.lineWidth = 1;
      [115, 225, 330].forEach((rVal, idx) => {
        ctx.beginPath();
        ctx.arc(cx, cy, rVal * fitScale, 0, Math.PI * 2);
        ctx.setLineDash(idx === 1 ? [4, 6] : []);
        ctx.stroke();
      });
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.moveTo(cx - 350 * fitScale, cy);
      ctx.lineTo(cx + 350 * fitScale, cy);
      ctx.moveTo(cx, cy - 230 * fitScale);
      ctx.lineTo(cx, cy + 230 * fitScale);
      ctx.strokeStyle = `rgba(${pal.gold[0]}, ${pal.gold[1]}, ${pal.gold[2]}, 0.04)`;
      ctx.stroke();
      ctx.restore();

      // Determine focused neighbors for edge highlighting
      const connectedToFocus = new Set();
      if (focusNodeId) {
        connectedToFocus.add(focusNodeId);
        edges.forEach((e) => {
          if (e.source === focusNodeId) connectedToFocus.add(e.target);
          if (e.target === focusNodeId) connectedToFocus.add(e.source);
        });
      }

      // Draw synaptic connections
      edges.forEach((edge) => {
        const a = screenMap.get(edge.source);
        const b = screenMap.get(edge.target);
        if (!a || !b) return;
        const edgeVisible = visibleIds.has(edge.source) && visibleIds.has(edge.target);
        const isFocusEdge = focusNodeId && (edge.source === focusNodeId || edge.target === focusNodeId);
        const meta = LAYER_META[edge.kind] || LAYER_META.cognition;
        const alpha = !edgeVisible ? 0.06 : isFocusEdge ? 0.72 : edge.active ? 0.28 : 0.12;
        const { cx: ctrlX, cy: ctrlY } = getEdgeControlPoint(a.x, a.y, b.x, b.y);

        ctx.save();
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.quadraticCurveTo(ctrlX, ctrlY, b.x, b.y);
        ctx.strokeStyle = `rgba(${meta.color[0]}, ${meta.color[1]}, ${meta.color[2]}, ${alpha})`;
        ctx.lineWidth = isFocusEdge ? 2.0 : edge.active ? 1.25 : 0.9;
        if (!edge.active && !isFocusEdge) ctx.setLineDash([4, 5]);
        ctx.stroke();
        ctx.restore();
      });

      // Advance & draw synaptic action-potential impulses
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      for (let i = activeImpulsesRef.current.length - 1; i >= 0; i -= 1) {
        const imp = activeImpulsesRef.current[i];
        imp.t += imp.speed;
        const a = screenMap.get(imp.source);
        const b = screenMap.get(imp.target);
        if (!a || !b || imp.t >= 1) {
          if (b) {
            const curE = nodeEnergyRef.current.get(imp.target) || 0;
            nodeEnergyRef.current.set(imp.target, Math.min(1.5, curE + (imp.burst ? 0.85 : 0.35)));
          }
          activeImpulsesRef.current.splice(i, 1);
          continue;
        }
        const { cx: ctrlX, cy: ctrlY } = getEdgeControlPoint(a.x, a.y, b.x, b.y);
        const head = quadBezierPoint(a.x, a.y, ctrlX, ctrlY, b.x, b.y, imp.t);
        const tail = quadBezierPoint(a.x, a.y, ctrlX, ctrlY, b.x, b.y, Math.max(0, imp.t - 0.18));
        const meta = LAYER_META[imp.kind] || LAYER_META.cognition;

        ctx.beginPath();
        ctx.moveTo(tail.x, tail.y);
        ctx.lineTo(head.x, head.y);
        ctx.strokeStyle = `rgba(${meta.color[0]}, ${meta.color[1]}, ${meta.color[2]}, ${imp.burst ? 0.92 : 0.55})`;
        ctx.lineWidth = imp.burst ? 2.6 : 1.7;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(head.x, head.y, (imp.burst ? 3.2 : 2.1) * imp.intensity, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${pal.bright[0]}, ${pal.bright[1]}, ${pal.bright[2]}, ${imp.burst ? 0.96 : 0.72})`;
        ctx.fill();
      }
      ctx.restore();

      // Draw nodes + HUD core rings + crisp labels
      screenMap.forEach(({ node, x, y, r }, id) => {
        const isVisible = visibleIds.has(id);
        const isSelected = id === selected;
        const isHovered = id === hovered;
        const isFocusNeighbor = !focusNodeId || connectedToFocus.has(id);
        const dimFactor = !isVisible ? 0.2 : isFocusNeighbor ? 1.0 : 0.45;
        const energy = nodeEnergyRef.current.get(id) || 0;
        if (energy > 0) {
          nodeEnergyRef.current.set(id, Math.max(0, energy * 0.94 - 0.005));
        }

        const meta = LAYER_META[node.layer] || LAYER_META.cognition;
        const rgb = node.id === 'ultron_core' ? pal.gold : meta.color;

        ctx.save();
        ctx.globalAlpha = dimFactor;

        // Outer ambient / energy glow halo
        const haloR = r * (2.15 + energy * 0.9 + (isSelected || isHovered ? 0.45 : 0));
        const grad = ctx.createRadialGradient(x, y, r * 0.2, x, y, haloR);
        grad.addColorStop(0, `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${node.active ? 0.42 + energy * 0.28 : 0.14})`);
        grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(x, y, haloR, 0, Math.PI * 2);
        ctx.fill();

        // Ripple ring when receiving a live pulse
        if (energy > 0.2) {
          ctx.beginPath();
          ctx.arc(x, y, r + (1.4 - Math.min(1.0, energy)) * 18, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(${pal.bright[0]}, ${pal.bright[1]}, ${pal.bright[2]}, ${Math.min(0.65, energy * 0.45)})`;
          ctx.lineWidth = 1.4;
          ctx.stroke();
        }

        // Core rotating concentric HUD arcs
        if (node.id === 'ultron_core') {
          ctx.save();
          ctx.translate(x, y);
          ctx.rotate(tick * 0.35);
          ctx.strokeStyle = `rgba(${pal.red[0]}, ${pal.red[1]}, ${pal.red[2]}, 0.78)`;
          ctx.lineWidth = 1.7;
          ctx.beginPath();
          ctx.arc(0, 0, r + 9, 0.2, Math.PI * 0.95);
          ctx.stroke();
          ctx.beginPath();
          ctx.arc(0, 0, r + 9, Math.PI + 0.2, Math.PI * 1.95);
          ctx.stroke();

          ctx.rotate(-tick * 0.7);
          ctx.strokeStyle = `rgba(${pal.gold[0]}, ${pal.gold[1]}, ${pal.gold[2]}, 0.55)`;
          ctx.lineWidth = 1.1;
          ctx.setLineDash([3, 4]);
          ctx.beginPath();
          ctx.arc(0, 0, r + 15, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore();
        }

        // Main node orb body
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fillStyle = node.active ? 'rgba(14, 14, 20, 0.94)' : 'rgba(10, 10, 14, 0.78)';
        ctx.fill();
        ctx.lineWidth = isSelected || isHovered ? 2.4 : 1.5;
        ctx.strokeStyle = isSelected
          ? `rgba(${pal.bright[0]}, ${pal.bright[1]}, ${pal.bright[2]}, 0.98)`
          : `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${node.active ? 0.88 : 0.4})`;
        ctx.stroke();

        // Inner core dot / core label
        if (node.id === 'ultron_core') {
          ctx.fillStyle = `rgba(${pal.bright[0]}, ${pal.bright[1]}, ${pal.bright[2]}, 0.98)`;
          ctx.font = `700 ${Math.max(8, Math.round(9.5 * Math.min(1.1, fitScale)))}px "Inter", system-ui, sans-serif`;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText('ULTRON', x, y);
        } else {
          ctx.beginPath();
          ctx.arc(x, y, Math.max(2.5, r * 0.34), 0, Math.PI * 2);
          ctx.fillStyle = node.active
            ? `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.92)`
            : `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.35)`;
          ctx.fill();
        }

        // Crisp readable pill label underneath node
        const isSatellite = node.layer === 'memory_fact' || node.layer === 'prediction';
        const labelText = node.id === 'ultron_core' ? 'U.L.T.R.O.N CORE' : node.label;
        ctx.font = `${isSatellite ? '500 9.5px' : '600 10.5px'} "Inter", system-ui, sans-serif`;
        const textWidth = ctx.measureText(labelText).width;
        const labelY = y + r + 12;
        const padX = 6;
        const boxW = textWidth + padX * 2;
        const boxH = 15;
        ctx.fillStyle = isSelected ? 'rgba(26, 20, 12, 0.92)' : 'rgba(8, 8, 12, 0.82)';
        ctx.beginPath();
        ctx.roundRect(x - boxW * 0.5, labelY - boxH * 0.5, boxW, boxH, 5);
        ctx.fill();
        if (isSelected || isHovered) {
          ctx.strokeStyle = `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.55)`;
          ctx.lineWidth = 1;
          ctx.stroke();
        }
        ctx.fillStyle = isSelected ? '#FFF4DC' : node.active ? '#EDE6D8' : '#8D857A';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(labelText, x, labelY + 0.5);

        ctx.restore();
      });

      rafId = requestAnimationFrame(render);
    };

    const resumeIfActive = () => {
      if (!sleepingRef.current && !document.hidden && !rafId) {
        rafId = requestAnimationFrame(render);
      }
    };

    document.addEventListener('visibilitychange', resumeIfActive);
    rafId = requestAnimationFrame(render);
    return () => {
      document.removeEventListener('visibilitychange', resumeIfActive);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [canvasSize, sleeping]);

  const hitTestNode = useCallback((clientX, clientY) => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    let best = null;
    let bestDist = Infinity;
    screenPositionsRef.current.forEach((pos, id) => {
      const d = Math.hypot(x - pos.x, y - pos.y);
      if (d <= pos.r + 12 && d < bestDist) {
        best = id;
        bestDist = d;
      }
    });
    return best;
  }, []);

  const handlePointerDown = (e) => {
    const hitId = hitTestNode(e.clientX, e.clientY);
    dragStateRef.current = {
      mode: hitId ? 'node' : 'pan',
      nodeId: hitId,
      startX: e.clientX,
      startY: e.clientY,
      moved: false,
    };
    if (hitId) {
      setSelectedId(hitId);
    }
  };

  const handlePointerMove = (e) => {
    const drag = dragStateRef.current;
    if (!drag.mode) {
      const hitId = hitTestNode(e.clientX, e.clientY);
      if (hitId !== hoveredId) setHoveredId(hitId);
      return;
    }

    const dx = e.clientX - drag.startX;
    const dy = e.clientY - drag.startY;
    if (Math.hypot(dx, dy) > 3) drag.moved = true;
    drag.startX = e.clientX;
    drag.startY = e.clientY;

    if (drag.mode === 'node' && drag.nodeId) {
      const fitScale = Math.min(canvasSize.width / 760, canvasSize.height / 490) * zoomRef.current;
      const prev = nodeOffsetsRef.current.get(drag.nodeId) || { x: 0, y: 0 };
      nodeOffsetsRef.current.set(drag.nodeId, {
        x: prev.x + dx / (fitScale || 1),
        y: prev.y + dy / (fitScale || 1),
      });
    } else if (drag.mode === 'pan') {
      panRef.current = {
        x: panRef.current.x + dx,
        y: panRef.current.y + dy,
      };
    }
  };

  const handlePointerUp = () => {
    dragStateRef.current = { mode: null, nodeId: null, startX: 0, startY: 0, moved: false };
  };

  const handleWheel = (e) => {
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.1 : -0.1;
    setZoom((z) => Math.max(0.6, Math.min(1.85, Number((z + delta).toFixed(2)))));
  };

  const handleResetLayout = () => {
    nodeOffsetsRef.current.clear();
    panRef.current = { x: 0, y: 0 };
    setZoom(1.0);
  };

  const firePulse = useCallback(
    async (source, target, label, kind = 'cognition', intensity = 1.2) => {
      spawnCanvasPulse(source, target, kind, intensity);
      const localItem = {
        id: `local-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
        source,
        target,
        label,
        kind,
        intensity,
        timestamp: new Date().toISOString(),
      };
      setLocalPulses((prev) => [localItem, ...prev].slice(0, 12));
      if (backendLive) {
        apiPost('/api/neural/pulse', { source, target, label, kind, intensity }).catch(() => {});
      }
    },
    [backendLive, spawnCanvasPulse]
  );

  const handleFireCascade = () => {
    const sequence = [
      ['voice_io', 'ultron_core', 'Sensory signal lock', 'sensory', 1.25],
      ['memory_graph', 'llm_brain', 'Associative memory recall', 'memory', 1.15],
      ['ultron_core', 'llm_brain', 'Cognitive synthesis', 'cognition', 1.3],
      ['llm_brain', 'action_agent', 'ReAct execution plan', 'execution', 1.25],
      ['action_agent', 'security_gate', 'Security verification', 'security', 1.2],
      ['security_gate', 'os_control', 'Windows command dispatch', 'execution', 1.25],
    ];
    sequence.forEach((step, idx) => {
      setTimeout(() => {
        firePulse(step[0], step[1], step[2], step[3], step[4]);
      }, idx * 140);
    });
  };

  const handleStimulateNode = (nodeId) => {
    const edges = schema.edges || [];
    const connected = edges.filter((e) => e.source === nodeId || e.target === nodeId);
    if (!connected.length) {
      firePulse(nodeId, 'ultron_core', 'Neural ping', 'signal', 1.2);
      return;
    }
    connected.slice(0, 5).forEach((edge, idx) => {
      const other = edge.source === nodeId ? edge.target : edge.source;
      setTimeout(() => {
        firePulse(nodeId, other, edge.label || 'Synaptic burst', edge.kind || 'signal', 1.25);
      }, idx * 90);
    });
  };

  const selectedNode = useMemo(
    () => (schema.nodes || []).find((n) => n.id === selectedId) || schema.nodes?.[0] || null,
    [schema.nodes, selectedId]
  );

  const hoveredNode = useMemo(
    () => (hoveredId ? (schema.nodes || []).find((n) => n.id === hoveredId) || null : null),
    [schema.nodes, hoveredId]
  );

  const connectedEdges = useMemo(() => {
    if (!selectedNode) return [];
    const nodeMap = new Map((schema.nodes || []).map((n) => [n.id, n]));
    return (schema.edges || [])
      .filter((e) => e.source === selectedNode.id || e.target === selectedNode.id)
      .map((e) => {
        const isOut = e.source === selectedNode.id;
        const peer = nodeMap.get(isOut ? e.target : e.source);
        return {
          ...e,
          direction: isOut ? '→' : '←',
          peerId: peer?.id || (isOut ? e.target : e.source),
          peerLabel: peer?.label || (isOut ? e.target : e.source),
        };
      });
  }, [schema.edges, schema.nodes, selectedNode]);

  const combinedPulses = useMemo(() => {
    const merged = [...(neuralPulses || []), ...localPulses, ...(schema.pulses || [])];
    const seen = new Set();
    const out = [];
    for (const p of merged) {
      if (!p || !p.id || seen.has(p.id)) continue;
      seen.add(p.id);
      out.push(p);
      if (out.length >= 6) break;
    }
    return out;
  }, [neuralPulses, localPulses, schema.pulses]);

  const summary = schema.summary || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, height: '100%', minHeight: 0 }}>
      {/* Top Neural HUD Bar */}
      <div
        className="glass-card"
        style={{
          padding: '10px 14px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <Network size={16} color="#FFCA64" />
            <span style={{ fontWeight: 700, fontSize: 13.5, letterSpacing: '0.12em', color: '#FFCA64' }}>
              NEURAL SCHEMA
            </span>
          </div>
          <span className="pill-badge gold mono">
            {summary.total_nodes || schema.nodes?.length || 0} NODES
          </span>
          <span className="pill-badge mono">
            {summary.total_edges || schema.edges?.length || 0} SYNAPSES
          </span>
          <span className="pill-badge live mono">
            {summary.active_nodes || 0} ACTIVE
          </span>
          <span className="pill-badge mono" style={{ color: '#D8CFC2' }}>
            {summary.active_model || 'offline'}
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          {LAYER_FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              className={`side-tab-btn ${layerFilter === f.id ? 'active' : ''}`}
              onClick={() => setLayerFilter(f.id)}
            >
              {f.label}
            </button>
          ))}

          <div style={{ width: 1, height: 18, background: 'rgba(255,168,56,0.16)', margin: '0 2px' }} />

          <button type="button" className="btn btn-primary" style={{ padding: '5px 10px', fontSize: 11.5 }} onClick={handleFireCascade}>
            <Zap size={13} />
            <span>Fire Cascade</span>
          </button>
          <button
            type="button"
            className="icon-btn"
            style={{ width: 28, height: 28 }}
            title="Zoom In"
            onClick={() => setZoom((z) => Math.min(1.85, Number((z + 0.15).toFixed(2))))}
          >
            <ZoomIn size={13} />
          </button>
          <button
            type="button"
            className="icon-btn"
            style={{ width: 28, height: 28 }}
            title="Zoom Out"
            onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.15).toFixed(2))))}
          >
            <ZoomOut size={13} />
          </button>
          <button
            type="button"
            className="icon-btn"
            style={{ width: 28, height: 28 }}
            title="Reset Topology Layout"
            onClick={handleResetLayout}
          >
            <RotateCcw size={13} />
          </button>
        </div>
      </div>

      {/* Interactive Canvas + Synapse Inspector Split */}
      <div
        style={{
          flex: 1,
          minHeight: 0,
          display: 'grid',
          gridTemplateColumns: 'minmax(0, 1fr) 268px',
          gap: 10,
        }}
      >
        {/* Canvas Viewport */}
        <div
          ref={containerRef}
          className="glass-card"
          style={{
            position: 'relative',
            minHeight: 0,
            overflow: 'hidden',
            background:
              'radial-gradient(circle at 50% 48%, rgba(255, 166, 43, 0.08), rgba(8, 8, 12, 0.72) 68%)',
          }}
        >
          <canvas
            ref={canvasRef}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerLeave={() => {
              handlePointerUp();
              setHoveredId(null);
            }}
            onWheel={handleWheel}
            style={{
              width: '100%',
              height: '100%',
              display: 'block',
              cursor: hoveredId ? 'grab' : 'move',
            }}
          />

          {/* Top-left Layer Legend */}
          <div
            style={{
              position: 'absolute',
              top: 10,
              left: 12,
              display: 'flex',
              gap: 8,
              flexWrap: 'wrap',
              pointerEvents: 'none',
            }}
          >
            {[
              { label: 'Sensory', color: '#68D2FF' },
              { label: 'Cognition', color: '#FFB240' },
              { label: 'Memory', color: '#A886FF' },
              { label: 'Execution', color: '#E84A56' },
            ].map((item) => (
              <span
                key={item.label}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 5,
                  fontSize: 10,
                  color: '#C7BEB0',
                  background: 'rgba(6, 6, 10, 0.72)',
                  padding: '2px 7px',
                  borderRadius: 999,
                  border: '1px solid rgba(255,255,255,0.08)',
                }}
              >
                <span style={{ width: 6, height: 6, borderRadius: '50%', background: item.color }} />
                {item.label}
              </span>
            ))}
          </div>

          {/* Floating Hover Quick Readout */}
          {hoveredNode && (
            <div
              style={{
                position: 'absolute',
                bottom: 10,
                left: 12,
                padding: '6px 10px',
                borderRadius: 9,
                background: 'rgba(8, 8, 13, 0.88)',
                border: '1px solid rgba(255, 198, 100, 0.3)',
                fontSize: 11,
                pointerEvents: 'none',
              }}
            >
              <strong style={{ color: '#FFCA64' }}>{hoveredNode.label}</strong>
              <span style={{ color: '#988F82', marginLeft: 8 }}>{hoveredNode.subtitle}</span>
            </div>
          )}

          <div
            className="mono"
            style={{
              position: 'absolute',
              bottom: 10,
              right: 12,
              fontSize: 10,
              color: '#8D857A',
              pointerEvents: 'none',
            }}
          >
            Drag nodes · Pan canvas · Scroll zoom ({Math.round(zoom * 100)}%)
          </div>
        </div>

        {/* Synapse Inspector Side Card */}
        <div
          className="glass-card"
          style={{
            padding: 12,
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
            minHeight: 0,
            overflowY: 'auto',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span className="section-label">Synapse Inspector</span>
            {selectedNode && (
              <span
                className={`pill-badge ${selectedNode.active ? 'gold' : ''}`}
                style={{ fontSize: 9.5 }}
              >
                {selectedNode.status}
              </span>
            )}
          </div>

          {selectedNode ? (
            <>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                  {selectedNode.layer === 'core' ? (
                    <Cpu size={15} color="#FFCA64" />
                  ) : selectedNode.layer === 'sensory' ? (
                    <Eye size={15} color="#68D2FF" />
                  ) : selectedNode.layer === 'execution' ? (
                    <Shield size={15} color="#E84A56" />
                  ) : (
                    <Brain size={15} color="#FFB240" />
                  )}
                  <span style={{ fontWeight: 700, fontSize: 14, color: '#F2ECE1' }}>{selectedNode.label}</span>
                </div>
                <div style={{ fontSize: 11.5, color: '#988F82', marginTop: 3 }}>{selectedNode.subtitle}</div>
              </div>

              {/* Metrics */}
              <div
                style={{
                  background: 'rgba(6, 6, 10, 0.56)',
                  border: '1px solid rgba(255, 200, 110, 0.12)',
                  borderRadius: 10,
                  padding: '8px 10px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 5,
                }}
              >
                {Object.entries(selectedNode.metrics || {}).map(([k, v]) => (
                  <div
                    key={k}
                    style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 11 }}
                  >
                    <span style={{ color: '#988F82', textTransform: 'capitalize' }}>
                      {k.replace(/_/g, ' ')}
                    </span>
                    <span
                      className="mono"
                      style={{
                        color: '#EDE6D8',
                        textAlign: 'right',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        maxWidth: 140,
                        whiteSpace: 'nowrap',
                      }}
                      title={formatMetricValue(v)}
                    >
                      {formatMetricValue(v)}
                    </span>
                  </div>
                ))}
              </div>

              {/* Contextual Actions */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ width: '100%', padding: '6px 10px', fontSize: 11.5 }}
                  onClick={() => handleStimulateNode(selectedNode.id)}
                >
                  <Zap size={13} />
                  <span>Stimulate Node</span>
                </button>

                {selectedNode.nav_page && onNavigate && (
                  <button
                    type="button"
                    className="btn"
                    style={{ width: '100%', padding: '6px 10px', fontSize: 11.5 }}
                    onClick={() => onNavigate(selectedNode.nav_page)}
                  >
                    <ArrowUpRight size={13} />
                    <span>Open {selectedNode.nav_page.toUpperCase()} Module</span>
                  </button>
                )}

                {selectedNode.layer === 'prediction' &&
                  selectedNode.metrics?.prediction_id &&
                  onExecutePrediction && (
                    <button
                      type="button"
                      className="btn btn-primary"
                      style={{ width: '100%', padding: '6px 10px', fontSize: 11.5 }}
                      onClick={() => onExecutePrediction(selectedNode.metrics.prediction_id)}
                    >
                      <Play size={13} />
                      <span>Run Prediction Now</span>
                    </button>
                  )}

                {selectedNode.id === 'screen_copilot' && onToggleScreenWatch && (
                  <button
                    type="button"
                    className="btn"
                    style={{ width: '100%', padding: '6px 10px', fontSize: 11.5 }}
                    onClick={() => onToggleScreenWatch(!selectedNode.metrics?.enabled)}
                  >
                    <Eye size={13} />
                    <span>
                      {selectedNode.metrics?.enabled ? 'Pause Screen Copilot' : 'Enable Screen Copilot'}
                    </span>
                  </button>
                )}

                {selectedNode.id === 'google_workspace' && onSendChat && (
                  <button
                    type="button"
                    className="btn"
                    style={{ width: '100%', padding: '6px 10px', fontSize: 11.5 }}
                    onClick={() => onSendChat('check my gmail')}
                  >
                    <Mail size={13} />
                    <span>Check Gmail Now</span>
                  </button>
                )}
              </div>

              {/* Connected Pathways */}
              <div>
                <div className="section-label" style={{ marginBottom: 6 }}>
                  Pathways ({connectedEdges.length})
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                  {connectedEdges.map((edge) => (
                    <button
                      key={edge.id}
                      type="button"
                      onClick={() => setSelectedId(edge.peerId)}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 6,
                        padding: '6px 8px',
                        borderRadius: 8,
                        background: 'rgba(10, 10, 15, 0.52)',
                        border: '1px solid rgba(255, 200, 110, 0.12)',
                        color: '#F2ECE1',
                        cursor: 'pointer',
                        fontSize: 11,
                        textAlign: 'left',
                      }}
                    >
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                        <span style={{ color: '#FFCA64' }}>{edge.direction}</span>
                        <span>{edge.peerLabel}</span>
                      </span>
                      <span className="mono" style={{ fontSize: 9.5, color: '#988F82' }}>
                        {edge.label}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </>
          ) : null}
        </div>
      </div>

      {/* Bottom Live Synaptic Signal Ticker */}
      <div
        className="glass-card"
        style={{
          padding: '7px 12px',
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          overflowX: 'auto',
          whiteSpace: 'nowrap',
        }}
      >
        <span
          className="mono"
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 5,
            fontSize: 10,
            color: '#FFCA64',
            flexShrink: 0,
          }}
        >
          <Activity size={12} />
          LIVE SYNAPSES
        </span>
        {combinedPulses.length === 0 ? (
          <span style={{ fontSize: 11, color: '#988F82' }}>
            Neural lattice idling — send a command or click Fire Cascade to watch live cognitive pathways fire.
          </span>
        ) : (
          combinedPulses.map((p) => (
            <span
              key={p.id}
              className="pill-badge"
              style={{ fontSize: 10, flexShrink: 0, color: '#E8DFCF' }}
            >
              <Sparkles size={10} color="#FFCA64" />
              <span className="mono" style={{ color: '#FFCA64' }}>
                {p.source} → {p.target}
              </span>
              {p.label ? <span style={{ color: '#B4AA9D' }}>· {p.label}</span> : null}
            </span>
          ))
        )}
      </div>
    </div>
  );
}
