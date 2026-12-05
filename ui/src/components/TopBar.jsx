import React from 'react';
import {
  Pin,
  Minus,
  Maximize2,
  X,
  Volume2,
  VolumeX,
  Radio,
} from 'lucide-react';

export default function TopBar({
  backendLive,
  activeModel,
  warmupState,
  personality,
  voiceState,
  wakeEnabled,
  ttsEnabled,
  pinned,
  onTogglePin,
  onToggleWake,
  onToggleTts,
  onWindowAction,
}) {
  const handleBarMouseDown = (e) => {
    if (e.target.closest('button')) return;
    if (e.button === 0) {
      onWindowAction('drag');
    }
  };

  return (
    <header className="topbar" onMouseDown={handleBarMouseDown}>
      <div className="topbar-brand">
        <img
          src="/ultron-logo.png"
          alt="ULTRON"
          width={18}
          height={18}
          style={{ borderRadius: '50%', display: 'block', flexShrink: 0 }}
        />
        <span className={`status-dot ${backendLive ? '' : 'red'}`} />
        <span style={{ color: '#FFCA64' }}>U L T R O N</span>
        <span className="mono" style={{ color: '#988F82', fontWeight: 500, letterSpacing: '0.14em', fontSize: 10 }}>
          ADMIN: SHANNU
        </span>
        {personality && (
          <span className="mono" style={{ color: '#78736C', fontWeight: 500, letterSpacing: '0.14em', fontSize: 10 }}>
            · {personality.short_label}
          </span>
        )}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
        <span className="pill-badge mono" title="Active AI Model & Warmup Route" style={{ color: '#B4AA9D' }}>
          {warmupState === 'warming'
            ? 'dataset + warming...'
            : warmupState === 'dataset_only'
            ? 'instant-dataset'
            : activeModel || 'gemini-2.5-flash'}
        </span>

        <button
          className={`icon-btn ${wakeEnabled ? 'active' : ''}`}
          title={wakeEnabled ? 'Wake Word Armed ("Hey Ultron")' : 'Arm Wake Word ("Hey Ultron")'}
          onClick={() => onToggleWake(!wakeEnabled)}
        >
          <Radio size={14} />
        </button>

        <button
          className={`icon-btn ${ttsEnabled ? 'active' : ''}`}
          title={ttsEnabled ? 'Mute ULTRON Voice' : 'Unmute ULTRON Voice'}
          onClick={() => onToggleTts(!ttsEnabled)}
        >
          {ttsEnabled ? <Volume2 size={14} /> : <VolumeX size={14} />}
        </button>

        {voiceState !== 'idle' && (
          <span className={`pill-badge ${voiceState === 'listening' ? 'warn' : 'gold'}`}>
            {voiceState.toUpperCase()}
          </span>
        )}

        <div style={{ width: 1, height: 18, background: 'rgba(255,168,56,0.14)', margin: '0 3px' }} />

        <button
          className={`icon-btn ${pinned ? 'red-active' : ''}`}
          title={pinned ? 'Unpin from Top' : 'Pin Above All Windows'}
          onClick={onTogglePin}
        >
          <Pin size={13} />
        </button>
        <button className="icon-btn" title="Hide to System Tray" onClick={() => onWindowAction('minimize')}>
          <Minus size={13} />
        </button>
        <button className="icon-btn" title="Maximize / Restore" onClick={() => onWindowAction('maximize')}>
          <Maximize2 size={13} />
        </button>
        <button className="icon-btn" title="Hide to Tray (Ctrl+Alt+U)" onClick={() => onWindowAction('close')}>
          <X size={13} />
        </button>
      </div>
    </header>
  );
}
