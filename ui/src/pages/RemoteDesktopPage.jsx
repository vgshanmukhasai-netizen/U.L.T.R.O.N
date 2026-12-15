import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertOctagon,
  BellRing,
  Camera,
  Globe,
  Laptop,
  MapPin,
  MessageSquare,
  Mic,
  Monitor,
  Music,
  Play,
  RefreshCw,
  ShieldCheck,
  ShieldOff,
  Smartphone,
  Square,
  Volume2,
} from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

function formatTs(ts) {
  if (!ts) return '—';
  try {
    return new Date(ts * 1000).toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  } catch {
    return '—';
  }
}

export default function RemoteDesktopPage({
  backendLive,
  remoteDeskStatus,
  iphoneMirrorFrame,
  onStatusUpdate,
  onIphoneFrameUpdate,
}) {
  const [status, setStatus] = useState(
    remoteDeskStatus || {
      pc_stream_active: false,
      allow_pc_control: true,
      iphone_mirror_active: false,
      target_fps: 4,
      pc_frames_sent: 0,
      pc_inputs_dispatched: 0,
      iphone_frames_received: 0,
      last_input_action: '',
      has_iphone_frame: false,
      screen_width: 1920,
      screen_height: 1080,
    }
  );
  const [iphoneFrame, setIphoneFrame] = useState(iphoneMirrorFrame || null);
  const [pcPreviewOn, setPcPreviewOn] = useState(false);
  const [pcPreviewFrame, setPcPreviewFrame] = useState(null);
  const [captureMeta, setCaptureMeta] = useState('');
  const [customUrl, setCustomUrl] = useState('https://');
  const [speakText, setSpeakText] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (remoteDeskStatus) {
      setStatus((prev) => ({ ...prev, ...remoteDeskStatus }));
    }
  }, [remoteDeskStatus]);

  useEffect(() => {
    if (iphoneMirrorFrame && iphoneMirrorFrame.image_b64) {
      setIphoneFrame(iphoneMirrorFrame);
    }
  }, [iphoneMirrorFrame]);

  const loadSnapshot = async () => {
    if (!backendLive) return;
    try {
      const [st, ipf] = await Promise.all([
        apiGet('/api/remotedesk/status'),
        apiGet('/api/remotedesk/iphone-frame?format=json'),
      ]);
      setStatus(st);
      onStatusUpdate?.(st);
      if (ipf?.has_frame && ipf?.image_b64) {
        setIphoneFrame(ipf);
        onIphoneFrameUpdate?.(ipf);
      }
    } catch {
      // keep previous snapshot
    }
  };

  useEffect(() => {
    loadSnapshot();
  }, [backendLive]);

  const captureOneTestFrame = async () => {
    if (!backendLive) {
      setNotice('Backend is offline — start ULTRON API first.');
      return;
    }
    const t0 = performance.now();
    try {
      const res = await apiGet('/api/remotedesk/pc-frame?format=json&max_width=720&quality=55');
      const ms = Math.round(performance.now() - t0);
      if (res?.ok && res?.image_b64) {
        setPcPreviewFrame(res);
        setCaptureMeta(`${res.screen_width}×${res.screen_height} → ${res.width}×${res.height} JPEG · ${ms}ms`);
        setNotice(`Captured test frame #${res.frame_count} in ${ms}ms.`);
        await loadSnapshot();
      } else {
        setNotice(`Capture failed: ${res?.error || 'unknown error'}`);
      }
    } catch (err) {
      setNotice(`Capture test failed: ${err.message}`);
    }
  };

  useEffect(() => {
    if (!backendLive || !pcPreviewOn) return undefined;
    let active = true;
    const pullFrame = async () => {
      const t0 = performance.now();
      try {
        const res = await apiGet('/api/remotedesk/pc-frame?format=json&max_width=640&quality=48');
        const ms = Math.round(performance.now() - t0);
        if (active && res?.ok && res?.image_b64) {
          setPcPreviewFrame(res);
          setCaptureMeta(`${res.screen_width}×${res.screen_height} → ${res.width}×${res.height} JPEG · ${ms}ms`);
        }
      } catch {
        // ignore transient capture miss
      }
    };
    pullFrame();
    const timer = setInterval(pullFrame, 900);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [backendLive, pcPreviewOn]);

  const updateSession = async (patch, label) => {
    try {
      const res = await apiPost('/api/remotedesk/session', patch);
      if (res?.status) {
        setStatus(res.status);
        onStatusUpdate?.(res.status);
      }
      if (label) setNotice(label);
    } catch (err) {
      setNotice(`Session update failed: ${err.message}`);
    }
  };

  const sendIphoneAction = async (action, target = '', text = '', label = '') => {
    try {
      const res = await apiPost('/api/remotedesk/iphone-action', { action, target, text });
      setNotice(
        label ||
          (res?.queued_to_direct
            ? `Sent "${action}" directly to iPhone 15.`
            : `Action "${action}" logged (connect iPhone Direct Link to deliver live).`)
      );
    } catch (err) {
      setNotice(`iPhone action failed: ${err.message}`);
    }
  };

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 14,
        height: '100%',
        overflowY: 'auto',
        paddingRight: 4,
      }}
    >
      {/* Header Bar */}
      <div
        className="glass-card"
        style={{
          padding: 14,
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div
            style={{
              width: 38,
              height: 38,
              borderRadius: 11,
              border: '1px solid rgba(255, 168, 56, 0.36)',
              background: 'rgba(255, 166, 43, 0.10)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#FFCA64',
              flexShrink: 0,
            }}
          >
            <Monitor size={18} />
          </div>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, letterSpacing: 0.6, color: '#F2ECE1' }}>
                U.L.T.R.O.N ANYDESK · BIDIRECTIONAL REMOTE DESKTOP
              </h2>
              <span className={`pill-badge mono ${backendLive ? 'live' : 'warn'}`}>
                {backendLive ? 'BACKEND ONLINE' : 'OFFLINE'}
              </span>
              <span className={`pill-badge mono ${status.allow_pc_control ? 'gold' : 'warn'}`}>
                {status.allow_pc_control ? 'CONTROL ALLOWED' : 'CONTROL LOCKED'}
              </span>
            </div>
            <div style={{ fontSize: 12, color: '#988F82', marginTop: 3 }}>
              Control your Windows 11 laptop from iPhone 15 and mirror your iPhone ULTRON HUD live on PC.
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="btn" onClick={loadSnapshot}>
            <RefreshCw size={13} />
            Refresh
          </button>
          <button
            type="button"
            className="btn btn-danger"
            onClick={() => updateSession({ emergency_stop: true }, 'EMERGENCY STOP: Remote streams & input locked.')}
          >
            <AlertOctagon size={13} />
            EMERGENCY STOP
          </button>
        </div>
      </div>

      {notice && (
        <div
          className="glass-card"
          style={{
            padding: '9px 14px',
            borderColor: 'rgba(255, 202, 100, 0.35)',
            fontSize: 12,
            color: '#FFCA64',
          }}
        >
          {notice}
        </div>
      )}

      {/* Two-Pane Responsive Workspace */}
      <div className="remotedesk-grid">
        {/* LEFT PANE: iPhone 15 Live Mirror & Remote Action Deck */}
        <div
          className="glass-card"
          style={{
            padding: 14,
            display: 'flex',
            flexDirection: 'column',
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Smartphone size={13} color="#FFA62B" />
              iPHONE 15 LIVE MIRROR
            </div>
            <span className={`pill-badge mono ${iphoneFrame?.image_b64 ? 'live' : 'amber'}`}>
              {iphoneFrame?.image_b64
                ? `LIVE · #${iphoneFrame.frame_count || status.iphone_frames_received}`
                : 'STANDBY'}
            </span>
          </div>

          {/* Sleek Dark Titanium iPhone 15 Bezel */}
          <div
            style={{
              width: '100%',
              maxWidth: 230,
              margin: '0 auto',
              borderRadius: 34,
              border: '3px solid rgba(255, 200, 110, 0.24)',
              background: '#050508',
              padding: 10,
              boxShadow: '0 18px 42px rgba(0, 0, 0, 0.72), inset 0 1px 0 rgba(255, 232, 185, 0.12)',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
            }}
          >
            {/* Dynamic Island */}
            <div
              style={{
                width: 68,
                height: 14,
                borderRadius: 999,
                background: '#0F1014',
                border: '1px solid rgba(255, 255, 255, 0.08)',
                marginBottom: 8,
              }}
            />

            {/* Screen Surface */}
            <div
              style={{
                width: '100%',
                aspectRatio: '9 / 17.5',
                borderRadius: 22,
                background: 'radial-gradient(circle at 50% 45%, rgba(255, 166, 43, 0.08), rgba(6, 6, 9, 0.96) 72%)',
                border: '1px solid rgba(255, 200, 110, 0.14)',
                overflow: 'hidden',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              {iphoneFrame?.image_b64 ? (
                <img
                  src={`data:image/jpeg;base64,${iphoneFrame.image_b64}`}
                  alt="Live iPhone 15 Mirror"
                  style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                />
              ) : (
                <div style={{ padding: 18, textAlign: 'center' }}>
                  <Smartphone size={28} color="rgba(255, 166, 43, 0.55)" style={{ marginBottom: 8 }} />
                  <div style={{ fontSize: 12, fontWeight: 600, color: '#F2ECE1' }}>
                    Waiting for iPhone Mirror
                  </div>
                  <div style={{ fontSize: 11, color: '#988F82', marginTop: 6, lineHeight: 1.45 }}>
                    Open AnyDesk on your iPhone 15 and tap “Mirror iPhone Screen to PC”, or click Start Mirror below.
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Start / Stop Mirror Row */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={async () => {
                await updateSession({ iphone_mirror_active: true });
                await sendIphoneAction('start_mirror', '', '', 'Requested iPhone 15 to start mirroring.');
              }}
            >
              <Play size={13} />
              Start Mirror
            </button>
            <button
              type="button"
              className="btn btn-danger"
              onClick={async () => {
                await updateSession({ iphone_mirror_active: false });
                await sendIphoneAction('stop_mirror', '', '', 'Requested iPhone 15 to stop mirroring.');
              }}
            >
              <Square size={13} />
              Stop Mirror
            </button>
          </div>

          {/* Remote iPhone Action Deck */}
          <div
            style={{
              borderTop: '1px solid rgba(255, 200, 110, 0.12)',
              paddingTop: 12,
              display: 'flex',
              flexDirection: 'column',
              gap: 8,
            }}
          >
            <div className="section-label">Remote iPhone Action Deck</div>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(112px, 1fr))',
                gap: 7,
              }}
            >
              <button type="button" className="btn" onClick={() => sendIphoneAction('open_whatsapp', 'whatsapp://', '')}>
                <MessageSquare size={13} color="#4ADE80" />
                WhatsApp
              </button>
              <button type="button" className="btn" onClick={() => sendIphoneAction('open_yt_music', 'youtube-music://', '')}>
                <Music size={13} color="#F87171" />
                YT Music
              </button>
              <button type="button" className="btn" onClick={() => sendIphoneAction('open_maps', 'maps://', '')}>
                <MapPin size={13} color="#38BDF8" />
                Maps
              </button>
              <button type="button" className="btn" onClick={() => sendIphoneAction('voice_assist', '', '')}>
                <Mic size={13} color="#FFA62B" />
                Voice Assist
              </button>
              <button type="button" className="btn" onClick={() => sendIphoneAction('ring_iphone', '', '')}>
                <BellRing size={13} color="#FFCA64" />
                Ring iPhone
              </button>
            </div>

            <div style={{ display: 'flex', gap: 7, marginTop: 2 }}>
              <input
                type="text"
                className="ultron-input"
                value={customUrl}
                onChange={(e) => setCustomUrl(e.target.value)}
                placeholder="https://example.com"
                style={{ flex: 1, padding: '7px 10px', fontSize: 12 }}
              />
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => sendIphoneAction('open_url', customUrl, '')}
                style={{ flexShrink: 0 }}
              >
                <Globe size={13} />
                Open URL
              </button>
            </div>

            <div style={{ display: 'flex', gap: 7 }}>
              <input
                type="text"
                className="ultron-input"
                value={speakText}
                onChange={(e) => setSpeakText(e.target.value)}
                placeholder="Message to speak out loud on iPhone..."
                style={{ flex: 1, padding: '7px 10px', fontSize: 12 }}
              />
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  if (!speakText.trim()) return;
                  sendIphoneAction('speak', '', speakText.trim());
                  setSpeakText('');
                }}
                style={{ flexShrink: 0 }}
              >
                <Volume2 size={13} />
                Speak
              </button>
            </div>
          </div>

          <div
            style={{
              background: 'rgba(6, 6, 10, 0.55)',
              border: '1px solid rgba(255, 200, 110, 0.12)',
              borderRadius: 10,
              padding: '9px 11px',
              fontSize: 11,
              color: '#988F82',
              lineHeight: 1.45,
            }}
          >
            In-app ULTRON screens mirror directly over Wi-Fi Direct/HTTP. For full Home Screen + all-app mirroring over Wi-Fi or 5G Tailscale, open AnyDesk on your iPhone 15 → Mirror iPhone → tap the Whole iPhone Broadcast icon (iOS displays a visible red broadcast indicator in the Dynamic Island). AirPlay on Windows also remains available for local 60 FPS mirroring.
          </div>
        </div>

        {/* RIGHT PANE: Windows Laptop Remote Control Gate & Live Capture Test */}
        <div
          className="glass-card"
          style={{
            padding: 14,
            display: 'flex',
            flexDirection: 'column',
            gap: 12,
          }}
        >
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 8,
            }}
          >
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Laptop size={13} color="#FFA62B" />
              WINDOWS LAPTOP REMOTE CONTROL GATE
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
              <button
                type="button"
                className={`btn ${status.allow_pc_control ? 'btn-primary' : 'btn-danger'}`}
                onClick={() =>
                  updateSession(
                    { allow_pc_control: !status.allow_pc_control },
                    !status.allow_pc_control
                      ? 'Enabled iPhone touch/keyboard control on Windows PC.'
                      : 'Paused remote PC input control.'
                  )
                }
              >
                {status.allow_pc_control ? <ShieldCheck size={13} /> : <ShieldOff size={13} />}
                {status.allow_pc_control ? 'iPhone Control: ALLOWED' : 'iPhone Control: LOCKED'}
              </button>

              <button type="button" className="btn" onClick={captureOneTestFrame}>
                <Camera size={13} />
                Capture Test Frame
              </button>

              <button
                type="button"
                className={`btn ${pcPreviewOn ? 'btn-primary' : ''}`}
                onClick={() => setPcPreviewOn((v) => !v)}
              >
                {pcPreviewOn ? 'Hide Local Preview' : 'Preview PC Feed'}
              </button>
            </div>
          </div>

          {/* 4 Telemetry Metrics Cards */}
          <div className="remotedesk-metrics">
            <div className="glass-card" style={{ padding: '10px 12px', background: 'rgba(6, 6, 10, 0.65)' }}>
              <div className="section-label" style={{ fontSize: 9.5 }}>PC Frames Sent</div>
              <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: '#FFCA64', marginTop: 4 }}>
                {status.pc_frames_sent}
              </div>
            </div>

            <div className="glass-card" style={{ padding: '10px 12px', background: 'rgba(6, 6, 10, 0.65)' }}>
              <div className="section-label" style={{ fontSize: 9.5 }}>Remote Inputs</div>
              <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: '#4ADE80', marginTop: 4 }}>
                {status.pc_inputs_dispatched}
              </div>
            </div>

            <div className="glass-card" style={{ padding: '10px 12px', background: 'rgba(6, 6, 10, 0.65)' }}>
              <div className="section-label" style={{ fontSize: 9.5 }}>Last Action</div>
              <div
                className="mono"
                style={{
                  fontSize: 13,
                  fontWeight: 600,
                  color: '#F2ECE1',
                  marginTop: 7,
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {status.last_input_action || 'idle'}
              </div>
            </div>

            <div className="glass-card" style={{ padding: '10px 12px', background: 'rgba(6, 6, 10, 0.65)' }}>
              <div className="section-label" style={{ fontSize: 9.5 }}>PC Screen</div>
              <div className="mono" style={{ fontSize: 13, fontWeight: 600, color: '#F2ECE1', marginTop: 7 }}>
                {status.screen_width}×{status.screen_height}
              </div>
            </div>
          </div>

          {/* Target FPS Bar */}
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
              padding: '9px 12px',
              borderRadius: 10,
              border: '1px solid rgba(255, 200, 110, 0.14)',
              background: 'rgba(6, 6, 10, 0.58)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: '#F2ECE1' }}>
              <Activity size={14} color="#FFA62B" />
              Target Stream Rate:
              <span className="mono" style={{ fontWeight: 700, color: '#FFCA64' }}>
                {status.target_fps} FPS
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              {[2, 4, 6, 8].map((fps) => (
                <button
                  key={fps}
                  type="button"
                  className={`btn mono ${status.target_fps === fps ? 'btn-primary' : ''}`}
                  style={{ padding: '5px 10px', fontSize: 11 }}
                  onClick={() => updateSession({ target_fps: fps }, `Remote stream target set to ${fps} FPS.`)}
                >
                  {fps} FPS
                </button>
              ))}
            </div>
          </div>

          {/* Live 16:9 Preview Monitor */}
          <div
            style={{
              width: '100%',
              aspectRatio: '16 / 9',
              borderRadius: 12,
              border: '1px solid rgba(255, 200, 110, 0.18)',
              background: 'rgba(4, 4, 7, 0.85)',
              overflow: 'hidden',
              position: 'relative',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            {pcPreviewFrame?.image_b64 ? (
              <>
                <img
                  src={`data:image/jpeg;base64,${pcPreviewFrame.image_b64}`}
                  alt="Windows PC Live Feed Preview"
                  style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                />
                {captureMeta && (
                  <div
                    className="pill-badge live mono"
                    style={{ position: 'absolute', bottom: 10, right: 10 }}
                  >
                    {captureMeta}
                  </div>
                )}
              </>
            ) : (
              <div style={{ padding: 24, textAlign: 'center', maxWidth: 440 }}>
                <Monitor size={36} color="rgba(255, 166, 43, 0.45)" style={{ marginBottom: 10 }} />
                <div style={{ fontSize: 14, fontWeight: 600, color: '#F2ECE1' }}>
                  Windows PC Ready for iPhone Remote Control
                </div>
                <div style={{ fontSize: 12, color: '#988F82', marginTop: 6, lineHeight: 1.5 }}>
                  Open <span style={{ color: '#FFCA64', fontWeight: 600 }}>AnyDesk</span> inside ULTRON on your iPhone 15 to stream this desktop, tap/drag/scroll, right-click, type text, or trigger Windows hotkeys. Click <span style={{ color: '#FFCA64', fontWeight: 600 }}>Capture Test Frame</span> or <span style={{ color: '#FFCA64', fontWeight: 600 }}>Preview PC Feed</span> above to verify live capture right now.
                </div>
                <div className="mono" style={{ fontSize: 10.5, color: '#70685D', marginTop: 10 }}>
                  Last PC frame: {formatTs(status.last_pc_frame_ts)} · Last iPhone frame: {formatTs(status.last_iphone_frame_ts)}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
