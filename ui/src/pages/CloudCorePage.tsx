import React, { useCallback, useEffect, useState } from 'react';
import {
  Cloud,
  Smartphone,
  Monitor,
  ArrowRightLeft,
  Bell,
  RefreshCw,
  CheckCircle2,
  Server,
  Cpu,
} from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

interface CloudCorePageProps {
  backendLive?: boolean;
  refreshNonce?: number;
}

const TABS = [
  { id: 'architecture', label: 'Architecture & Hybrid Router' },
  { id: 'continuity', label: 'ULTRON Continuity' },
  { id: 'config', label: 'Cloud Config & Push' },
  { id: 'roadmap', label: '10-Phase Roadmap & Deploy' },
];

const VLLM_MODELS = [
  'Qwen/Qwen2.5-14B-Instruct',
  'meta-llama/Llama-3.1-8B-Instruct',
  'deepseek-ai/DeepSeek-R1-Distill-Qwen-14B',
];

export default function CloudCorePage({ backendLive = false, refreshNonce = 0 }: CloudCorePageProps) {
  const [state, setState] = useState<any>(null);
  const [tab, setTab] = useState('architecture');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  // Option C router preview
  const [internetOn, setInternetOn] = useState(true);
  const [laptopOn, setLaptopOn] = useState(false);
  const [taskType, setTaskType] = useState('general');
  const [routeResult, setRouteResult] = useState<any>(null);

  // Continuity handoff + shared memory forms
  const [hofDir, setHofDir] = useState<'pc_to_iphone' | 'iphone_to_pc'>('pc_to_iphone');
  const [hofTopic, setHofTopic] = useState('');
  const [hofSummary, setHofSummary] = useState('');
  const [memContent, setMemContent] = useState('');
  const [memCat, setMemCat] = useState('personal');

  // Config & Push forms
  const [cloudUrl, setCloudUrl] = useState('');
  const [deviceToken, setDeviceToken] = useState('');
  const [vllmModel, setVllmModel] = useState(VLLM_MODELS[0]);
  const [pushTitle, setPushTitle] = useState('');
  const [pushBody, setPushBody] = useState('');

  const loadState = useCallback(async () => {
    try {
      const data = await apiGet('/api/cloud/state');
      setState(data);
      if (data?.config) {
        setCloudUrl(data.config.cloud_url || '');
        setVllmModel(data.config.vllm_model || VLLM_MODELS[0]);
      }
    } catch {
      setMsg('Could not load Cloud Core state.');
    }
  }, []);

  useEffect(() => {
    loadState();
  }, [loadState, refreshNonce]);

  const handlePing = async () => {
    setBusy(true);
    try {
      const res = await apiPost('/api/cloud/health', {});
      setState(res.state);
      setMsg(res.health?.reachable ? 'ULTRON Cloud Core is ONLINE.' : `Cloud Core status: ${res.health?.status}`);
    } catch {
      setMsg('Cloud ping failed.');
    } finally {
      setBusy(false);
    }
  };

  const handlePreviewRoute = async (net = internetOn, lap = laptopOn, task = taskType) => {
    try {
      const res = await apiPost('/api/cloud/route-preview', {
        internet_available: net,
        laptop_online: lap,
        task_type: task,
      });
      setRouteResult(res);
    } catch {
      setMsg('Route preview unavailable.');
    }
  };

  useEffect(() => {
    if (backendLive) handlePreviewRoute(internetOn, laptopOn, taskType);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [backendLive, internetOn, laptopOn, taskType]);

  const handleCreateHandoff = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hofTopic.trim()) return;
    setBusy(true);
    try {
      const res = await apiPost('/api/cloud/handoff', {
        from_device: hofDir === 'pc_to_iphone' ? 'windows-pc' : 'iphone-15',
        to_device: hofDir === 'pc_to_iphone' ? 'iphone-15' : 'windows-pc',
        topic: hofTopic.trim(),
        summary: hofSummary.trim(),
      });
      setState(res.state);
      setHofTopic('');
      setHofSummary('');
      setMsg('Continuity handoff synchronized.');
    } catch {
      setMsg('Handoff failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleAck = async (id: string) => {
    try {
      const res = await apiPost(`/api/cloud/handoff/${encodeURIComponent(id)}/ack`, {});
      setState(res.state);
      setMsg('Handoff resumed & acknowledged.');
    } catch {
      setMsg('Could not acknowledge handoff.');
    }
  };

  const handleSyncMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memContent.trim()) return;
    try {
      const res = await apiPost('/api/cloud/memory/sync', {
        content: memContent.trim(),
        category: memCat,
        source_device: 'windows-pc',
      });
      setState(res.state);
      setMemContent('');
      setMsg('Shared memory queued & synced.');
    } catch {
      setMsg('Memory sync failed.');
    }
  };

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await apiPost('/api/cloud/config', {
        cloud_url: cloudUrl,
        device_token: deviceToken || undefined,
        inference_backend: 'vllm',
        vllm_model: vllmModel,
      });
      setState(res.state);
      setDeviceToken('');
      setMsg('Cloud Core configuration saved.');
    } catch {
      setMsg('Config save failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSendPush = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pushTitle.trim() || !pushBody.trim()) return;
    try {
      const res = await apiPost('/api/cloud/notify-mobile', {
        title: pushTitle.trim(),
        body: pushBody.trim(),
        priority: 'normal',
      });
      setState(res.state);
      setPushTitle('');
      setPushBody('');
      setMsg('Intelligent notification queued for iPhone 15.');
    } catch {
      setMsg('Notification send failed.');
    }
  };

  const healthStatus = state?.last_health?.status || 'not_configured';
  const pendingPc = state?.pending_pc_handoffs || [];

  return (
    <div className="scrollable" style={{ height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column', gap: 14, padding: '4px 4px 18px' }}>
      {/* Header */}
      <div className="glass-card" style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 11 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="section-label">Independent AI Brain · Zero PC Dependency · Option C Hybrid</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: '#F2ECE1', display: 'flex', alignItems: 'center', gap: 8, marginTop: 2 }}>
              <Cloud size={19} color="#FFCA64" />
              <span>ULTRON CLOUD CORE</span>
              <span className="pill-badge gold mono" style={{ fontSize: 9.5 }}>OPTION C HYBRID</span>
            </div>
            <div className="mono" style={{ fontSize: 11, color: '#988F82', marginTop: 3 }}>
              CLOUD: {healthStatus.toUpperCase()} · {pendingPc.length} PENDING HANDOFF(S) · {(state?.shared_memory || []).length} SHARED MEMORIES · vLLM · PostgreSQL · Qdrant · Core ML
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-primary" disabled={busy || !backendLive} onClick={handlePing}>
              <Server size={13} />
              <span>Ping Cloud Core</span>
            </button>
            <button type="button" className="btn" onClick={loadState}><RefreshCw size={13} /></button>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', paddingTop: 4, borderTop: '1px solid rgba(255, 168, 56, 0.12)' }}>
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              className={`side-tab-btn ${tab === t.id ? 'active' : ''}`}
              onClick={() => setTab(t.id)}
              style={{ fontSize: 11.5, padding: '6px 12px' }}
            >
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

      {/* TAB 1: Architecture & Option C Hybrid Router */}
      {tab === 'architecture' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: 10 }}>
            {(state?.specializations || []).map((sp: any) => {
              const Icon = sp.id === 'cloud' ? Cloud : sp.id === 'mobile' ? Smartphone : Monitor;
              return (
                <div key={sp.id} className="glass-card glass-card-interactive" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontWeight: 700, fontSize: 14.5, color: '#F2ECE1' }}>
                    <Icon size={16} color="#FFCA64" />
                    <span>{sp.name}</span>
                  </div>
                  <div className="mono" style={{ fontSize: 10.5, color: '#FFCA64' }}>{sp.role}</div>
                  <div className="mono" style={{ fontSize: 10, color: '#988F82' }}>{sp.stack}</div>
                  <ul style={{ margin: '4px 0 0 16px', padding: 0, fontSize: 12, color: '#D8CFC2', lineHeight: 1.48 }}>
                    {(sp.abilities || []).map((ab: string) => <li key={ab}>{ab}</li>)}
                  </ul>
                </div>
              );
            })}
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Cpu size={13} color="#FFCA64" /> Option C Hybrid Intelligence Router Simulator
            </div>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
              <button type="button" className={`btn ${internetOn ? 'btn-primary' : ''}`} onClick={() => setInternetOn((v) => !v)}>
                Internet: {internetOn ? 'ONLINE' : 'OFFLINE'}
              </button>
              <button type="button" className={`btn ${laptopOn ? 'btn-primary' : ''}`} onClick={() => setLaptopOn((v) => !v)}>
                Laptop: {laptopOn ? 'ONLINE' : 'OFFLINE'}
              </button>
              <select className="ultron-input" value={taskType} onChange={(e) => setTaskType(e.target.value)} style={{ width: 200 }}>
                <option value="general">General Assistant</option>
                <option value="coding">Coding / Dev Studio</option>
                <option value="terminal">Terminal / Automation</option>
                <option value="heavy_research">Heavy Research / Agents</option>
                <option value="camera_vision">Camera Vision</option>
              </select>
            </div>
            {routeResult && (
              <div style={{ padding: 11, borderRadius: 8, background: 'rgba(6, 6, 9, 0.62)', border: '1px solid rgba(255, 168, 56, 0.22)' }}>
                <div className="mono" style={{ fontSize: 12, fontWeight: 700, color: '#FFCA64' }}>
                  ROUTED TO: {routeResult.label} ({routeResult.target})
                </div>
                <div style={{ fontSize: 12, color: '#D8CFC2', marginTop: 3 }}>{routeResult.reason}</div>
                <div className="mono" style={{ fontSize: 10.5, color: '#988F82', marginTop: 3 }}>
                  Windows PC Required: {routeResult.pc_required ? 'YES' : 'NO (Independent)'}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: ULTRON Continuity */}
      {tab === 'continuity' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <ArrowRightLeft size={13} color="#FFCA64" /> Cross-Device Conversation Handoffs
            </div>
            {state?.welcome_banner && (
              <div style={{ padding: 10, borderRadius: 8, background: 'rgba(255, 166, 43, 0.14)', border: '1px solid rgba(255, 202, 100, 0.42)', fontSize: 12.5, color: '#FFCA64' }}>
                {state.welcome_banner}
              </div>
            )}
            <form onSubmit={handleCreateHandoff} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <select className="ultron-input" value={hofDir} onChange={(e) => setHofDir(e.target.value as any)}>
                <option value="pc_to_iphone">Windows PC → iPhone 15</option>
                <option value="iphone_to_pc">iPhone 15 → Windows PC</option>
              </select>
              <input className="ultron-input" placeholder="Conversation topic (e.g. Research Summary)" value={hofTopic} onChange={(e) => setHofTopic(e.target.value)} />
              <textarea className="ultron-input" rows={2} placeholder="Brief summary or context to carry over..." value={hofSummary} onChange={(e) => setHofSummary(e.target.value)} />
              <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Save & Sync Handoff</button>
            </form>
            {(state?.handoffs || []).map((h: any) => (
              <div key={h.id} style={{ padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.58)', border: '1px solid rgba(255, 168, 56, 0.14)', fontSize: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                  <strong style={{ color: '#F2ECE1' }}>{h.topic}</strong>
                  <span className={`pill-badge mono ${h.status === 'pending' ? 'gold' : ''}`} style={{ fontSize: 9.5 }}>{h.status?.toUpperCase()}</span>
                </div>
                <div className="mono" style={{ fontSize: 10, color: '#988F82', marginTop: 2 }}>{h.from_device} → {h.to_device}</div>
                <div style={{ color: '#D8CFC2', marginTop: 3 }}>{h.summary}</div>
                {h.status === 'pending' && (
                  <button type="button" className="btn" style={{ marginTop: 6, fontSize: 11, padding: '4px 9px' }} onClick={() => handleAck(h.id)}>
                    <CheckCircle2 size={12} color="#FFCA64" /> Resume & Acknowledge
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label">Shared Cloud Memory</div>
            <form onSubmit={handleSyncMemory} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <input className="ultron-input" placeholder="Memory or research insight to share with iPhone..." value={memContent} onChange={(e) => setMemContent(e.target.value)} />
              <div style={{ display: 'flex', gap: 6 }}>
                <select className="ultron-input" value={memCat} onChange={(e) => setMemCat(e.target.value)} style={{ flex: 1 }}>
                  <option value="personal">Personal</option>
                  <option value="research">Research</option>
                  <option value="project">Project</option>
                  <option value="reminder">Reminder</option>
                </select>
                <button type="submit" className="btn btn-primary" disabled={!backendLive}>Sync Memory</button>
              </div>
            </form>
            {(state?.shared_memory || []).map((m: any) => (
              <div key={m.id} style={{ padding: 8, borderRadius: 8, background: 'rgba(6, 6, 9, 0.55)', fontSize: 12, color: '#E8DFD1' }}>
                <span className="pill-badge gold mono" style={{ fontSize: 9, marginRight: 6 }}>{m.category}</span>
                {m.content}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: Cloud Config & APNs Push */}
      {tab === 'config' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
            <div className="section-label">Cloud Core VPS Connection (Zero Mobile API Keys)</div>
            <form onSubmit={handleSaveConfig} style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
              <input className="ultron-input mono" placeholder="https://cloud.yourdomain.com or http://VPS_IP:8800" value={cloudUrl} onChange={(e) => setCloudUrl(e.target.value)} />
              <input className="ultron-input mono" type="password" placeholder="Short-lived device token (leave blank to keep)" value={deviceToken} onChange={(e) => setDeviceToken(e.target.value)} />
              <select className="ultron-input mono" value={vllmModel} onChange={(e) => setVllmModel(e.target.value)}>
                {VLLM_MODELS.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
              <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Save Cloud Configuration</button>
            </form>
            <div style={{ fontSize: 11.5, color: '#988F82', lineHeight: 1.45 }}>
              Model provider keys (Gemini/vLLM) live strictly on the Cloud Core server — never embedded inside the iPhone app.
            </div>
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Bell size={13} color="#FFCA64" /> Intelligent iPhone Push Notification
            </div>
            <form onSubmit={handleSendPush} style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
              <input className="ultron-input" placeholder="Notification title" value={pushTitle} onChange={(e) => setPushTitle(e.target.value)} />
              <textarea className="ultron-input" rows={2} placeholder="Message for iPhone 15..." value={pushBody} onChange={(e) => setPushBody(e.target.value)} />
              <button type="submit" className="btn btn-primary" disabled={!backendLive}>Send to iPhone</button>
            </form>
            {(state?.mobile_notifications || []).slice(0, 4).map((n: any) => (
              <div key={n.id} style={{ padding: 7, borderRadius: 7, background: 'rgba(6, 6, 9, 0.55)', fontSize: 11.5, color: '#D8CFC2' }}>
                <strong style={{ color: '#FFCA64' }}>{n.title}:</strong> {n.body}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: 10-Phase Roadmap & Deploy */}
      {tab === 'roadmap' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div className="section-label">10-Phase Cloud Core Development Roadmap</div>
            {(state?.roadmap || []).map((r: any) => (
              <div key={r.phase} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 9px', borderRadius: 7, background: 'rgba(6, 6, 9, 0.55)', fontSize: 12 }}>
                <span style={{ color: '#E8DFD1' }}>
                  <span className="mono" style={{ color: '#FFCA64', marginRight: 6 }}>#{r.phase}</span>
                  {r.title}
                </span>
                <span className={`pill-badge mono ${r.status === 'completed' ? 'gold' : ''}`} style={{ fontSize: 9.5, textTransform: 'uppercase' }}>
                  {r.status}
                </span>
              </div>
            ))}
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="section-label">Deploy Standalone Cloud Core (Docker + PostgreSQL + Qdrant + vLLM)</div>
            <pre className="mono" style={{ margin: 0, padding: 10, borderRadius: 8, background: 'rgba(6, 6, 9, 0.72)', fontSize: 11, color: '#FFCA64', whiteSpace: 'pre-wrap' }}>
{`cd cloud_core

# Standard VPS (FastAPI + PostgreSQL + Qdrant)
docker compose up -d

# With GPU vLLM inference (Qwen/Qwen2.5-14B-Instruct)
docker compose --profile gpu up -d

# Issue a short-lived iPhone device token (zero mobile API keys)
curl -X POST http://localhost:8800/cloud/auth/token \\
  -H "Content-Type: application/json" \\
  -d '{"device_id":"iphone-15","role":"mobile"}'`}
            </pre>
            <div style={{ fontSize: 11.5, color: '#B4AA9B', lineHeight: 1.45 }}>
              Native iOS client ready at <span className="mono" style={{ color: '#FFCA64' }}>ios/UltronIOS/Services/CloudCoreClient.swift</span>.
              Note: iOS suspends background wake-word listening; use Siri/App Intents, Live Activities, and APNs push notifications for instant wakeups.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
