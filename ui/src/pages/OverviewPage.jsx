import React from 'react';
import { Mic, AudioWaveform } from 'lucide-react';
import AICore from '../components/AICore.jsx';
import PersonalityBar from '../components/PersonalityBar.jsx';

function getTimeSalutation() {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) return 'Good morning';
  if (hour >= 12 && hour < 17) return 'Good afternoon';
  return 'Good evening';
}

export default function OverviewPage({
  operatorName,
  personality,
  personalities,
  transitionKey,
  onSelectPersonality,
  voiceState,
  voiceLevel = 0,
  voiceLevelRef = null,
  onMicClick,
  onOpenVoiceMode,
}) {
  const displayName = operatorName || 'Shannu';
  const statusSubtitle =
    voiceState === 'listening'
      ? 'Listening...'
      : voiceState === 'thinking'
      ? 'Processing neural pathways...'
      : voiceState === 'speaking'
      ? 'Speaking...'
      : personality?.tagline || 'Awaiting instructions.';

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'space-between',
        height: '100%',
        minHeight: 0,
        padding: '10px 8px 12px',
      }}
    >
      <div style={{ textAlign: 'center' }}>
        <div
          style={{
            fontSize: 22,
            fontWeight: 600,
            letterSpacing: '0.06em',
            color: '#F2ECE1',
          }}
        >
          {getTimeSalutation()}, <span style={{ color: '#FFCA64' }}>{displayName}</span>
        </div>
        <div style={{ marginTop: 8 }}>
          <PersonalityBar
            personalities={personalities}
            activeId={personality?.id || 'sovereign'}
            onSelect={onSelectPersonality}
          />
        </div>
      </div>

      <div style={{ flex: 1, display: 'grid', placeItems: 'center', minHeight: 0 }}>
        <AICore
          state={voiceState}
          level={voiceLevel}
          levelRef={voiceLevelRef}
          size={400}
          personalityId={personality?.id || 'sovereign'}
          transitionKey={transitionKey}
          onClick={onMicClick}
        />
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
        <div style={{ fontSize: 12.5, color: voiceState === 'listening' ? '#C82832' : '#988F82' }}>
          {statusSubtitle}
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="btn btn-primary" onClick={onMicClick}>
            <Mic size={14} />
            <span>{voiceState === 'listening' ? 'Listening...' : 'Speak to ULTRON'}</span>
          </button>
          <button className="btn" onClick={onOpenVoiceMode}>
            <AudioWaveform size={14} color="#FFCA64" />
            <span>Voice Sanctuary</span>
          </button>
        </div>
      </div>
    </div>
  );
}
