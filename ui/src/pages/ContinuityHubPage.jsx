import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Clipboard,
  Copy,
  Globe,
  Play,
  Radio,
  RefreshCw,
  Shield,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

function formatTime(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch {
    return iso;
  }
}

export default function ContinuityHubPage({
  backendLive,
  continuitySnapshot,
  onSnapshotUpdate,
}) {
  const [snap, setSnap] = useState(continuitySnapshot || null);
  const [clipText, setClipText] = useState('');
  const [clipList, setClipList] = useState([]);
  const [missionGoal, setMissionGoal] = useState('');
  const [tunnelUrl, setTunnelUrl] = useState('');
  const [tunnelProvider, setTunnelProvider] = useState('tailscale');
  const [awayMeters, setAwayMeters] = useState(60);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (continuitySnapshot) {
      setSnap(continuitySnapshot);
      if (continuitySnapshot.tunnel?.remote_url !== undefined) {
        setTunnelUrl(continuitySnapshot.tunnel.remote_url || '');
      }
      if (continuitySnapshot.tunnel?.provider) {
        setTunnelProvider(continuitySnapshot.tunnel.provider);
      }
      if (continuitySnapshot.proximity?.away_distance_meters) {
        setAwayMeters(continuitySnapshot.proximity.away_distance_meters);
      }
    }
  }, [continuitySnapshot]);

  const loadAll = async () => {
    if (!backendLive) return;
    try {
      const [statusData, clipData] = await Promise.all([
        apiGet('/api/continuity/status'),
        apiGet('/api/continuity/clipboard?limit=15'),
      ]);
      setSnap(statusData);
      setClipList(clipData.items || []);
      setTunnelUrl(statusData.tunnel?.remote_url || '');
      setTunnelProvider(statusData.tunnel?.provider || 'tailscale');
      setAwayMeters(statusData.proximity?.away_distance_meters || 60);
      if (onSnapshotUpdate) onSnapshotUpdate(statusData);
    } catch (err) {
      setNotice(err.message);
    }
  };

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [backendLive]);

  const handleActivateProtocol = async (protocolId) => {
    if (!backendLive) return;
    const res = await apiPost('/api/protocols/activate', { protocol_id: protocolId, source: 'pc' }).catch((e) => {
      setNotice(e.message);
      return null;
    });
    if (res?.protocol) {
      setNotice(`Protocol activated: ${res.protocol.name}`);
      await loadAll();
    }
  };

  const handleStartMission = async (preset = 'custom', customGoal = '') => {
    if (!backendLive) return;
    const goal = (customGoal || missionGoal || 'ULTRON Continuity Diagnostics').trim();
    const res = await apiPost('/api/missions/start', { goal, preset, source: 'pc' }).catch((e) => {
      setNotice(e.message);
      return null;
    });
    if (res?.mission) {
      setMissionGoal('');
      setNotice(`Mission dispatched: ${res.mission.goal}`);
      await loadAll();
    }
  };

  const handleCancelMission = async (missionId) => {
    if (!backendLive) return;
    await apiPost(`/api/missions/${missionId}/cancel`, {}).catch(() => {});
    await loadAll();
  };

  const handlePushClipboard = async () => {
    if (!backendLive || !clipText.trim()) return;
    const res = await apiPost('/api/continuity/clipboard', { text: clipText.trim(), source: 'pc' }).catch((e) => {
      setNotice(e.message);
      return null;
    });
    if (res?.ok) {
      setClipText('');
      setClipList(res.items || []);
      setNotice('Synced to Universal Neural Clipboard (PC <-> iPhone 15).');
    }
  };

  const handleSaveTunnel = async () => {
    if (!backendLive) return;
    const res = await apiPost('/api/continuity/tunnel', {
      remote_url: tunnelUrl,
      provider: tunnelProvider,
      enabled: Boolean(tunnelUrl.trim()),
    }).catch((e) => {
      setNotice(e.message);
      return null;
    });
    if (res?.tunnel) {
      setNotice(res.tunnel.enabled ? '5G Remote Tunnel saved.' : '5G Remote Tunnel disabled.');
      await loadAll();
    }
  };

  const handleToggleProximity = async (enabled) => {
    if (!backendLive) return;
    const res = await apiPost('/api/continuity/proximity', {
      enabled,
      away_distance_meters: Number(awayMeters) || 60,
    }).catch(() => null);
    if (res?.proximity) {
      setNotice(res.proximity.enabled ? 'Follow-Me Proximity Guard armed.' : 'Proximity Guard paused.');
      await loadAll();
    }
  };

  const protocols = snap?.protocols || [
    { id: 'deep_work', name: 'Deep Work Protocol', short_label: 'DEEP WORK', tagline: 'IDE armed, focus audio ready, distractions muted.', accent: 'gold' },
    { id: 'exam_study', name: 'Exam & Study Protocol', short_label: 'STUDY LAB', tagline: 'Flashcards, R&D formulas & verbal quiz mode active.', accent: 'amber' },
    { id: 'overdrive', name: 'Combat Overdrive Protocol', short_label: 'OVERDRIVE', tagline: 'Maximum execution tempo across PC & iPhone 15.', accent: 'crimson' },
    { id: 'night_standby', name: 'Night StandBy Protocol', short_label: 'NIGHT DOCK', tagline: 'Pure #000000 OLED desk clock & overnight guard.', accent: 'gold' },
  ];
  const activeProtocol = snap?.active_protocol;
  const missions = snap?.missions || [];
  const activeMission = snap?.active_mission;
  const prox = snap?.proximity || {};
  const tunnel = snap?.tunnel || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', overflowY: 'auto', paddingRight: 4 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Radio size={18} color="#FFCA64" />
            <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700, letterSpacing: 0.5 }}>
              CONTINUITY, PROTOCOLS & AUTONOMOUS MISSIONS
            </h2>
          </div>
          <div style={{ fontSize: 12, color: '#988F82', marginTop: 2 }}>
            One Brain, Two Bodies — sync protocols, missions, clipboard, 5G tunnel & proximity guard between Windows PC and iPhone 15.
          </div>
        </div>
        <button className="btn-ghost" onClick={loadAll} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      {notice && (
        <div
          className="glass-card"
          style={{ padding: '9px 12px', borderColor: 'rgba(255, 202, 100, 0.35)', fontSize: 12, color: '#FFCA64' }}
        >
          {notice}
        </div>
      )}

      {/* 1. Smart Protocol Modes */}
      <div className="glass-card" style={{ padding: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Sparkles size={13} color="#FFA62B" /> SMART PROTOCOL MODES
          </div>
          <span className="pill-badge mono">ACTIVE: {activeProtocol?.short_label || 'PRIME'}</span>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10 }}>
          {protocols.map((p) => {
            const isActive = activeProtocol?.id === p.id;
            return (
              <button
                key={p.id}
                onClick={() => handleActivateProtocol(p.id)}
                className="glass-card"
                style={{
                  textAlign: 'left',
                  padding: 12,
                  cursor: 'pointer',
                  borderColor: isActive ? '#FFCA64' : 'rgba(255, 168, 56, 0.16)',
                  background: isActive ? 'rgba(255, 166, 43, 0.14)' : 'rgba(10, 10, 15, 0.6)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span className="mono" style={{ fontSize: 10.5, fontWeight: 700, color: p.accent === 'crimson' ? '#E82A38' : '#FFCA64' }}>
                    {p.short_label}
                  </span>
                  {isActive && <CheckCircle2 size={14} color="#FFCA64" />}
                </div>
                <div style={{ fontWeight: 700, fontSize: 13, marginTop: 4, color: '#F2ECE1' }}>{p.name}</div>
                <div style={{ fontSize: 11.5, color: '#988F82', marginTop: 4 }}>{p.tagline}</div>
              </button>
            );
          })}
        </div>
      </div>

      {/* 2. Autonomous Background Mission Runner */}
      <div className="glass-card" style={{ padding: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Play size={13} color="#E82A38" /> AUTONOMOUS BACKGROUND MISSIONS (SYNCED TO DYNAMIC ISLAND)
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <button className="btn-ghost" onClick={() => handleStartMission('system_health', 'PC Health & Telemetry Audit')}>
              Health Audit
            </button>
            <button className="btn-ghost" onClick={() => handleStartMission('workspace_sync', 'PC <-> iPhone Sync')}>
              Full Sync
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
          <input
            className="ultron-input"
            value={missionGoal}
            onChange={(e) => setMissionGoal(e.target.value)}
            placeholder="Dispatch mission (e.g., Audit logs and prepare workspace briefing)..."
            onKeyDown={(e) => e.key === 'Enter' && handleStartMission('custom')}
          />
          <button className="btn-primary" onClick={() => handleStartMission('custom')}>
            Dispatch
          </button>
        </div>

        {activeMission && (
          <div
            style={{
              padding: 10,
              borderRadius: 10,
              background: 'rgba(0,0,0,0.45)',
              border: '1px solid rgba(255, 202, 100, 0.22)',
              marginBottom: 8,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
              <strong style={{ color: '#FFCA64' }}>{activeMission.goal}</strong>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className="mono" style={{ fontSize: 11, color: activeMission.status === 'running' ? '#E82A38' : '#FFCA64' }}>
                  {activeMission.status?.toUpperCase()} · {activeMission.progress_percent}%
                </span>
                {activeMission.status === 'running' && (
                  <button
                    onClick={() => handleCancelMission(activeMission.id)}
                    style={{ background: 'none', border: 'none', color: '#E82A38', cursor: 'pointer' }}
                    title="Cancel Mission"
                  >
                    <XCircle size={15} />
                  </button>
                )}
              </div>
            </div>
            <div style={{ height: 6, borderRadius: 4, background: 'rgba(255,255,255,0.08)', marginTop: 8, overflow: 'hidden' }}>
              <div
                style={{
                  height: '100%',
                  width: `${activeMission.progress_percent || 0}%`,
                  background: 'linear-gradient(90deg, #FFA62B, #E82A38)',
                  transition: 'width 0.25s ease',
                }}
              />
            </div>
            <div style={{ fontSize: 11, color: '#988F82', marginTop: 6 }}>
              {activeMission.current_step_label || activeMission.result_summary}
            </div>
          </div>
        )}

        {missions.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 150, overflowY: 'auto' }}>
            {missions.slice(0, 5).map((m) => (
              <div
                key={m.id}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontSize: 11.5,
                  padding: '6px 8px',
                  borderRadius: 8,
                  background: 'rgba(10,10,15,0.55)',
                }}
              >
                <span>{m.goal}</span>
                <span className="mono" style={{ color: m.status === 'completed' ? '#FFCA64' : '#E82A38' }}>
                  {m.status} ({m.progress_percent}%) · {formatTime(m.updated_at)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 3. Universal Neural Clipboard + 4. 5G Tunnel & Proximity */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: 14 }}>
        <div className="glass-card" style={{ padding: 14 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10 }}>
            <Clipboard size={13} color="#FFCA64" /> UNIVERSAL NEURAL CLIPBOARD
          </div>
          <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
            <input
              className="ultron-input"
              value={clipText}
              onChange={(e) => setClipText(e.target.value)}
              placeholder="Push note, link, or code to iPhone 15..."
              onKeyDown={(e) => e.key === 'Enter' && handlePushClipboard()}
            />
            <button className="btn-primary" onClick={handlePushClipboard}>
              Push
            </button>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 180, overflowY: 'auto' }}>
            {clipList.length === 0 ? (
              <div style={{ fontSize: 12, color: '#988F82' }}>
                No items synced yet — push text here or say "send clipboard to pc" on iPhone 15.
              </div>
            ) : (
              clipList.map((item) => (
                <div
                  key={item.id}
                  style={{
                    padding: '8px 10px',
                    borderRadius: 8,
                    background: 'rgba(0,0,0,0.45)',
                    border: '1px solid rgba(255,168,56,0.14)',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div className="mono" style={{ fontSize: 9.5, color: item.source === 'iphone' ? '#E82A38' : '#FFCA64' }}>
                      {item.source?.toUpperCase()} · {formatTime(item.timestamp)}
                    </div>
                    <div style={{ fontSize: 12, color: '#F2ECE1', wordBreak: 'break-word' }}>{item.text}</div>
                  </div>
                  <button
                    className="icon-btn"
                    title="Copy"
                    onClick={() => navigator.clipboard?.writeText(item.text)}
                  >
                    <Copy size={13} />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
              <Globe size={13} color="#FFCA64" /> ANYWHERE-ON-5G SECURE TUNNEL
            </div>
            <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
              <input
                className="ultron-input"
                value={tunnelUrl}
                onChange={(e) => setTunnelUrl(e.target.value)}
                placeholder="https://your-laptop.ts.net or trycloudflare URL"
              />
              <button className="btn-primary" onClick={handleSaveTunnel}>
                Save
              </button>
            </div>
            <div style={{ fontSize: 11, color: '#988F82' }}>
              Quick 1-liner: <code style={{ color: '#FFCA64' }}>{tunnel.setup_commands?.[tunnelProvider] || 'tailscale funnel --bg 8765'}</code>
            </div>
          </div>

          <div style={{ borderTop: '1px solid rgba(255,168,56,0.14)', paddingTop: 10 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
              <Shield size={13} color="#E82A38" /> FOLLOW-ME PROXIMITY AUTO-LOCK
            </div>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
              <div style={{ fontSize: 12, color: '#F2ECE1' }}>
                Status: <strong style={{ color: prox.enabled ? '#FFCA64' : '#988F82' }}>{prox.enabled ? 'ARMED' : 'OFF'}</strong>
                {prox.last_state ? ` (${prox.last_state.toUpperCase()})` : ''}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <input
                  type="number"
                  className="ultron-input"
                  style={{ width: 78 }}
                  value={awayMeters}
                  onChange={(e) => setAwayMeters(e.target.value)}
                />
                <span style={{ fontSize: 11, color: '#988F82' }}>meters</span>
                <button className="btn-primary" onClick={() => handleToggleProximity(!prox.enabled)}>
                  {prox.enabled ? 'Disarm' : 'Arm Guard'}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
