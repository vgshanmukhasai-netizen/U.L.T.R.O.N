import React, { useCallback, useEffect, useState } from 'react';
import {
  Zap,
  HeartPulse,
  Mic,
  RefreshCw,
  Wrench,
  Activity,
} from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

interface SelfHealPageProps {
  backendLive?: boolean;
}

const TABS = [
  { id: 'health', label: 'ULTRON Self-Heal Status' },
  { id: 'reflex', label: 'Layer 1 Reflex vs Layer 2 AI' },
  { id: 'voice', label: 'Wake-Word, Mic & VAD' },
];

export default function SelfHealPage({ backendLive = false }: SelfHealPageProps) {
  const [data, setData] = useState<any>(null);
  const [tab, setTab] = useState('health');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  // Reflex router tester
  const [reflexInput, setReflexInput] = useState('what time is it');
  const [reflexRes, setReflexRes] = useState<any>(null);

  const loadStatus = useCallback(async () => {
    try {
      const res = await apiGet('/api/self-heal/status');
      setData(res);
    } catch {
      setMsg('Could not load ULTRON Self-Heal status.');
    }
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const handleRecover = async () => {
    setBusy(true);
    setMsg('Running safe Self-Heal recovery...');
    try {
      const res = await apiPost('/api/self-heal/recover', {});
      setData({
        ...res.after,
        reflex: res.reflex,
        voice_pipeline: res.voice_pipeline,
      });
      setMsg(`Self-Heal completed: ${(res.actions_taken || []).length} check/recovery step(s).`);
    } catch {
      setMsg('Self-Heal recovery failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleTestReflex = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reflexInput.trim()) return;
    try {
      const res = await apiPost('/api/reflex/test', { text: reflexInput.trim() });
      setReflexRes(res);
    } catch {
      setMsg('Reflex test failed.');
    }
  };

  const handleVoiceConfig = async (patch: Record<string, any>) => {
    try {
      const res = await apiPost('/api/voice-pipeline/config', patch);
      setData((prev: any) => ({ ...(prev || {}), voice_pipeline: res.state }));
      setMsg('Voice pipeline settings saved.');
    } catch {
      setMsg('Could not save voice pipeline config.');
    }
  };

  const handleCalibrate = async () => {
    setBusy(true);
    setMsg('Sampling ambient room noise floor...');
    try {
      const res = await apiPost('/api/voice-pipeline/calibrate', {});
      setData((prev: any) => ({ ...(prev || {}), voice_pipeline: res.state }));
      setMsg(res.detail || `Noise floor: ${res.noise_floor}`);
    } catch {
      setMsg('Calibration failed.');
    } finally {
      setBusy(false);
    }
  };

  const health = data?.system_health || 'GOOD';
  const reflex = data?.reflex || { reflex_hits: 0, intelligence_escalations: 0, api_calls_saved: 0, avg_reflex_ms: 0, recent_events: [] };
  const vp = data?.voice_pipeline || { config: {}, microphones: [], engines: {} };
  const vpCfg = vp.config || {};

  return (
    <div className="scrollable" style={{ height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column', gap: 14, padding: '4px 4px 18px' }}>
      {/* Header */}
      <div className="glass-card" style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 11 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="section-label">2-Layer Reflex Engine · Streaming Voice Pipeline · Real Telemetry</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: '#F2ECE1', display: 'flex', alignItems: 'center', gap: 8, marginTop: 2 }}>
              <Zap size={19} color="#FFCA64" />
              <span>Reflex & ULTRON Self-Heal</span>
              <span className={`pill-badge mono ${health === 'GOOD' ? 'gold' : ''}`} style={{ fontSize: 9.5, color: health === 'ATTENTION' ? '#F06A72' : undefined }}>
                {health}
              </span>
            </div>
            <div className="mono" style={{ fontSize: 11, color: '#988F82', marginTop: 3 }}>
              RESPONSE LATENCY: {Number(data?.avg_latency_seconds || 0).toFixed(2)}s · {reflex.api_calls_saved || 0} API CALLS SAVED · {data?.failed_commands_count || 0} FAILED CMD(S)
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-primary" disabled={busy || !backendLive} onClick={handleRecover}>
              <Wrench size={13} />
              <span>Run Self-Heal Recovery</span>
            </button>
            <button type="button" className="btn" onClick={loadStatus}><RefreshCw size={13} /></button>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', paddingTop: 4, borderTop: '1px solid rgba(255, 168, 56, 0.12)' }}>
          {TABS.map((t) => (
            <button key={t.id} type="button" className={`side-tab-btn ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)} style={{ fontSize: 11.5, padding: '6px 12px' }}>
              {t.label}
            </button>
          ))}
        </div>

        {msg && (
          <div className="mono" style={{ fontSize: 11, color: '#FFCA64', padding: '6px 10px', borderRadius: 8, background: 'rgba(255, 166, 43, 0.08)', border: '1px solid rgba(255, 166, 43, 0.2)' }}>
            {msg}
          </div>
        )}
      </div>

      {/* TAB 1: Real-Measurement ULTRON Self-Heal Status */}
      {tab === 'health' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label"><HeartPulse size={12} color="#FFCA64" style={{ verticalAlign: 'middle', marginRight: 5 }} />Real Live Measurements</div>
            <pre className="mono" style={{ margin: 0, padding: 12, borderRadius: 8, background: 'rgba(6, 6, 9, 0.78)', border: '1px solid rgba(255, 168, 56, 0.24)', fontSize: 12, color: '#FFCA64', whiteSpace: 'pre-wrap' }}>
              {data?.status_banner || 'ULTRON STATUS\nMeasuring live subsystems...'}
            </pre>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {(data?.components || []).map((c: any) => (
                <div key={c.name} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 10px', borderRadius: 7, background: 'rgba(6, 6, 9, 0.55)', fontSize: 12 }}>
                  <div>
                    <strong style={{ color: '#F2ECE1' }}>{c.name}</strong>
                    <div style={{ fontSize: 10.5, color: '#988F82' }}>{c.detail}</div>
                  </div>
                  <span className="pill-badge mono" style={{ fontSize: 9.5, color: c.status === 'ONLINE' ? '#FFCA64' : c.status === 'OFFLINE' ? '#F06A72' : '#D8CFC2' }}>
                    {c.status}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="section-label"><Activity size={12} color="#FFCA64" style={{ verticalAlign: 'middle', marginRight: 5 }} />Recovery Log</div>
              {(data?.healing_log || []).length === 0 ? (
                <div style={{ fontSize: 12, color: '#988F82' }}>No recovery runs yet. Click <strong>Run Self-Heal Recovery</strong> anytime to reset TTS, verify memory, and re-bind the default mic.</div>
              ) : (
                (data?.healing_log || []).slice(0, 6).map((h: any, idx: number) => (
                  <div key={idx} style={{ padding: 8, borderRadius: 7, background: 'rgba(6, 6, 9, 0.55)', fontSize: 11.5, color: '#D8CFC2' }}>
                    <div className="mono" style={{ fontSize: 10, color: '#FFCA64' }}>{h.before_health} → {h.after_health}</div>
                    <div>{(h.actions_taken || []).join(' · ')}</div>
                  </div>
                ))
              )}
            </div>

            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div className="section-label">Recent Failed Commands</div>
              {(data?.failed_commands || []).length === 0 ? (
                <div style={{ fontSize: 12, color: '#988F82' }}>Zero failed commands recorded.</div>
              ) : (
                (data?.failed_commands || []).slice(0, 6).map((f: any, idx: number) => (
                  <div key={idx} className="mono" style={{ padding: 6, borderRadius: 6, background: 'rgba(6, 6, 9, 0.55)', fontSize: 10.5, color: '#F06A72' }}>
                    {f.command} — {f.error}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Layer 1 Reflex vs Layer 2 Intelligence */}
      {tab === 'reflex' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 8 }}>
            {[
              ['Layer 1 Reflex Hits', reflex.reflex_hits || 0],
              ['API Calls Saved', reflex.api_calls_saved || 0],
              ['Avg Reflex Latency', `${reflex.avg_reflex_ms || 0} ms`],
              ['Layer 2 Escalations', reflex.intelligence_escalations || 0],
              ['Streaming Sentence TTS', vpCfg.streaming_tts_enabled ? 'ON' : 'OFF'],
            ].map(([lbl, val]) => (
              <div key={String(lbl)} className="glass-card" style={{ padding: '10px 12px' }}>
                <div className="section-label" style={{ fontSize: 9.5 }}>{lbl}</div>
                <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: '#FFCA64', marginTop: 2 }}>{val}</div>
              </div>
            ))}
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
            <div className="section-label">Test Reflex Engine Routing (Layer 1 vs Layer 2)</div>
            <form onSubmit={handleTestReflex} style={{ display: 'flex', gap: 6 }}>
              <input className="ultron-input" value={reflexInput} onChange={(e) => setReflexInput(e.target.value)} placeholder="Try 'what time is it' or 'explain neural networks'..." style={{ flex: 1 }} />
              <button type="submit" className="btn btn-primary" disabled={!backendLive}>Test Route</button>
            </form>
            {reflexRes && (
              <div style={{ padding: 10, borderRadius: 8, background: 'rgba(6, 6, 9, 0.62)', fontSize: 12 }}>
                <div className="mono" style={{ fontWeight: 700, color: reflexRes.classification?.layer === 'layer_1_reflex' ? '#FFCA64' : '#9CC2FF' }}>
                  {reflexRes.classification?.layer?.toUpperCase()} ({reflexRes.classification?.intent})
                </div>
                <div style={{ color: '#D8CFC2', marginTop: 3 }}>{reflexRes.classification?.reason}</div>
                {reflexRes.preview && (
                  <div className="mono" style={{ fontSize: 11, color: '#FFCA64', marginTop: 4 }}>
                    Preview ({reflexRes.preview.latency_ms} ms): "{reflexRes.preview.reply}"
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: Wake-Word, Mic & VAD Calibration */}
      {tab === 'voice' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
            <div className="section-label"><Mic size={12} color="#FFCA64" style={{ verticalAlign: 'middle', marginRight: 5 }} />Microphone & VAD Calibration</div>
            <label style={{ fontSize: 12, color: '#D8CFC2', display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span>Input Microphone ({(vp.microphones || []).length} detected)</span>
              <select
                className="ultron-input"
                value={vpCfg.mic_device_index ?? ''}
                onChange={(e) => {
                  const idx = e.target.value === '' ? null : Number(e.target.value);
                  const found = (vp.microphones || []).find((m: any) => m.index === idx);
                  handleVoiceConfig({ mic_device_index: idx, mic_device_name: found?.name || 'Default Input' });
                }}
              >
                <option value="">System Default Input</option>
                {(vp.microphones || []).map((m: any) => (
                  <option key={m.index} value={m.index}>{m.name} ({m.sample_rate} Hz)</option>
                ))}
              </select>
            </label>

            <label style={{ fontSize: 12, color: '#D8CFC2', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>Wake Sensitivity: <span className="mono" style={{ color: '#FFCA64' }}>{vpCfg.sensitivity ?? 0.65}</span></span>
              <input
                type="range"
                min={0.1}
                max={1.0}
                step={0.05}
                value={vpCfg.sensitivity ?? 0.65}
                onChange={(e) => handleVoiceConfig({ sensitivity: Number(e.target.value) })}
              />
            </label>

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <label style={{ fontSize: 11.5, color: '#D8CFC2', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <span className="mono" style={{ color: '#988F82' }}>FRAME</span>
                <select className="ultron-input" value={vpCfg.frame_size || 512} onChange={(e) => handleVoiceConfig({ frame_size: Number(e.target.value) })}>
                  <option value={320}>320 (20ms)</option>
                  <option value={512}>512 (32ms)</option>
                  <option value={1280}>1280 (80ms)</option>
                </select>
              </label>
              <label style={{ fontSize: 11.5, color: '#D8CFC2', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <span className="mono" style={{ color: '#988F82' }}>SILENCE</span>
                <select className="ultron-input" value={vpCfg.silence_timeout_ms || 750} onChange={(e) => handleVoiceConfig({ silence_timeout_ms: Number(e.target.value) })}>
                  <option value={450}>450 ms</option>
                  <option value={750}>750 ms</option>
                  <option value={1100}>1100 ms</option>
                </select>
              </label>
            </div>

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button
                type="button"
                className={`btn ${vpCfg.streaming_tts_enabled ? 'btn-primary' : ''}`}
                onClick={() => handleVoiceConfig({ streaming_tts_enabled: !vpCfg.streaming_tts_enabled })}
              >
                Streaming TTS: {vpCfg.streaming_tts_enabled ? 'ON' : 'OFF'}
              </button>
              <button type="button" className="btn" disabled={busy || !backendLive} onClick={handleCalibrate}>
                Calibrate Noise Floor
              </button>
            </div>
            <div className="mono" style={{ fontSize: 10.5, color: '#988F82' }}>
              Current ambient noise floor: {vpCfg.noise_floor ?? 0.008}
            </div>
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="section-label">Local Wake-Word & VAD Engines</div>
            {Object.entries(vp.engines || {}).map(([name, ok]) => (
              <div key={name} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 9px', borderRadius: 7, background: 'rgba(6, 6, 9, 0.55)', fontSize: 12 }}>
                <span className="mono" style={{ color: '#E8DFD1' }}>{name}</span>
                <span className="mono" style={{ color: ok ? '#FFCA64' : '#988F82' }}>{ok ? 'INSTALLED' : 'OPTIONAL'}</span>
              </div>
            ))}
            <div style={{ fontSize: 11.5, color: '#B4AA9B', marginTop: 4, lineHeight: 1.45 }}>
              Note: On Windows, the local Reflex & wake-word engine runs continuously. On iPhone 15, iOS suspends background apps — continuous custom wake-word listening cannot run while closed/suspended, so rely on Siri / App Intents & Live Activities.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
