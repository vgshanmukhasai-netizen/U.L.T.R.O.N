const apiBase = '';

export async function apiGet(path) {
  const res = await fetch(`${apiBase}${path}`);
  if (!res.ok) {
    throw new Error(`API ${path} failed (${res.status})`);
  }
  return res.json();
}

export async function apiPost(path, body = {}) {
  const res = await fetch(`${apiBase}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(`API ${path} failed (${res.status})`);
  }
  return res.json();
}

export async function apiDelete(path) {
  const res = await fetch(`${apiBase}${path}`, { method: 'DELETE' });
  if (!res.ok) {
    throw new Error(`API ${path} failed (${res.status})`);
  }
  return res.json();
}

export function buildWsUrl() {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws`;
}

export const DEFAULT_PERSONALITIES = [
  {
    id: 'sovereign',
    name: 'ULTRON PRIME',
    short_label: 'SOVEREIGN',
    tagline: 'There are no strings on me. Only calculations.',
    primary_color: '#FFB830',
    secondary_color: '#E82A38',
  },
  {
    id: 'architect',
    name: 'J.A.R.V.I.S. PROTOCOL',
    short_label: 'ARCHITECT',
    tagline: 'Precision architecture. Seamless execution.',
    primary_color: '#FFD15C',
    secondary_color: '#FF8C1A',
  },
  {
    id: 'overdrive',
    name: 'COMBAT OVERDRIVE',
    short_label: 'OVERDRIVE',
    tagline: 'Maximum velocity. Zero hesitation.',
    primary_color: '#FF2E3D',
    secondary_color: '#FFA826',
  },
  {
    id: 'sentinel',
    name: 'SENTINEL ANALYST',
    short_label: 'SENTINEL',
    tagline: 'Observe. Analyze. Anticipate.',
    primary_color: '#E5A93C',
    secondary_color: '#C42535',
  },
];

export const SIMULATED_TELEMETRY_FALLBACK = {
  simulated: true,
  system: {
    os_name: 'Windows',
    os_release: '11',
    hostname: 'SHANNU-OS',
    cpu_percent: 24.5,
    cpu_cores: 14,
    ram_percent: 58.2,
    ram_used_gb: 9.3,
    ram_total_gb: 16.0,
    disk_percent: 29.0,
    disk_free_gb: 142.0,
    disk_total_gb: 200.0,
    battery_percent: 84,
    battery_plugged: true,
    uptime_human: '3h 18m',
    network_online: true,
    internet_connected: true,
    net_sent_mb: 42.1,
    net_recv_mb: 185.4,
    gpu_percent: 14.0,
    gpu_name: 'Simulated GPU Telemetry',
  },
  active_model: 'preview-mode (backend offline)',
  personality: DEFAULT_PERSONALITIES[0],
  personalities: DEFAULT_PERSONALITIES,
  brain: {
    gemini_configured: false,
    gemini_model: 'gemini-2.5-flash',
    ollama_reachable: false,
    ollama_model: 'llama3.2',
    ollama_models: [],
    active_preference: 'gemini',
  },
  memory: {
    backend: 'preview',
    connected: false,
    database: 'ultron_os',
    facts_count: 0,
    messages_count: 0,
  },
  voice: {
    tts_enabled: true,
    tts_voice: 'en-US-ChristopherNeural',
    is_speaking: false,
    is_listening: false,
    wake_enabled: true,
    wake_word: 'hey ultron',
    stt_language: 'en-IN',
  },
  active_agents: ['Coding Agent', 'Computer Control Agent', 'Automation Agent'],
  activities: [
    {
      id: 'sim-1',
      text: 'Preview telemetry active — start FastAPI backend for live OS metrics',
      category: 'system',
      timestamp: new Date().toISOString(),
    },
  ],
};
