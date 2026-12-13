import React, { useEffect, useState } from 'react';
import { Settings, Save, ShieldCheck, Zap, Mail, Calendar, Sparkles, ExternalLink, LogIn, LogOut, AlertTriangle, Smartphone, Copy, RefreshCw, Eye, EyeOff, KeyRound } from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

export default function SettingsPage({ telemetry, onSaveSettings, onGoogleUpdated }) {
  const brain = telemetry?.brain || {};
  const voice = telemetry?.voice || {};
  const security = telemetry?.security || {};
  const google = telemetry?.google || {};
  const warmupState = telemetry?.warmup_state || 'dataset_only';

  const [provider, setProvider] = useState(brain.active_preference || 'gemini');
  const [sttLanguage, setSttLanguage] = useState(voice.stt_language || 'en-IN');
  const [wakeWord, setWakeWord] = useState(voice.wake_word || 'hey ultron');
  const [ttsVoice, setTtsVoice] = useState(voice.tts_voice || 'en-US-ChristopherNeural');
  const [fullAutonomous, setFullAutonomous] = useState(Boolean(security.full_autonomous));
  const [savedNotice, setSavedNotice] = useState('');

  const [gmailAddress, setGmailAddress] = useState(google.gmail_address || '');
  const [gmailAppPassword, setGmailAppPassword] = useState('');
  const [calendarIcsUrl, setCalendarIcsUrl] = useState('');
  const [oauthClientId, setOauthClientId] = useState('');
  const [oauthClientSecret, setOauthClientSecret] = useState('');
  const [showOauthInputs, setShowOauthInputs] = useState(false);
  const [googleBusy, setGoogleBusy] = useState(false);
  const [googleNotice, setGoogleNotice] = useState('');

  const [mobilePairing, setMobilePairing] = useState({
    lan_enabled: false,
    companion_url: 'http://127.0.0.1:8765',
    token: '',
    token_configured: false,
  });
  const [showMobileToken, setShowMobileToken] = useState(false);
  const [mobileNotice, setMobileNotice] = useState('');

  const [geminiApiKey, setGeminiApiKey] = useState('');
  const [geminiModel, setGeminiModel] = useState(brain.gemini_model || 'gemini-2.5-flash');
  const [geminiBusy, setGeminiBusy] = useState(false);
  const [geminiNotice, setGeminiNotice] = useState('');

  const handleSaveGeminiKey = async (e) => {
    e.preventDefault();
    setGeminiBusy(true);
    setGeminiNotice('Verifying Gemini API key & shifting from Instant Dataset...');
    try {
      const res = await apiPost('/api/brain/gemini', {
        api_key: geminiApiKey.trim(),
        model: geminiModel,
        save_to_env: true,
        verify: true,
      });
      if (res?.connected) {
        setGeminiApiKey('');
        if (res.model) setGeminiModel(res.model);
        setGeminiNotice(`Gemini Live! Shifted from Instant Dataset -> ${res.model}.`);
      } else {
        setGeminiNotice(res?.error || 'Could not verify Gemini key — staying on Instant Dataset.');
      }
    } catch (err) {
      setGeminiNotice(err.message);
    } finally {
      setGeminiBusy(false);
    }
  };

  useEffect(() => {
    apiGet('/api/mobile/pairing?include_token=true')
      .then((res) => {
        if (res) setMobilePairing((prev) => ({ ...prev, ...res }));
      })
      .catch(() => {});
  }, []);

  const handleToggleMobileLan = async () => {
    const nextEnabled = !mobilePairing.lan_enabled;
    try {
      const res = await apiPost('/api/mobile/pairing', { lan_enabled: nextEnabled, save_to_env: true });
      if (res) setMobilePairing((prev) => ({ ...prev, ...res }));
      setMobileNotice(
        nextEnabled
          ? 'LAN Companion Bridge enabled & saved to .env. Restart ULTRON once to bind on your Wi-Fi IP.'
          : 'LAN Companion Bridge disabled (localhost only after restart).'
      );
    } catch (err) {
      setMobileNotice(err.message);
    }
  };

  const handleRotateMobileToken = async () => {
    try {
      const res = await apiPost('/api/mobile/pairing', { rotate_token: true, save_to_env: true });
      if (res) setMobilePairing((prev) => ({ ...prev, ...res }));
      setShowMobileToken(true);
      setMobileNotice('Generated a fresh iPhone pairing token and saved it to .env.');
    } catch (err) {
      setMobileNotice(err.message);
    }
  };

  const handleCopyText = async (value, label) => {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      setMobileNotice(`Copied ${label} to clipboard.`);
    } catch {
      setMobileNotice(`Copy manually: ${value}`);
    }
  };

  useEffect(() => {
    if (typeof security.full_autonomous === 'boolean') {
      setFullAutonomous(security.full_autonomous);
    }
  }, [security.full_autonomous]);

  useEffect(() => {
    if (google.gmail_address && !gmailAddress) {
      setGmailAddress(google.gmail_address);
    }
  }, [google.gmail_address, gmailAddress]);

  const handleSaveGoogle = async (e) => {
    e.preventDefault();
    setGoogleBusy(true);
    setGoogleNotice('Connecting & verifying Gmail / Calendar...');
    try {
      const payload = {
        gmail_address: gmailAddress.trim() || null,
        gmail_app_password: gmailAppPassword.trim() || null,
        calendar_ics_url: calendarIcsUrl.trim() || null,
        oauth_client_id: oauthClientId.trim() || null,
        oauth_client_secret: oauthClientSecret.trim() || null,
        save_to_env: true,
      };
      const res = await apiPost('/api/google/configure', payload);
      if (res?.status && onGoogleUpdated) onGoogleUpdated(res.status);
      if (res?.ok) {
        setGmailAppPassword('');
        setCalendarIcsUrl('');
        setOauthClientSecret('');
        setGoogleNotice(
          `Connected! Unread Gmail: ${res.status?.unread_count ?? 0} · Upcoming events: ${res.status?.upcoming_events_count ?? 0}`
        );
      } else {
        setGoogleNotice(res?.error || 'Could not verify Gmail / Calendar credentials.');
      }
    } catch (err) {
      setGoogleNotice(err.message);
    } finally {
      setGoogleBusy(false);
    }
  };

  const handleStartOauth = async () => {
    setGoogleBusy(true);
    setGoogleNotice('Opening Google sign-in in your browser...');
    try {
      if (oauthClientId.trim() || oauthClientSecret.trim()) {
        await apiPost('/api/google/configure', {
          oauth_client_id: oauthClientId.trim() || null,
          oauth_client_secret: oauthClientSecret.trim() || null,
          save_to_env: true,
        });
      }
      const res = await apiPost('/api/google/oauth/start', {});
      if (res?.status && onGoogleUpdated) onGoogleUpdated(res.status);
      if (res?.ok) {
        setOauthClientSecret('');
        setGoogleNotice(`Signed in with Google! Unread Gmail: ${res.status?.unread_count ?? 0}`);
      } else {
        setShowOauthInputs(true);
        setGoogleNotice(res?.error || 'Could not complete Google OAuth sign-in.');
      }
    } catch (err) {
      setGoogleNotice(err.message);
    } finally {
      setGoogleBusy(false);
    }
  };

  const handleDisconnectOauth = async () => {
    setGoogleBusy(true);
    try {
      const res = await apiPost('/api/google/oauth/disconnect', {});
      if (res?.status && onGoogleUpdated) onGoogleUpdated(res.status);
      setGoogleNotice('Disconnected Google OAuth token.');
    } catch (err) {
      setGoogleNotice(err.message);
    } finally {
      setGoogleBusy(false);
    }
  };

  const handleOpenAppPasswords = async () => {
    await apiPost('/api/automation/execute', {
      action: 'open_url',
      target: 'https://myaccount.google.com/apppasswords',
    }).catch(() => {
      window.open('https://myaccount.google.com/apppasswords', '_blank', 'noopener');
    });
  };

  const handleTestBriefing = async () => {
    setGoogleBusy(true);
    try {
      const res = await apiPost('/api/google/briefing', { mode: 'welcome_back' });
      setGoogleNotice(res?.briefing?.text || 'Welcome-back briefing delivered!');
    } catch (err) {
      setGoogleNotice(err.message);
    } finally {
      setGoogleBusy(false);
    }
  };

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

      <div className="scrollable" style={{ display: 'flex', flexDirection: 'column', gap: 14, flex: 1, minHeight: 0 }}>
      <form onSubmit={handleSave} className="glass-card" style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 14 }}>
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

      <form onSubmit={handleSaveGeminiKey} className="glass-card" style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, fontSize: 14, color: '#F2ECE1' }}>
            <KeyRound size={16} color="#FFCA64" />
            <span>Gemini Cloud API Key (Dataset → Live API Shift)</span>
          </div>
          <span className={`pill-badge mono ${brain.gemini_configured && warmupState === 'gemini_ready' ? 'gold' : ''}`}>
            {brain.gemini_configured && warmupState === 'gemini_ready'
              ? `GEMINI LIVE · ${brain.gemini_model || 'gemini-2.5-flash'}`
              : 'INSTANT DATASET (WAITING FOR API)'}
          </span>
        </div>

        <div style={{ fontSize: 11.5, color: '#9F9588', lineHeight: 1.45 }}>
          ULTRON starts instantly using its local dataset and automatically shifts to Gemini AI the moment a valid API key connects.
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
          <input
            type="password"
            className="ultron-input"
            placeholder={brain.gemini_configured ? 'Key saved (paste new key to replace)' : 'Paste AIza... Gemini API key'}
            value={geminiApiKey}
            onChange={(e) => setGeminiApiKey(e.target.value)}
          />
          <select className="ultron-input" value={geminiModel} onChange={(e) => setGeminiModel(e.target.value)}>
            <option value="gemini-2.5-flash">gemini-2.5-flash (Recommended)</option>
            <option value="gemini-2.0-flash">gemini-2.0-flash</option>
            <option value="gemini-2.5-flash-lite">gemini-2.5-flash-lite</option>
          </select>
        </div>

        {geminiNotice && (
          <div className="pill-badge gold" style={{ alignSelf: 'flex-start', whiteSpace: 'normal', lineHeight: 1.4 }}>
            {geminiNotice}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <button type="submit" className="btn btn-primary" disabled={geminiBusy}>
            <Sparkles size={14} /> {geminiBusy ? 'Verifying Key...' : 'Connect & Shift to Gemini API'}
          </button>
        </div>
      </form>

      <form onSubmit={handleSaveGoogle} className="glass-card" style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, fontSize: 14, color: '#F2ECE1' }}>
            <Mail size={16} color="#FFB830" />
            <Calendar size={16} color="#FFB830" />
            <span>Gmail &amp; Google Calendar Integration</span>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <span
              className={`pill-badge mono ${google.gmail_connected ? 'gold' : ''}`}
              style={{
                fontSize: 10,
                borderColor: google.gmail_configured && !google.gmail_connected ? 'rgba(232,42,56,0.7)' : undefined,
                color: google.gmail_configured && !google.gmail_connected ? '#FF7A85' : undefined,
              }}
            >
              GMAIL:{' '}
              {google.gmail_connected
                ? `CONNECTED (${google.unread_count ?? 0} UNREAD)`
                : google.gmail_configured
                ? 'AUTH ERROR'
                : 'NOT SET'}
            </span>
            <span
              className={`pill-badge mono ${google.calendar_connected ? 'gold' : ''}`}
              style={{
                fontSize: 10,
                borderColor: google.calendar_configured && !google.calendar_connected ? 'rgba(232,42,56,0.7)' : undefined,
                color: google.calendar_configured && !google.calendar_connected ? '#FF7A85' : undefined,
              }}
            >
              CALENDAR:{' '}
              {google.calendar_connected
                ? `CONNECTED (${google.upcoming_events_count ?? 0} EVENTS)`
                : google.calendar_configured
                ? 'ERROR'
                : 'NOT SET'}
            </span>
          </div>
        </div>

        <div style={{ fontSize: 11.5, color: '#9F9588' }}>
          Connect Gmail using a 16-letter Google App Password (Google Account → Security → 2-Step Verification → App Passwords) or Sign in with Google (OAuth2) for college/Workspace accounts, and attach Google Calendar via your Secret iCal (.ics) link.
        </div>

        {(google.gmail_error || google.calendar_error) && (
          <div
            style={{
              padding: '10px 12px',
              borderRadius: 8,
              background: 'rgba(232, 42, 56, 0.12)',
              border: '1px solid rgba(232, 42, 56, 0.45)',
              color: '#FFD7DB',
              fontSize: 11.5,
              lineHeight: 1.45,
              display: 'flex',
              gap: 8,
              alignItems: 'flex-start',
            }}
          >
            <AlertTriangle size={15} color="#FF6B77" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              {google.gmail_error && <div>{google.gmail_error}</div>}
              {google.calendar_error && <div style={{ marginTop: google.gmail_error ? 4 : 0 }}>{google.calendar_error}</div>}
            </div>
          </div>
        )}

        {googleNotice && (
          <div className="pill-badge gold" style={{ alignSelf: 'flex-start', whiteSpace: 'normal', lineHeight: 1.4 }}>
            {googleNotice}
          </div>
        )}

        <label style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="section-label">Gmail Address</span>
          <input
            type="email"
            className="ultron-input"
            placeholder="you@gmail.com"
            value={gmailAddress}
            onChange={(e) => setGmailAddress(e.target.value)}
          />
        </label>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <span className="section-label">Gmail App Password (16 letters)</span>
            <button
              type="button"
              className="btn"
              style={{ padding: '3px 9px', fontSize: 11 }}
              onClick={handleOpenAppPasswords}
            >
              <ExternalLink size={12} /> Open Google App Passwords
            </button>
          </div>
          <input
            type="password"
            className="ultron-input"
            placeholder="16-letter App Password (xxxx xxxx xxxx xxxx)"
            value={gmailAppPassword}
            onChange={(e) => setGmailAppPassword(e.target.value)}
          />
        </div>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="section-label">Google Calendar Secret iCal URL (.ics)</span>
          <input
            type="password"
            className="ultron-input"
            placeholder="https://calendar.google.com/calendar/ical/.../basic.ics"
            value={calendarIcsUrl}
            onChange={(e) => setCalendarIcsUrl(e.target.value)}
          />
        </label>

        <div
          style={{
            padding: 12,
            borderRadius: 9,
            background: 'rgba(2,2,3,0.6)',
            border: '1px solid rgba(255,168,56,0.14)',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <div>
              <div style={{ fontSize: 12.5, fontWeight: 600, color: '#F2ECE1' }}>
                College / Google Workspace Account? Use Sign in with Google (OAuth2)
              </div>
              <div style={{ fontSize: 11, color: '#9F9588' }}>
                Recommended for `@klh.edu.in` or accounts where App Passwords are disabled by your admin.
              </div>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn"
                style={{ fontSize: 11.5 }}
                onClick={() => setShowOauthInputs((v) => !v)}
              >
                {showOauthInputs ? 'Hide OAuth Keys' : 'OAuth Client Keys'}
              </button>
              {google.gmail_method === 'oauth' ? (
                <button type="button" className="btn btn-danger" disabled={googleBusy} onClick={handleDisconnectOauth}>
                  <LogOut size={13} /> Disconnect OAuth
                </button>
              ) : (
                <button type="button" className="btn btn-primary" disabled={googleBusy} onClick={handleStartOauth}>
                  <LogIn size={13} /> Sign in with Google (OAuth)
                </button>
              )}
            </div>
          </div>

          {showOauthInputs && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 8 }}>
              <input
                type="text"
                className="ultron-input"
                placeholder="Google OAuth Desktop Client ID"
                value={oauthClientId}
                onChange={(e) => setOauthClientId(e.target.value)}
              />
              <input
                type="password"
                className="ultron-input"
                placeholder="Google OAuth Client Secret"
                value={oauthClientSecret}
                onChange={(e) => setOauthClientSecret(e.target.value)}
              />
            </div>
          )}
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, flexWrap: 'wrap' }}>
          <button type="button" className="btn" disabled={googleBusy} onClick={handleTestBriefing}>
            <Sparkles size={14} /> Test Welcome-Back Briefing
          </button>
          <button type="submit" className="btn btn-primary" disabled={googleBusy}>
            <Save size={14} /> {googleBusy ? 'Connecting...' : 'Connect & Save to .env'}
          </button>
        </div>
      </form>

      {/* iPhone 15 Native Companion Pairing */}
      <div className="glass-card" style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Smartphone size={17} color="#FFCA64" />
            <span style={{ fontWeight: 700, fontSize: 13.5, letterSpacing: '0.06em', color: '#F2ECE1' }}>
              iPhone 15 Native Companion Pairing
            </span>
          </div>
          <span className={`pill-badge mono ${mobilePairing.lan_enabled ? 'gold' : ''}`}>
            {mobilePairing.lan_enabled ? 'LAN BRIDGE ENABLED' : 'LOCALHOST ONLY'}
          </span>
        </div>

        <div style={{ fontSize: 11.5, color: '#988F82', lineHeight: 1.45 }}>
          Pair the native SwiftUI <strong>U.L.T.R.O.N</strong> iPhone 15 app (<code>d:\ultron\ios</code>) over home Wi-Fi.
          Restart ULTRON after enabling LAN mode so FastAPI binds to <code>0.0.0.0</code>.
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 10 }}>
          <div style={{ padding: '10px 12px', borderRadius: 9, background: 'rgba(6,6,10,0.58)', border: '1px solid rgba(255,200,110,0.14)' }}>
            <div className="section-label" style={{ marginBottom: 4 }}>PC Companion URL</div>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <span className="mono" style={{ fontSize: 12, color: '#FFCA64', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {mobilePairing.companion_url}
              </span>
              <button
                type="button"
                className="icon-btn"
                style={{ width: 26, height: 26 }}
                title="Copy Companion URL"
                onClick={() => handleCopyText(mobilePairing.companion_url, 'Companion URL')}
              >
                <Copy size={12} />
              </button>
            </div>
          </div>

          <div style={{ padding: '10px 12px', borderRadius: 9, background: 'rgba(6,6,10,0.58)', border: '1px solid rgba(255,200,110,0.14)' }}>
            <div className="section-label" style={{ marginBottom: 4 }}>Pairing Token (X-ULTRON-Token)</div>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
              <span className="mono" style={{ fontSize: 11.5, color: '#F2ECE1', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {mobilePairing.token
                  ? showMobileToken
                    ? mobilePairing.token
                    : '••••••••••••••••••••'
                  : 'Not generated yet'}
              </span>
              <div style={{ display: 'flex', gap: 4 }}>
                <button
                  type="button"
                  className="icon-btn"
                  style={{ width: 26, height: 26 }}
                  title={showMobileToken ? 'Hide token' : 'Reveal token'}
                  onClick={() => setShowMobileToken((v) => !v)}
                >
                  {showMobileToken ? <EyeOff size={12} /> : <Eye size={12} />}
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  style={{ width: 26, height: 26 }}
                  title="Copy Token"
                  onClick={() => handleCopyText(mobilePairing.token, 'Pairing Token')}
                >
                  <Copy size={12} />
                </button>
              </div>
            </div>
          </div>
        </div>

        {mobileNotice && (
          <div className="pill-badge gold" style={{ alignSelf: 'flex-start', whiteSpace: 'normal', lineHeight: 1.4 }}>
            {mobileNotice}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="btn" onClick={handleRotateMobileToken}>
            <RefreshCw size={13} /> Rotate Token
          </button>
          <button
            type="button"
            className={`btn ${mobilePairing.lan_enabled ? 'btn-danger' : 'btn-primary'}`}
            onClick={handleToggleMobileLan}
          >
            <Smartphone size={13} /> {mobilePairing.lan_enabled ? 'Disable LAN Bridge' : 'Enable LAN Bridge'}
          </button>
        </div>
      </div>
      </div>
    </div>
  );
}
