import React, { useCallback, useEffect, useState } from 'react';
import {
  Layers,
  Shield,
  Cpu,
  Network,
  Monitor,
  Hammer,
  RefreshCw,
} from 'lucide-react';
import {
  buildPolyglotService,
  fetchPolyglotStatus,
  runCppIk,
  runCppKalman,
  runCsharpInspect,
  runGoProbe,
  runRustAudit,
} from '../api/polyglotClient.ts';
import type {
  CppIkResponse,
  CppKalmanResponse,
  CsharpInspectResponse,
  GoProbeResponse,
  PolyglotStatusResponse,
  RustAuditResponse,
} from '../api/polyglotTypes.ts';

interface PolyglotMeshPageProps {
  backendLive?: boolean;
}

function statusBadgeLabel(status: string): string {
  switch (status) {
    case 'native_binary':
      return 'NATIVE BINARY';
    case 'live_runtime':
      return 'LIVE RUNTIME';
    case 'ios_ci_ready':
      return 'IOS CI READY';
    default:
      return 'SOURCE + BRIDGE';
  }
}

export default function PolyglotMeshPage({ backendLive = false }: PolyglotMeshPageProps) {
  const [status, setStatus] = useState<PolyglotStatusResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  // Rust lab
  const [auditCmd, setAuditCmd] = useState('rm -rf /tmp/cache');
  const [auditRes, setAuditRes] = useState<RustAuditResponse | null>(null);

  // C++ lab
  const [ikX, setIkX] = useState('10');
  const [ikY, setIkY] = useState('10');
  const [ikL1, setIkL1] = useState('10');
  const [ikL2, setIkL2] = useState('10');
  const [ikRes, setIkRes] = useState<CppIkResponse | null>(null);
  const [kalmanInput, setKalmanInput] = useState('1.0, 2.4, 1.7, 2.1, 1.9, 2.0');
  const [kalmanRes, setKalmanRes] = useState<CppKalmanResponse | null>(null);

  // Go lab
  const [probeTargets, setProbeTargets] = useState('127.0.0.1:8765, 127.0.0.1:11434');
  const [probeRes, setProbeRes] = useState<GoProbeResponse | null>(null);

  // C# lab
  const [winRes, setWinRes] = useState<CsharpInspectResponse | null>(null);

  const loadStatus = useCallback(async () => {
    try {
      const data = await fetchPolyglotStatus();
      setStatus(data);
    } catch {
      setMsg('Could not load Polyglot Mesh status.');
    }
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const handleBuild = async (langId: string) => {
    setBusy(true);
    setMsg(`Attempting native build for ${langId.toUpperCase()}...`);
    try {
      const res = await buildPolyglotService(langId);
      if (res.status) setStatus(res.status);
      setMsg(res.ok ? `Built ${langId.toUpperCase()} binary cleanly.` : `${langId.toUpperCase()} build note: ${res.error}`);
    } catch {
      setMsg(`Build call failed for ${langId}.`);
    } finally {
      setBusy(false);
    }
  };

  const handleAudit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await runRustAudit(auditCmd);
      setAuditRes(res);
    } catch {
      setMsg('Rust audit failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleIk = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await runCppIk(Number(ikX), Number(ikY), Number(ikL1), Number(ikL2));
      setIkRes(res);
    } catch {
      setMsg('C++ IK failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleKalman = async () => {
    const nums = kalmanInput
      .split(',')
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isFinite(n));
    if (!nums.length) return;
    setBusy(true);
    try {
      const res = await runCppKalman(nums);
      setKalmanRes(res);
    } catch {
      setMsg('C++ Kalman filter failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleProbe = async (e: React.FormEvent) => {
    e.preventDefault();
    const targets = probeTargets
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    setBusy(true);
    try {
      const res = await runGoProbe(targets);
      setProbeRes(res);
    } catch {
      setMsg('Go device probe failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleWinInspect = async (action: 'health' | 'active-window' | 'list-windows' | 'processes') => {
    setBusy(true);
    try {
      const res = await runCsharpInspect(action);
      setWinRes(res);
    } catch {
      setMsg('C# Win32 inspect failed.');
    } finally {
      setBusy(false);
    }
  };

  const summary = status?.summary || { total: 7, native_ready: 0, bridge_ready: 0, compiled_binaries: 0 };

  return (
    <div
      className="scrollable"
      style={{ height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column', gap: 14, padding: '4px 4px 18px' }}
    >
      {/* Header */}
      <div className="glass-card" style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="section-label">Multi-Language Architecture · Rust · C++ · TypeScript · Go · Swift · C# · Python</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: '#F2ECE1', display: 'flex', alignItems: 'center', gap: 8, marginTop: 2 }}>
              <Layers size={18} color="#FFCA64" />
              <span>ULTRON 7-Language Polyglot Stack</span>
            </div>
            <div className="mono" style={{ fontSize: 11, color: '#988F82', marginTop: 3 }}>
              {summary.total} LANGUAGES · {summary.native_ready} LIVE/RUNTIME · {summary.bridge_ready} BRIDGE-BACKED · {summary.compiled_binaries} COMPILED BINARIES
            </div>
          </div>
          <button type="button" className="btn" onClick={loadStatus} title="Refresh Polyglot Status">
            <RefreshCw size={14} />
            <span>Refresh</span>
          </button>
        </div>

        {msg && (
          <div className="mono" style={{ fontSize: 11, color: '#FFCA64', padding: '6px 10px', borderRadius: 8, background: 'rgba(255, 166, 43, 0.08)', border: '1px solid rgba(255, 166, 43, 0.2)' }}>
            {msg}
          </div>
        )}
      </div>

      {/* 7 Language Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(245px, 1fr))', gap: 10 }}>
        {(status?.languages || []).map((lang) => (
          <div key={lang.id} className="glass-card glass-card-interactive" style={{ padding: 13, display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
              <strong style={{ fontSize: 15, color: '#F2ECE1' }}>{lang.name}</strong>
              <span
                className={`pill-badge mono ${lang.status === 'native_binary' || lang.status === 'live_runtime' ? 'gold' : ''}`}
                style={{ fontSize: 9.5 }}
              >
                {statusBadgeLabel(lang.status)}
              </span>
            </div>
            <div style={{ fontSize: 12, color: '#FFCA64', fontWeight: 600 }}>{lang.strength}</div>
            <div style={{ fontSize: 12, color: '#D8CFC2', lineHeight: 1.4 }}>{lang.application}</div>
            <div className="mono" style={{ fontSize: 10, color: '#988F82', marginTop: 2 }}>
              {lang.source_path} · {lang.files_count} file(s)
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 'auto', paddingTop: 6 }}>
              <span className="mono" style={{ fontSize: 9.5, color: lang.toolchain_installed ? '#FFCA64' : '#988F82' }}>
                {lang.toolchain_installed ? 'TOOLCHAIN OK' : 'CI / BRIDGE'}
              </span>
              {lang.can_build && (
                <button
                  type="button"
                  className="btn"
                  style={{ fontSize: 10.5, padding: '4px 9px' }}
                  disabled={busy || !backendLive}
                  onClick={() => handleBuild(lang.id)}
                >
                  <Hammer size={12} color="#FFCA64" />
                  <span>Build Binary</span>
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Interactive Live Polyglot Lab */}
      <div className="portfolio-grid-2" style={{ gap: 12 }}>
        {/* Rust Security Auditor */}
        <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Shield size={13} color="#FFCA64" /> Rust Security Command Auditor
          </div>
          <form onSubmit={handleAudit} style={{ display: 'flex', gap: 6 }}>
            <input className="ultron-input mono" value={auditCmd} onChange={(e) => setAuditCmd(e.target.value)} style={{ flex: 1, fontSize: 12 }} />
            <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Audit</button>
          </form>
          {auditRes && (
            <div style={{ padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.6)', border: '1px solid rgba(255, 168, 56, 0.16)', fontSize: 12 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span className="mono" style={{ fontWeight: 700, color: auditRes.verdict === 'BLOCK' ? '#F06A72' : '#FFCA64' }}>
                  {auditRes.verdict} · RISK {auditRes.risk_score}/100
                </span>
                <span className="pill-badge mono" style={{ fontSize: 9.5 }}>{auditRes.execution_mode}</span>
              </div>
              {auditRes.findings.length > 0 ? (
                auditRes.findings.map((f, i) => (
                  <div key={i} className="mono" style={{ fontSize: 11, color: '#D8CFC2', marginTop: 4 }}>• {f}</div>
                ))
              ) : (
                <div className="mono" style={{ fontSize: 11, color: '#B4AA9B', marginTop: 4 }}>No risky patterns detected.</div>
              )}
            </div>
          )}
        </div>

        {/* C++ Robotics & DSP Lab */}
        <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Cpu size={13} color="#FFCA64" /> C++ Robotics (2-DOF IK) & Kalman DSP
          </div>
          <form onSubmit={handleIk} style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
            <input className="ultron-input mono" style={{ width: 64 }} value={ikX} onChange={(e) => setIkX(e.target.value)} placeholder="X" />
            <input className="ultron-input mono" style={{ width: 64 }} value={ikY} onChange={(e) => setIkY(e.target.value)} placeholder="Y" />
            <input className="ultron-input mono" style={{ width: 64 }} value={ikL1} onChange={(e) => setIkL1(e.target.value)} placeholder="L1" />
            <input className="ultron-input mono" style={{ width: 64 }} value={ikL2} onChange={(e) => setIkL2(e.target.value)} placeholder="L2" />
            <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Solve IK</button>
          </form>
          {ikRes && (
            <div className="mono" style={{ padding: 8, borderRadius: 8, background: 'rgba(6, 6, 9, 0.6)', fontSize: 11, color: '#E8DFD1' }}>
              {ikRes.reachable
                ? `θ1=${ikRes.theta1_deg}° · θ2=${ikRes.theta2_deg}° · err=${ikRes.error} · ${ikRes.execution_mode}`
                : `Unreachable (dist=${ikRes.distance} > max=${ikRes.max_reach}) · ${ikRes.execution_mode}`}
            </div>
          )}
          <div style={{ display: 'flex', gap: 6 }}>
            <input className="ultron-input mono" style={{ flex: 1, fontSize: 11.5 }} value={kalmanInput} onChange={(e) => setKalmanInput(e.target.value)} />
            <button type="button" className="btn" disabled={busy || !backendLive} onClick={handleKalman}>Kalman Filter</button>
          </div>
          {kalmanRes && kalmanRes.ok && (
            <div className="mono" style={{ padding: 8, borderRadius: 8, background: 'rgba(6, 6, 9, 0.6)', fontSize: 11, color: '#FFCA64' }}>
              Final={kalmanRes.final_estimate} · Var={kalmanRes.variance} · [{(kalmanRes.filtered || []).join(', ')}]
            </div>
          )}
        </div>

        {/* Go Concurrent Device Hub */}
        <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Network size={13} color="#FFCA64" /> Go Concurrent Device Hub
          </div>
          <form onSubmit={handleProbe} style={{ display: 'flex', gap: 6 }}>
            <input className="ultron-input mono" style={{ flex: 1, fontSize: 11.5 }} value={probeTargets} onChange={(e) => setProbeTargets(e.target.value)} />
            <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Probe</button>
          </form>
          {probeRes && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span className="pill-badge mono" style={{ fontSize: 9.5, alignSelf: 'flex-start' }}>{probeRes.execution_mode}</span>
              {probeRes.results.map((r) => (
                <div key={r.target} className="mono" style={{ display: 'flex', justifyContent: 'space-between', padding: '5px 8px', borderRadius: 6, background: 'rgba(6, 6, 9, 0.6)', fontSize: 11 }}>
                  <span style={{ color: '#E8DFD1' }}>{r.target}</span>
                  <span style={{ color: r.reachable ? '#FFCA64' : '#F06A72' }}>
                    {r.reachable ? `ONLINE (${r.rtt_ms} ms)` : 'OFFLINE'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* C# Windows Win32 Control */}
        <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Monitor size={13} color="#FFCA64" /> C# Windows Win32 Control
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-primary" disabled={busy || !backendLive} onClick={() => handleWinInspect('active-window')}>Active Window</button>
            <button type="button" className="btn" disabled={busy || !backendLive} onClick={() => handleWinInspect('list-windows')}>Visible Windows</button>
            <button type="button" className="btn" disabled={busy || !backendLive} onClick={() => handleWinInspect('processes')}>Top Processes</button>
            <button type="button" className="btn" disabled={busy || !backendLive} onClick={() => handleWinInspect('health')}>Win32 Health</button>
          </div>
          {winRes && (
            <pre className="mono" style={{ margin: 0, padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.62)', fontSize: 10.5, color: '#E8DFD1', maxHeight: 165, overflow: 'auto', whiteSpace: 'pre-wrap' }}>
              {JSON.stringify(winRes, null, 2)}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}
