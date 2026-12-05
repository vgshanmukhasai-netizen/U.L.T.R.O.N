import React, { useEffect, useState } from 'react';
import { Settings, Save, ShieldCheck, Zap } from 'lucide-react';

export default function SettingsPage({ telemetry, onSaveSettings }) {
  const brain = telemetry?.brain || {};
  const voice = telemetry?.voice || {};
  const security = telemetry?.security || {};

  const [provider, setProvider] = useState(brain.active_preference || 'gemini');
  const [sttLanguage, setSttLanguage] = useState(voice.stt_language || 'en-IN');
  const [wakeWord, setWakeWord] = useState(voice.wake_word || 'hey ultron');
  const [ttsVoice, setTtsVoice] = useState(voice.tts_voice || 'en-US-ChristopherNeural');
  const [fullAutonomous, setFullAutonomous] = useState(Boolean(security.full_autonomous));
  const [savedNotice, setSavedNotice] = useState('');

  useEffect(() => {
    if (typeof security.full_autonomous === 'boolean') {
      setFullAutonomous(security.full_autonomous);
    }
  }, [security.full_autonomous]);

  const handleSave = async (e) => {
    e.preventDefault();
    await onSaveSettings({
      provider,
      stt_language: sttLanguage,
      wake_word: wakeWord,
      tts_voice: ttsVoice,
      full_autonomous: fullAutonomous,
    });
    setSavedNotice('Settings applied to live ULTRON core.');
    setTimeout(() => setSavedNotice(''), 2500);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', minHeight: 0 }}>
      <div>
        <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
          <Settings size={18} color="#FFB830" /> System &amp; Neural Settings
        </h2>
        <div style={{ fontSize: 12, color: '#9F9588', marginTop: 3 }}>
          Tune LLM routing, OS autonomy level, speech recognition accent, wake phrase, and voice persona for Shannu.
        </div>
      </div>

      {savedNotice && (
        <div className="pill-badge gold" style={{ alignSelf: 'flex-start' }}>
          {savedNotice}
        </div>
      )}

      <form onSubmit={handleSave} className="glass-card scrollable" style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="section-label">System Control Mode (Admin Authority)</span>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
            <button
              type="button"
              onClick={() => setFullAutonomous(false)}
              className="glass-card-interactive"
              style={{
                padding: 12,
                textAlign: 'left',
                cursor: 'pointer',
                color: '#EDE7DC',
                borderColor: !fullAutonomous ? 'rgba(255, 184, 48, 0.7)' : undefined,
                background: !fullAutonomous ? 'rgba(255, 184, 48, 0.08)' : undefined,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 600, fontSize: 13 }}>
                <ShieldCheck size={15} color="#FFB830" /> Supervised (Recommended)
              </div>
              <div style={{ fontSize: 11.5, color: '#9F9588', marginTop: 4 }}>
                Apps, settings, files &amp; reads auto-run. Destructive / HIGH-risk actions ask Shannu first.
              </div>
            </button>

            <button
              type="button"
              onClick={() => setFullAutonomous(true)}
              className="glass-card-interactive"
              style={{
                padding: 12,
                textAlign: 'left',
                cursor: 'pointer',
                color: '#EDE7DC',
                borderColor: fullAutonomous ? 'rgba(232, 42, 56, 0.75)' : undefined,
                background: fullAutonomous ? 'rgba(232, 42, 56, 0.1)' : undefined,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 600, fontSize: 13 }}>
                <Zap size={15} color="#E82A38" /> Full Autonomous (Admin Override)
              </div>
              <div style={{ fontSize: 11.5, color: '#9F9588', marginTop: 4 }}>
                Hands-free JARVIS authority: ULTRON executes all Windows commands with full audit logging.
              </div>
            </button>
          </div>
        </div>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="section-label">Primary AI Backend Route</span>
          <select className="ultron-input" value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="gemini">Gemini Cloud (with Ollama fallback)</option>
            <option value="ollama">Local Ollama First (with Gemini fallback)</option>
            <option value="auto">Auto</option>
          </select>
        </label>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="section-label">Speech Recognition Language / Accent</span>
          <select className="ultron-input" value={sttLanguage} onChange={(e) => setSttLanguage(e.target.value)}>
            <option value="en-IN">English (India) — en-IN (Recommended)</option>
            <option value="en-US">English (United States) — en-US</option>
            <option value="en-GB">English (United Kingdom) — en-GB</option>
            <option value="hi-IN">Hindi (India) — hi-IN</option>
            <option value="te-IN">Telugu (India) — te-IN</option>
            <option value="es-ES">Spanish — es-ES</option>
            <option value="fr-FR">French — fr-FR</option>
            <option value="de-DE">German — de-DE</option>
            <option value="ja-JP">Japanese — ja-JP</option>
          </select>
        </label>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="section-label">Wake Word Phrase</span>
          <input className="ultron-input" value={wakeWord} onChange={(e) => setWakeWord(e.target.value)} />
        </label>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="section-label">Edge TTS Voice Persona</span>
          <select className="ultron-input" value={ttsVoice} onChange={(e) => setTtsVoice(e.target.value)}>
            <option value="en-US-ChristopherNeural">en-US-ChristopherNeural (Deep Calm Male)</option>
            <option value="en-GB-RyanNeural">en-GB-RyanNeural (British Male)</option>
            <option value="en-IN-PrabhatNeural">en-IN-PrabhatNeural (Indian Male)</option>
            <option value="hi-IN-MadhurNeural">hi-IN-MadhurNeural (Hindi Male)</option>
            <option value="te-IN-MohanNeural">te-IN-MohanNeural (Telugu Male)</option>
            <option value="es-ES-AlvaroNeural">es-ES-AlvaroNeural (Spanish Male)</option>
            <option value="fr-FR-HenriNeural">fr-FR-HenriNeural (French Male)</option>
            <option value="de-DE-ConradNeural">de-DE-ConradNeural (German Male)</option>
            <option value="ja-JP-KeitaNeural">ja-JP-KeitaNeural (Japanese Male)</option>
          </select>
        </label>

        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <button type="submit" className="btn btn-primary">
            <Save size={14} /> Apply Configuration
          </button>
        </div>
      </form>
    </div>
  );
}
