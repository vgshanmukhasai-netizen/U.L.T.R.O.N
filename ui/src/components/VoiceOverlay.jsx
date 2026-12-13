import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Mic, MicOff, Radio, X } from 'lucide-react';
import AICore from './AICore.jsx';

export default function VoiceOverlay({
  voiceState,
  voiceLevel = 0,
  voiceLevelRef = null,
  personality,
  transitionKey,
  recognizedText,
  lastResponse,
  micMuted,
  wakeEnabled,
  sttEngine = 'faster-whisper',
  conversationActive = false,
  onToggleMute,
  onListenNow,
  onToggleWake,
  onClose,
}) {
  const [sampledLevel, setSampledLevel] = useState(voiceLevel);

  useEffect(() => {
    if (!voiceLevelRef) {
      setSampledLevel(voiceLevel);
      return undefined;
    }
    const timer = setInterval(() => {
      setSampledLevel(voiceLevelRef.current);
    }, 90);
    return () => clearInterval(timer);
  }, [voiceLevel, voiceLevelRef]);

  const bars = Array.from({ length: 24 }, (_, idx) => {
    const centerBias = 1 - Math.abs(idx - 11.5) / 12;
    const base = voiceState === 'idle' ? 12 : 24;
    const amp = voiceState === 'listening' || voiceState === 'speaking' ? (0.35 + sampledLevel * 1.1) : 0.25;
    return Math.min(100, Math.round(base + centerBias * 64 * amp * (0.6 + ((idx % 3) * 0.2))));
  });

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      style={{
        position: 'absolute',
        inset: 0,
        zIndex: 40,
        background: 'rgba(5, 5, 8, 0.94)',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: 26,
      }}
    >
      <div style={{ width: '100%', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span className={`pill-badge ${voiceState === 'listening' ? 'warn' : 'gold'}`}>
            VOICE · {voiceState.toUpperCase()}
          </span>
          <span className="pill-badge amber">{sttEngine}</span>
          {conversationActive && <span className="pill-badge gold">HANDS-FREE ACTIVE</span>}
        </div>
        <button className="btn" onClick={onClose}>
          <X size={14} />
          <span>Exit Voice Mode</span>
        </button>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16, maxWidth: 720, width: '100%' }}>
        <AICore
          state={voiceState}
          level={voiceLevel}
          levelRef={voiceLevelRef}
          size={330}
          personalityId={personality?.id || 'sovereign'}
          transitionKey={transitionKey}
          onClick={() => {
            if (!micMuted) onListenNow();
          }}
        />

        <div style={{ display: 'flex', alignItems: 'center', gap: 5, height: 42 }}>
          {bars.map((h, i) => (
            <div
              key={i}
              style={{
                width: 3.5,
                height: `${h}%`,
                borderRadius: 999,
                transition: 'height 90ms linear',
                background:
                  voiceState === 'listening' && i % 5 === 0
                    ? 'linear-gradient(180deg, #C82832, #FFA62B)'
                    : 'linear-gradient(180deg, #FFCA64, #D97E18)',
              }}
            />
          ))}
        </div>

        <div className="glass-card" style={{ width: '100%', padding: 15, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div>
            <div className="section-label">Recognized Speech</div>
            <div style={{ marginTop: 4, fontSize: 13.5, color: '#FFCA64', minHeight: 20 }}>
              {recognizedText || (voiceState === 'listening' ? 'Listening clearly... speak now.' : 'Click the Neural Core or Mic to speak.')}
            </div>
          </div>
          <div style={{ height: 1, background: 'rgba(255,168,56,0.09)' }} />
          <div>
            <div className="section-label">ULTRON Response</div>
            <div style={{ marginTop: 4, fontSize: 13.5, lineHeight: 1.5, color: '#EDE7DC', maxHeight: 120, overflowY: 'auto' }}>
              {lastResponse || 'Awaiting your voice instruction.'}
            </div>
          </div>
        </div>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <button
          className={`btn ${micMuted ? 'btn-danger' : 'btn-primary'}`}
          onClick={onToggleMute}
        >
          {micMuted ? <MicOff size={14} /> : <Mic size={14} />}
          <span>{micMuted ? 'Muted' : 'Mic Active'}</span>
        </button>

        <button
          className={`btn ${wakeEnabled ? 'btn-primary' : ''}`}
          onClick={() => onToggleWake(!wakeEnabled)}
        >
          <Radio size={14} />
          <span>{wakeEnabled ? 'Hey Ultron: Armed' : 'Arm Hey Ultron'}</span>
        </button>

        {!micMuted && (
          <button className="btn btn-danger" onClick={onListenNow}>
            <Mic size={14} />
            <span>Listen Now</span>
          </button>
        )}
      </div>
    </motion.div>
  );
}
