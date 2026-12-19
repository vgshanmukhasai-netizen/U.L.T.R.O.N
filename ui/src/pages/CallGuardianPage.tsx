import React, { useCallback, useEffect, useState } from 'react';
import {
  PhoneIncoming,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Plus,
  Trash2,
  RefreshCw,
  Volume2,
  Star,
} from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api/client.js';

interface CallGuardianPageProps {
  backendLive?: boolean;
  refreshNonce?: number;
}

const TABS = [
  { id: 'calls', label: 'Screened Calls & Callbacks' },
  { id: 'simulator', label: 'Live Receptionist Simulator' },
  { id: 'contacts', label: 'VIP Contacts & Greetings' },
  { id: 'setup', label: 'Cloud Receptionist Setup' },
];

const SIM_PRESETS = [
  {
    label: 'VIP Caller',
    caller_name: 'KLH Advisor',
    phone: '+919876500001',
    transcript: 'Hi Shannu, please call me back regarding the project review schedule tomorrow.',
  },
  {
    label: 'Family Check-In',
    caller_name: 'Mom',
    phone: '+919876500002',
    transcript: 'Hey, call me whenever you are free after dinner.',
  },
  {
    label: 'Emergency Alert',
    caller_name: 'Rahul',
    phone: '+919876500003',
    transcript: 'Emergency! There was a bike accident near the gate, heading to hospital — call me right now!',
  },
  {
    label: 'Unknown Caller',
    caller_name: 'Courier Desk',
    phone: '+919876500004',
    transcript: 'Hello, calling to confirm delivery timing for your package today.',
  },
];

export default function CallGuardianPage({ backendLive = false, refreshNonce = 0 }: CallGuardianPageProps) {
  const [state, setState] = useState<any>(null);
  const [tab, setTab] = useState('calls');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  // Simulator form
  const [simCaller, setSimCaller] = useState('Unknown Caller');
  const [simPhone, setSimPhone] = useState('+919876500009');
  const [simTranscript, setSimTranscript] = useState('Hi Shannu, just checking if we are still meeting at 5 PM.');
  const [simResult, setSimResult] = useState<any>(null);

  // Contacts form
  const [cntName, setCntName] = useState('');
  const [cntPhone, setCntPhone] = useState('');
  const [cntTier, setCntTier] = useState('vip');
  const [cntGreeting, setCntGreeting] = useState('');

  // Forwarding number
  const [fwdNumber, setFwdNumber] = useState('');

  const loadState = useCallback(async () => {
    try {
      const data = await apiGet('/api/call-guardian/state');
      setState(data);
      if (data?.config) setFwdNumber(data.config.forwarding_number || '');
    } catch {
      setMsg('Could not load Call Guardian state.');
    }
  }, []);

  useEffect(() => {
    loadState();
  }, [loadState, refreshNonce]);

  const handleToggleEnabled = async () => {
    const next = !Boolean(state?.config?.enabled);
    try {
      const res = await apiPost('/api/call-guardian/config', { enabled: next });
      setState(res.state);
      setMsg(next ? 'Call Guardian is now ACTIVE.' : 'Call Guardian set to STANDBY.');
    } catch {
      setMsg('Failed to toggle Call Guardian.');
    }
  };

  const handleSaveForwarding = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiPost('/api/call-guardian/config', { forwarding_number: fwdNumber.trim() });
      setState(res.state);
      setMsg('Forwarding number saved.');
    } catch {
      setMsg('Failed to save forwarding number.');
    }
  };

  const handleSimulate = async (payload: { caller_name: string; phone: string; transcript: string }) => {
    setBusy(true);
    try {
      const res = await apiPost('/api/call-guardian/simulate', {
        ...payload,
        trigger: 'volume_button_silence',
      });
      setState(res.state);
      setSimResult(res.session);
      setMsg(res.session?.is_emergency ? 'EMERGENCY detected — critical alert queued for iPhone!' : 'Call screened, summarized & callback queued.');
    } catch {
      setMsg('Simulation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleResolve = async (id: string, status: 'completed' | 'dismissed') => {
    try {
      const res = await apiPost(`/api/call-guardian/callbacks/${encodeURIComponent(id)}/resolve`, { status });
      setState(res.state);
      setMsg(status === 'completed' ? 'Callback marked complete.' : 'Callback dismissed.');
    } catch {
      setMsg('Failed to update callback.');
    }
  };

  const handleAddContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cntName.trim()) return;
    try {
      const res = await apiPost('/api/call-guardian/contacts', {
        name: cntName.trim(),
        phone: cntPhone.trim(),
        tier: cntTier,
        custom_greeting: cntGreeting.trim(),
      });
      setState(res.state);
      setCntName('');
      setCntPhone('');
      setCntGreeting('');
      setMsg('VIP / caller contact saved.');
    } catch {
      setMsg('Failed to save contact.');
    }
  };

  const handleDeleteContact = async (id: string) => {
    try {
      const res = await apiDelete(`/api/call-guardian/contacts/${encodeURIComponent(id)}`);
      setState(res.state);
    } catch {
      setMsg('Failed to delete contact.');
    }
  };

  const enabled = Boolean(state?.config?.enabled);
  const sessions = state?.sessions || [];

  return (
    <div className="scrollable" style={{ height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column', gap: 14, padding: '4px 4px 18px' }}>
      {/* Header */}
      <div className="glass-card" style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 11 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="section-label">Smart Receptionist · VIP Recognition · Emergency Detection</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: '#F2ECE1', display: 'flex', alignItems: 'center', gap: 8, marginTop: 2 }}>
              <PhoneIncoming size={19} color="#FFCA64" />
              <span>ULTRON Call Guardian</span>
              <span className={`pill-badge mono ${enabled ? 'gold' : ''}`} style={{ fontSize: 9.5 }}>
                {enabled ? 'ACTIVE' : 'STANDBY'}
              </span>
            </div>
            <div className="mono" style={{ fontSize: 11, color: '#988F82', marginTop: 3 }}>
              {state?.pending_callbacks_count || 0} PENDING CALLBACKS · {state?.emergency_count || 0} EMERGENCY ALERTS · {(state?.contacts || []).length} RECOGNIZED CONTACTS
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className={`btn ${enabled ? 'btn-primary' : ''}`} disabled={!backendLive} onClick={handleToggleEnabled}>
              <Volume2 size={13} />
              <span>{enabled ? 'Guardian Active' : 'Activate Guardian'}</span>
            </button>
            <button type="button" className="btn" onClick={loadState}><RefreshCw size={13} /></button>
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

      {/* TAB 1: Screened Calls & Callbacks */}
      {tab === 'calls' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {sessions.length === 0 ? (
            <div className="glass-card" style={{ padding: 28, textAlign: 'center', color: '#988F82', fontSize: 13 }}>
              No screened calls yet. Test the flow in <strong style={{ color: '#FFCA64' }}>Live Receptionist Simulator</strong> or point Twilio to the Cloud Receptionist webhook.
            </div>
          ) : (
            sessions.map((s: any) => (
              <div key={s.id} className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 7, borderColor: s.is_emergency ? 'rgba(240, 106, 114, 0.5)' : undefined }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
                    <strong style={{ fontSize: 14.5, color: '#F2ECE1' }}>{s.caller_name}</strong>
                    <span className="pill-badge gold mono" style={{ fontSize: 9.5, textTransform: 'uppercase' }}>{s.tier}</span>
                    {s.is_emergency && (
                      <span className="pill-badge mono" style={{ fontSize: 9.5, color: '#F06A72', borderColor: 'rgba(240,106,114,0.45)' }}>
                        <ShieldAlert size={10} style={{ marginRight: 3, verticalAlign: 'middle' }} />
                        EMERGENCY
                      </span>
                    )}
                    <span className="mono" style={{ fontSize: 10, color: '#988F82' }}>Due: {s.callback_due}</span>
                  </div>
                  <span className="pill-badge mono" style={{ fontSize: 9.5, textTransform: 'uppercase' }}>{s.callback_status}</span>
                </div>
                <div style={{ fontSize: 12.5, color: '#FFCA64' }}><strong>Summary:</strong> {s.summary}</div>
                <div style={{ fontSize: 11.5, color: '#B4AA9B' }}><strong>ULTRON Greeted:</strong> "{s.greeting_spoken}"</div>
                {s.transcript && (
                  <pre className="mono" style={{ margin: 0, padding: 8, borderRadius: 7, background: 'rgba(6, 6, 9, 0.6)', fontSize: 11, color: '#D8CFC2', whiteSpace: 'pre-wrap' }}>
                    {s.transcript}
                  </pre>
                )}
                {s.callback_status === 'pending' && (
                  <div style={{ display: 'flex', gap: 6, marginTop: 2 }}>
                    <button type="button" className="btn btn-primary" style={{ fontSize: 11, padding: '4px 10px' }} onClick={() => handleResolve(s.id, 'completed')}>
                      <CheckCircle2 size={12} /> Mark Called Back
                    </button>
                    <button type="button" className="btn btn-danger" style={{ fontSize: 11, padding: '4px 10px' }} onClick={() => handleResolve(s.id, 'dismissed')}>
                      <XCircle size={12} /> Dismiss
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 2: Live Receptionist Simulator */}
      {tab === 'simulator' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label">One-Click Busy Call Presets (Volume Button Silenced)</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 8 }}>
              {SIM_PRESETS.map((pr) => (
                <button
                  key={pr.label}
                  type="button"
                  className={pr.label.includes('Emergency') ? 'btn btn-danger' : 'btn'}
                  disabled={busy || !backendLive}
                  onClick={() => handleSimulate(pr)}
                >
                  {pr.label}
                </button>
              ))}
            </div>
            <div className="section-label" style={{ marginTop: 6 }}>Custom Caller Simulation</div>
            <div style={{ display: 'flex', gap: 6 }}>
              <input className="ultron-input" placeholder="Caller name" value={simCaller} onChange={(e) => setSimCaller(e.target.value)} style={{ flex: 1 }} />
              <input className="ultron-input mono" placeholder="Phone" value={simPhone} onChange={(e) => setSimPhone(e.target.value)} style={{ width: 150 }} />
            </div>
            <textarea className="ultron-input" rows={3} placeholder="What did the caller say?" value={simTranscript} onChange={(e) => setSimTranscript(e.target.value)} />
            <button type="button" className="btn btn-primary" disabled={busy || !backendLive} onClick={() => handleSimulate({ caller_name: simCaller, phone: simPhone, transcript: simTranscript })}>
              Simulate ULTRON Answering Call
            </button>
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="section-label">Latest Receptionist Result</div>
            {simResult ? (
              <>
                <div className="mono" style={{ fontSize: 12, color: simResult.is_emergency ? '#F06A72' : '#FFCA64', fontWeight: 700 }}>
                  {simResult.caller_name} · TIER {simResult.tier?.toUpperCase()} · {simResult.urgency?.toUpperCase()}
                </div>
                <div style={{ fontSize: 12.5, color: '#E8DFD1' }}><strong>Spoken Greeting:</strong> "{simResult.greeting_spoken}"</div>
                <div style={{ fontSize: 12.5, color: '#FFCA64' }}><strong>Summary:</strong> {simResult.summary}</div>
                <div className="mono" style={{ fontSize: 11, color: '#988F82' }}>Callback Due: {simResult.callback_due} · iPhone push queued</div>
              </>
            ) : (
              <div style={{ fontSize: 12, color: '#988F82' }}>Click any preset or simulate a caller to preview ULTRON's greeting, emergency detection, summary, and callback reminder.</div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: VIP Contacts & Personalized Greetings */}
      {tab === 'contacts' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
            <div className="section-label"><Star size={12} color="#FFCA64" style={{ verticalAlign: 'middle', marginRight: 5 }} />Add VIP / Recognized Caller</div>
            <form onSubmit={handleAddContact} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div style={{ display: 'flex', gap: 6 }}>
                <input className="ultron-input" placeholder="Name" value={cntName} onChange={(e) => setCntName(e.target.value)} style={{ flex: 1 }} />
                <select className="ultron-input" value={cntTier} onChange={(e) => setCntTier(e.target.value)} style={{ width: 115 }}>
                  <option value="vip">VIP</option>
                  <option value="family">Family</option>
                  <option value="friend">Friend</option>
                  <option value="colleague">Colleague</option>
                </select>
              </div>
              <input className="ultron-input mono" placeholder="Phone number (optional)" value={cntPhone} onChange={(e) => setCntPhone(e.target.value)} />
              <input className="ultron-input" placeholder="Custom greeting override (optional)" value={cntGreeting} onChange={(e) => setCntGreeting(e.target.value)} />
              <button type="submit" className="btn btn-primary" disabled={!backendLive}><Plus size={13} /> Save Contact</button>
            </form>
            {(state?.contacts || []).map((c: any) => (
              <div key={c.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 9px', borderRadius: 7, background: 'rgba(6, 6, 9, 0.55)', fontSize: 12 }}>
                <div>
                  <strong style={{ color: '#F2ECE1' }}>{c.name}</strong>
                  <span className="pill-badge gold mono" style={{ fontSize: 9, marginLeft: 6, textTransform: 'uppercase' }}>{c.tier}</span>
                  {c.phone && <span className="mono" style={{ fontSize: 10, color: '#988F82', marginLeft: 6 }}>{c.phone}</span>}
                </div>
                <button type="button" className="icon-btn" onClick={() => handleDeleteContact(c.id)}><Trash2 size={12} color="#F06A72" /></button>
              </div>
            ))}
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="section-label">Personalized Tier Greetings</div>
            {Object.entries(state?.config?.tier_greetings || {}).map(([tier, text]) => (
              <div key={tier} style={{ padding: 9, borderRadius: 7, background: 'rgba(6, 6, 9, 0.55)', fontSize: 11.5 }}>
                <div className="mono" style={{ fontSize: 10, color: '#FFCA64', textTransform: 'uppercase', marginBottom: 2 }}>{tier}</div>
                <div style={{ color: '#D8CFC2' }}>{String(text)}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: Cloud Receptionist Setup & 3 Approaches */}
      {tab === 'setup' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 10 }}>
            {(state?.approaches || []).map((a: any) => (
              <div key={a.id} className="glass-card" style={{ padding: 13, borderColor: a.recommended ? 'rgba(255, 202, 100, 0.45)' : undefined }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 5 }}>
                  <strong style={{ color: '#F2ECE1', fontSize: 13.5 }}>{a.name}</strong>
                  {a.recommended && <span className="pill-badge gold mono" style={{ fontSize: 9 }}>RECOMMENDED</span>}
                </div>
                <div style={{ fontSize: 12, color: '#D8CFC2' }}><strong>Can do:</strong> {a.can_do}</div>
                <div style={{ fontSize: 11.5, color: '#988F82', marginTop: 4 }}><strong>Limitation:</strong> {a.limitation}</div>
              </div>
            ))}
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
            <div className="section-label">Conditional Call Forwarding & Twilio TwiML Webhooks</div>
            <form onSubmit={handleSaveForwarding} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <input className="ultron-input mono" placeholder="Your Cloud Receptionist Twilio number (e.g. +1...)" value={fwdNumber} onChange={(e) => setFwdNumber(e.target.value)} style={{ flex: 1 }} />
              <button type="submit" className="btn btn-primary" disabled={!backendLive}>Save Number</button>
            </form>
            <pre className="mono" style={{ margin: 0, padding: 10, borderRadius: 8, background: 'rgba(6, 6, 9, 0.72)', fontSize: 11, color: '#FFCA64', whiteSpace: 'pre-wrap' }}>
{`# Forward unanswered / busy calls on iPhone (carrier-dependent):
*67*${fwdNumber || '+1XXXXXXXXXX'}#

# Twilio Voice Webhook URL (Cloud Core — works even with PC OFF):
POST https://<YOUR_CLOUD_CORE>/cloud/telephony/incoming
POST https://<YOUR_CLOUD_CORE>/cloud/telephony/gather

# Local Desktop Testing Webhook:
POST http://localhost:8765/api/call-guardian/webhook/incoming`}
            </pre>
            <div style={{ fontSize: 11.5, color: '#B4AA9B' }}>
              Important: iOS does not allow third-party apps to intercept cellular SIM calls directly. Conditional forwarding sends silenced/busy calls to your Cloud Receptionist number so ULTRON can answer, talk, summarize, and notify you.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
