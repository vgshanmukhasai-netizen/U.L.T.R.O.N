import React, { useCallback, useEffect, useState } from 'react';
import {
  Sparkles,
  Brain,
  Eye,
  Ear,
  Volume2,
  VolumeX,
  Hand,
  Radio,
  Users,
  Lightbulb,
  Activity,
  Moon,
  Compass,
  Clock,
  Shield,
  Plus,
  Trash2,
  CheckCircle2,
  AlertTriangle,
  MessageSquare,
  FileText,
  RefreshCw,
} from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api/client.js';

const TABS = [
  { id: 'senses', label: 'Senses & Twin' },
  { id: 'memory', label: '5-Type Memory' },
  { id: 'thinking', label: 'Thinking & Reflection' },
  { id: 'social', label: 'Social Intelligence' },
  { id: 'habits', label: 'Habits, Dream & Diagnostics' },
];

const MODE_LIST = [
  { id: 'personal', label: 'PERSONAL MODE', desc: 'Companion, humor, empathy & daily memory' },
  { id: 'professional', label: 'PROFESSIONAL MODE', desc: 'Engineering, cybersecurity, research & Dev Studio' },
  { id: 'autonomous', label: 'AUTONOMOUS MODE', desc: 'Planning, agents, monitoring & approved ops' },
];

const SENSE_ICONS = {
  Eyes: Eye,
  Ears: Ear,
  Voice: Volume2,
  Touch: Hand,
  Environment: Radio,
};

export default function HumanMindPage({ backendLive = false, onModeChange }) {
  const [state, setState] = useState(null);
  const [activeTab, setActiveTab] = useState('senses');
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');

  // Sense analysis result
  const [senseResult, setSenseResult] = useState(null);

  // Memory forms
  const [epEvent, setEpEvent] = useState('');
  const [epEmotion, setEpEmotion] = useState('excited');
  const [kgSubject, setKgSubject] = useState('Shannu');
  const [kgRelation, setKgRelation] = useState('likes');
  const [kgObject, setKgObject] = useState('');
  const [procName, setProcName] = useState('');
  const [procTrigger, setProcTrigger] = useState('');
  const [procSteps, setProcSteps] = useState('');

  // Thinking & Reflection forms
  const [planGoal, setPlanGoal] = useState('');
  const [planContext, setPlanContext] = useState('');
  const [refTitle, setRefTitle] = useState('');
  const [refOutcome, setRefOutcome] = useState('');
  const [refSuccess, setRefSuccess] = useState(true);
  const [refLesson, setRefLesson] = useState('');

  // Social forms
  const [cntName, setCntName] = useState('');
  const [cntRelation, setCntRelation] = useState('friend');
  const [cntStyle, setCntStyle] = useState('casual');
  const [cntPrivacy, setCntPrivacy] = useState('close');
  const [draftRecipient, setDraftRecipient] = useState('');
  const [draftIntent, setDraftIntent] = useState('');
  const [draftFormality, setDraftFormality] = useState('auto');
  const [draftResult, setDraftResult] = useState(null);
  const [meetingText, setMeetingText] = useState('');
  const [meetingResult, setMeetingResult] = useState(null);

  // Curiosity form
  const [curiosityTopic, setCuriosityTopic] = useState('');

  const applyState = useCallback((next) => {
    if (!next) return;
    setState(next);
    if (next.operating_mode && onModeChange) {
      onModeChange(next.operating_mode);
    }
  }, [onModeChange]);

  const loadState = useCallback(async () => {
    try {
      const data = await apiGet('/api/cognition/state');
      applyState(data);
    } catch {
      setStatusMsg('Could not load ULTRON Mind state right now.');
    }
  }, [applyState]);

  useEffect(() => {
    loadState();
  }, [loadState]);

  const handleSetMode = async (modeId) => {
    setBusy(true);
    try {
      const res = await apiPost('/api/cognition/mode', { mode: modeId });
      applyState(res.state);
      setStatusMsg(`Switched to ${res.mode?.label || modeId.toUpperCase()}.`);
    } catch {
      setStatusMsg('Failed to switch operating mode.');
    } finally {
      setBusy(false);
    }
  };

  const handleCommUpdate = async (patch) => {
    try {
      const res = await apiPost('/api/cognition/comm', patch);
      applyState(res.state);
      setStatusMsg('Communication preferences updated.');
    } catch {
      setStatusMsg('Failed to update communication preferences.');
    }
  };

  const handleAnalyzeSense = async (task) => {
    setBusy(true);
    setStatusMsg(`Running sense check: ${task}...`);
    try {
      const res = await apiPost('/api/cognition/senses/analyze', { task });
      setSenseResult(res);
      setStatusMsg(res.ok ? `Sense check '${task}' completed.` : res.summary || 'Sense check blocked.');
    } catch {
      setStatusMsg('Sense analysis unavailable.');
    } finally {
      setBusy(false);
    }
  };

  const handleAddEpisodic = async (e) => {
    e.preventDefault();
    if (!epEvent.trim()) return;
    try {
      const res = await apiPost('/api/cognition/memory/episodic', {
        event: epEvent.trim(),
        emotion: epEmotion,
        importance: 0.8,
      });
      applyState(res.state);
      setEpEvent('');
      setStatusMsg('Episodic memory saved.');
    } catch {
      setStatusMsg('Could not save episodic memory.');
    }
  };

  const handleAddGraph = async (e) => {
    e.preventDefault();
    if (!kgSubject.trim() || !kgRelation.trim() || !kgObject.trim()) return;
    try {
      const res = await apiPost('/api/cognition/memory/graph', {
        subject: kgSubject.trim(),
        relation: kgRelation.trim(),
        object: kgObject.trim(),
      });
      applyState(res.state);
      setKgObject('');
      setStatusMsg('Knowledge graph edge added.');
    } catch {
      setStatusMsg('Could not add knowledge graph triple.');
    }
  };

  const handleAddProcedural = async (e) => {
    e.preventDefault();
    const steps = procSteps.split('\n').map((s) => s.trim()).filter(Boolean);
    if (!procName.trim() || !steps.length) return;
    try {
      const res = await apiPost('/api/cognition/memory/procedural', {
        name: procName.trim(),
        trigger: procTrigger.trim() || procName.trim(),
        steps,
      });
      applyState(res.state);
      setProcName('');
      setProcTrigger('');
      setProcSteps('');
      setStatusMsg('Procedural playbook saved.');
    } catch {
      setStatusMsg('Could not save playbook.');
    }
  };

  const handleDeleteMemory = async (type, id) => {
    try {
      const res = await apiDelete(`/api/cognition/memory/${encodeURIComponent(type)}/${encodeURIComponent(id)}`);
      applyState(res.state);
      setStatusMsg('Memory entry deleted.');
    } catch {
      setStatusMsg('Delete failed.');
    }
  };

  const handlePlan = async (e) => {
    e.preventDefault();
    if (!planGoal.trim()) return;
    setBusy(true);
    setStatusMsg('Analyzing goal and building options...');
    try {
      const res = await apiPost('/api/cognition/plan', { goal: planGoal.trim(), context: planContext.trim() });
      applyState(res.state);
      setPlanGoal('');
      setPlanContext('');
      setStatusMsg(`Plan created (${res.plan?.provider || 'offline'}).`);
    } catch {
      setStatusMsg('Planner failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleReflect = async (e) => {
    e.preventDefault();
    if (!refTitle.trim() || !refOutcome.trim()) return;
    try {
      const res = await apiPost('/api/cognition/reflect', {
        title: refTitle.trim(),
        outcome: refOutcome.trim(),
        success: refSuccess,
        lesson: refLesson.trim(),
      });
      applyState(res.state);
      setRefTitle('');
      setRefOutcome('');
      setRefLesson('');
      setStatusMsg('Self-reflection recorded & playbooks updated.');
    } catch {
      setStatusMsg('Reflection failed.');
    }
  };

  const handleAddContact = async (e) => {
    e.preventDefault();
    if (!cntName.trim()) return;
    try {
      const res = await apiPost('/api/cognition/contacts', {
        name: cntName.trim(),
        relation: cntRelation,
        style: cntStyle,
        privacy_level: cntPrivacy,
      });
      applyState(res.state);
      setCntName('');
      setStatusMsg('Contact saved with privacy boundary.');
    } catch {
      setStatusMsg('Could not save contact.');
    }
  };

  const handleDeleteContact = async (id) => {
    try {
      const res = await apiDelete(`/api/cognition/contacts/${encodeURIComponent(id)}`);
      applyState(res.state);
    } catch {
      setStatusMsg('Cannot remove protected contact.');
    }
  };

  const handleSetSpeaker = async (name) => {
    try {
      const res = await apiPost('/api/cognition/speaker', { name });
      applyState(res.state);
      setStatusMsg(`Active speaker: ${res.active_speaker} (${String(res.privacy_level || '').toUpperCase()})`);
    } catch {
      setStatusMsg('Failed to switch speaker.');
    }
  };

  const handleDraftMessage = async (e) => {
    e.preventDefault();
    if (!draftRecipient.trim() || !draftIntent.trim()) return;
    setBusy(true);
    try {
      const res = await apiPost('/api/cognition/draft-message', {
        recipient: draftRecipient.trim(),
        intent: draftIntent.trim(),
        formality: draftFormality,
      });
      setDraftResult(res);
      setStatusMsg(`Drafted ${res.formality} message (${res.provider}).`);
    } catch {
      setStatusMsg('Draft failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSummarizeMeeting = async (e) => {
    e.preventDefault();
    if (!meetingText.trim()) return;
    setBusy(true);
    try {
      const res = await apiPost('/api/cognition/summarize-meeting', { transcript: meetingText.trim() });
      setMeetingResult(res);
      setStatusMsg(`Meeting summarized (${res.provider}).`);
    } catch {
      setStatusMsg('Meeting summary failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRunHabit = async (slot) => {
    setBusy(true);
    try {
      const res = await apiPost('/api/cognition/habit/run', { slot });
      applyState(res.state);
      setStatusMsg(`Ran ${res.habit?.title || slot}.`);
    } catch {
      setStatusMsg('Habit run failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRunDream = async () => {
    setBusy(true);
    try {
      const res = await apiPost('/api/cognition/dream', {});
      applyState(res.state);
      setStatusMsg('Dream Mode consolidated memories & graph edges.');
    } catch {
      setStatusMsg('Dream Mode failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRunDiagnostics = async () => {
    setBusy(true);
    try {
      const res = await apiPost('/api/cognition/diagnostics', {});
      applyState(res.state);
      setStatusMsg(`Self-Diagnostics: ${res.diagnostics?.health_score}/100 (${res.diagnostics?.status}).`);
    } catch {
      setStatusMsg('Diagnostics failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleAddCuriosity = async (e) => {
    e.preventDefault();
    if (!curiosityTopic.trim()) return;
    setBusy(true);
    try {
      const res = await apiPost('/api/cognition/curiosity', { topic: curiosityTopic.trim(), run_now: true });
      applyState(res.state);
      setCuriosityTopic('');
      setStatusMsg('Curiosity topic researched & linked to graph.');
    } catch {
      setStatusMsg('Curiosity run failed.');
    } finally {
      setBusy(false);
    }
  };

  const comm = state?.comm || { quiet_mode: false, speaking_speed: 'normal', language: 'auto', active_speaker: 'Shannu', face_consent_enabled: false };
  const activeMode = state?.operating_mode || 'personal';
  const mem = state?.memory || { counts: {}, short_term: {}, long_term: [], episodic: [], knowledge_graph: [], procedural: [] };
  const twin = state?.digital_twin || {};
  const privacyLevel = (state?.privacy_level || 'owner').toUpperCase();

  return (
    <div className="scrollable" style={{ height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column', gap: 14, padding: '4px 4px 18px' }}>
      {/* Top Operating Mode & Communication Control Card */}
      <div className="glass-card" style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="section-label">Humanized Cognitive OS · 3-Mode Consciousness</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: '#F2ECE1', display: 'flex', alignItems: 'center', gap: 8, marginTop: 2 }}>
              <Sparkles size={18} color="#FFCA64" />
              <span>ULTRON Mind</span>
            </div>
            <div style={{ fontSize: 12, color: '#B4AA9B', marginTop: 3 }}>
              {state?.proactive_opener || 'Warm companion, technical co-pilot, and autonomous planner.'}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
            <span className={`pill-badge mono ${privacyLevel === 'OWNER' ? 'gold' : ''}`} style={{ fontSize: 10 }}>
              <Shield size={11} style={{ marginRight: 4, verticalAlign: 'middle' }} />
              {comm.active_speaker} · {privacyLevel}
            </span>
            <button className="btn" onClick={loadState} title="Refresh Mind State">
              <RefreshCw size={13} />
            </button>
          </div>
        </div>

        {/* 3 Operating Modes */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 8 }}>
          {MODE_LIST.map((m) => {
            const isActive = activeMode === m.id;
            return (
              <button
                key={m.id}
                type="button"
                disabled={busy || !backendLive}
                className={`btn ${isActive ? 'btn-primary' : ''}`}
                onClick={() => handleSetMode(m.id)}
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'flex-start',
                  gap: 3,
                  padding: '10px 12px',
                  textAlign: 'left',
                  height: 'auto',
                }}
              >
                <span className="mono" style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.07em' }}>
                  {m.label}
                </span>
                <span style={{ fontSize: 11, opacity: isActive ? 0.88 : 0.72, fontWeight: 400 }}>{m.desc}</span>
              </button>
            );
          })}
        </div>

        {/* Quick Communication Controls */}
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <button
            type="button"
            className={`btn ${comm.quiet_mode ? 'btn-danger' : ''}`}
            onClick={() => handleCommUpdate({ quiet_mode: !comm.quiet_mode })}
            disabled={!backendLive}
          >
            {comm.quiet_mode ? <VolumeX size={13} /> : <Volume2 size={13} color="#FFCA64" />}
            <span>{comm.quiet_mode ? 'Quiet Mode: ON' : 'Voice: Active'}</span>
          </button>

          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 11.5, color: '#D8CFC2' }}>
            <span className="mono" style={{ fontSize: 10, color: '#988F82' }}>SPEED</span>
            <select
              className="ultron-input"
              value={comm.speaking_speed || 'normal'}
              onChange={(e) => handleCommUpdate({ speaking_speed: e.target.value })}
              disabled={!backendLive}
              style={{ padding: '4px 8px', fontSize: 11.5 }}
            >
              <option value="slow">Slow</option>
              <option value="normal">Normal</option>
              <option value="fast">Fast</option>
            </select>
          </label>

          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 11.5, color: '#D8CFC2' }}>
            <span className="mono" style={{ fontSize: 10, color: '#988F82' }}>LANG</span>
            <select
              className="ultron-input"
              value={comm.language || 'auto'}
              onChange={(e) => handleCommUpdate({ language: e.target.value })}
              disabled={!backendLive}
              style={{ padding: '4px 8px', fontSize: 11.5 }}
            >
              <option value="auto">Auto-Detect</option>
              <option value="en">English</option>
              <option value="te">Telugu</option>
              <option value="hi">Hindi</option>
              <option value="es">Spanish</option>
              <option value="fr">French</option>
            </select>
          </label>

          <button
            type="button"
            className={`btn ${comm.face_consent_enabled ? 'btn-primary' : ''}`}
            onClick={() => handleCommUpdate({ face_consent_enabled: !comm.face_consent_enabled })}
            disabled={!backendLive}
            title="Explicit opt-in required before recognizing familiar people"
          >
            <Eye size={13} />
            <span>Face Consent: {comm.face_consent_enabled ? 'ON' : 'OFF (Private)'}</span>
          </button>
        </div>

        {/* Sub-navigation Tabs */}
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', paddingTop: 4, borderTop: '1px solid rgba(255, 168, 56, 0.12)' }}>
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              className={`side-tab-btn ${activeTab === t.id ? 'active' : ''}`}
              onClick={() => setActiveTab(t.id)}
              style={{ fontSize: 11.5, padding: '6px 12px' }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {statusMsg && (
          <div className="mono" style={{ fontSize: 11, color: '#FFCA64', padding: '6px 10px', borderRadius: 8, background: 'rgba(255, 166, 43, 0.08)', border: '1px solid rgba(255, 166, 43, 0.2)' }}>
            {statusMsg}
          </div>
        )}
      </div>

      {/* TAB 1: Senses & Digital Twin */}
      {activeTab === 'senses' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
            {(state?.senses || []).map((s) => {
              const Icon = SENSE_ICONS[s.sense] || Eye;
              return (
                <div key={s.sense} className="glass-card glass-card-interactive" style={{ padding: 13, display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontWeight: 700, color: '#F2ECE1' }}>
                      <Icon size={15} color="#FFCA64" />
                      <span>{s.sense}</span>
                    </div>
                    <span className="pill-badge gold mono" style={{ fontSize: 9.5, textTransform: 'uppercase' }}>{s.status}</span>
                  </div>
                  <div style={{ fontSize: 12, color: '#D8CFC2' }}>{s.capability}</div>
                  <div className="mono" style={{ fontSize: 10.5, color: '#988F82' }}>{s.detail}</div>
                </div>
              );
            })}
          </div>

          <div className="portfolio-grid-2" style={{ gap: 12 }}>
            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="section-label">Multimodal Vision & Sense Probes</div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className="btn btn-primary" disabled={busy || !backendLive} onClick={() => handleAnalyzeSense('handwriting')}>
                  Read Handwriting
                </button>
                <button className="btn" disabled={busy || !backendLive} onClick={() => handleAnalyzeSense('objects')}>
                  Identify Objects & Scene
                </button>
                <button className="btn" disabled={busy || !backendLive} onClick={() => handleAnalyzeSense('expression')}>
                  Cautious Expression
                </button>
                <button className="btn" disabled={busy || !backendLive} onClick={() => handleAnalyzeSense('familiar_person')}>
                  Recognize Person (Consent)
                </button>
              </div>
              {senseResult && (
                <div style={{ padding: 10, borderRadius: 8, background: 'rgba(6, 6, 9, 0.6)', border: '1px solid rgba(255, 168, 56, 0.16)', fontSize: 12, color: '#E8DFD1' }}>
                  <div className="mono" style={{ fontSize: 10, color: '#FFCA64', marginBottom: 4 }}>
                    {senseResult.task?.toUpperCase()} · {senseResult.provider?.toUpperCase() || 'POLICY'}
                  </div>
                  <div>{senseResult.summary}</div>
                </div>
              )}
            </div>

            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="section-label">Digital Twin Profile</div>
              <div style={{ fontSize: 12.5, color: '#E8DFD1' }}>
                Total Interactions: <span className="mono" style={{ color: '#FFCA64' }}>{twin.total_interactions || 0}</span> ·
                Preferred Mode: <span className="mono" style={{ color: '#FFCA64' }}>{String(twin.preferred_mode || activeMode).toUpperCase()}</span>
              </div>
              <div style={{ fontSize: 12, color: '#B4AA9B' }}>
                Style: <span className="mono">{twin.communication_style || 'warm_concise_witty'}</span>
              </div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 4 }}>
                {Object.entries(twin.mood_counts || {}).map(([m, c]) => (
                  <span key={m} className="pill-badge mono" style={{ fontSize: 10 }}>{m}: {c}</span>
                ))}
              </div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {(twin.top_topics || []).map((t) => (
                  <span key={t} className="pill-badge gold mono" style={{ fontSize: 10 }}>#{t}</span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: 5-Type Memory & Personal Knowledge Graph */}
      {activeTab === 'memory' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 8 }}>
            {[
              ['Short-Term', mem.counts?.short_term || 0],
              ['Long-Term', mem.counts?.long_term || 0],
              ['Episodic', mem.counts?.episodic || 0],
              ['Knowledge Graph', mem.counts?.knowledge_graph || 0],
              ['Procedural', mem.counts?.procedural || 0],
            ].map(([label, count]) => (
              <div key={label} className="glass-card" style={{ padding: '10px 12px' }}>
                <div className="section-label" style={{ fontSize: 9.5 }}>{label}</div>
                <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: '#FFCA64', marginTop: 2 }}>{count}</div>
              </div>
            ))}
          </div>

          <div className="portfolio-grid-2" style={{ gap: 12 }}>
            {/* Episodic Memory */}
            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="section-label">Episodic Memory (Important Moments)</div>
              <form onSubmit={handleAddEpisodic} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <input className="ultron-input" placeholder="Important event or win..." value={epEvent} onChange={(e) => setEpEvent(e.target.value)} style={{ flex: '1 1 180px' }} />
                <select className="ultron-input" value={epEmotion} onChange={(e) => setEpEmotion(e.target.value)} style={{ width: 105 }}>
                  <option value="excited">Excited</option>
                  <option value="stressed">Stressed</option>
                  <option value="grateful">Grateful</option>
                  <option value="sad">Sad</option>
                  <option value="playful">Playful</option>
                </select>
                <button type="submit" className="btn btn-primary" disabled={!backendLive}><Plus size={13} /></button>
              </form>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 220, overflow: 'auto' }}>
                {(mem.episodic || []).map((ep) => (
                  <div key={ep.id} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, padding: '7px 9px', borderRadius: 8, background: 'rgba(6, 6, 9, 0.55)', border: '1px solid rgba(255, 168, 56, 0.12)', fontSize: 12 }}>
                    <div>
                      <span className="pill-badge gold mono" style={{ fontSize: 9, marginRight: 6 }}>{ep.emotion}</span>
                      <span style={{ color: '#E8DFD1' }}>{ep.event}</span>
                    </div>
                    <button type="button" className="icon-btn" onClick={() => handleDeleteMemory('episodic', ep.id)}><Trash2 size={12} color="#F06A72" /></button>
                  </div>
                ))}
              </div>
            </div>

            {/* Personal Knowledge Graph */}
            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="section-label">Semantic Personal Knowledge Graph</div>
              <form onSubmit={handleAddGraph} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <input className="ultron-input" placeholder="Subject" value={kgSubject} onChange={(e) => setKgSubject(e.target.value)} style={{ width: 95 }} />
                <input className="ultron-input" placeholder="relation" value={kgRelation} onChange={(e) => setKgRelation(e.target.value)} style={{ width: 100 }} />
                <input className="ultron-input" placeholder="Object / value..." value={kgObject} onChange={(e) => setKgObject(e.target.value)} style={{ flex: '1 1 120px' }} />
                <button type="submit" className="btn btn-primary" disabled={!backendLive}><Plus size={13} /></button>
              </form>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 220, overflow: 'auto' }}>
                {(mem.knowledge_graph || []).map((kg) => (
                  <div key={kg.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, padding: '6px 9px', borderRadius: 8, background: 'rgba(6, 6, 9, 0.55)', border: '1px solid rgba(255, 168, 56, 0.12)', fontSize: 12 }}>
                    <span className="mono" style={{ fontSize: 11, color: '#E8DFD1' }}>
                      <span style={{ color: '#FFCA64' }}>{kg.subject}</span> → {kg.relation} → {kg.object}
                    </span>
                    <button type="button" className="icon-btn" onClick={() => handleDeleteMemory('graph', kg.id)}><Trash2 size={12} color="#F06A72" /></button>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Procedural Playbooks */}
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label">Procedural Memory (How-To Playbooks)</div>
            <form onSubmit={handleAddProcedural} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <input className="ultron-input" placeholder="Playbook name" value={procName} onChange={(e) => setProcName(e.target.value)} style={{ flex: '1 1 180px' }} />
                <input className="ultron-input" placeholder="Trigger keywords" value={procTrigger} onChange={(e) => setProcTrigger(e.target.value)} style={{ flex: '1 1 180px' }} />
                <button type="submit" className="btn btn-primary" disabled={!backendLive}><Plus size={13} /> Save Playbook</button>
              </div>
              <textarea className="ultron-input mono" rows={2} placeholder="One step per line..." value={procSteps} onChange={(e) => setProcSteps(e.target.value)} style={{ fontSize: 11.5 }} />
            </form>
            <div className="portfolio-grid-2" style={{ gap: 8 }}>
              {(mem.procedural || []).map((pr) => (
                <div key={pr.id} style={{ padding: 10, borderRadius: 8, background: 'rgba(6, 6, 9, 0.55)', border: '1px solid rgba(255, 168, 56, 0.14)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                    <strong style={{ fontSize: 13, color: '#F2ECE1' }}>{pr.name}</strong>
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                      <span className="pill-badge mono" style={{ fontSize: 9.5 }}>✓ {pr.success_count || 0} / ✗ {pr.failure_count || 0}</span>
                      <button type="button" className="icon-btn" onClick={() => handleDeleteMemory('procedural', pr.id)}><Trash2 size={12} color="#F06A72" /></button>
                    </div>
                  </div>
                  <ol style={{ margin: '4px 0 0 16px', padding: 0, fontSize: 11.5, color: '#C8BFAF', lineHeight: 1.45 }}>
                    {(pr.steps || []).map((s, i) => <li key={i}>{s}</li>)}
                  </ol>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: Independent Thinking & Self-Reflection */}
      {activeTab === 'thinking' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Brain size={13} color="#FFCA64" /> Independent Thinking & Planner
            </div>
            <form onSubmit={handlePlan} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <input className="ultron-input" placeholder="Goal or complex problem to analyze..." value={planGoal} onChange={(e) => setPlanGoal(e.target.value)} />
              <textarea className="ultron-input" rows={2} placeholder="Optional constraints or context..." value={planContext} onChange={(e) => setPlanContext(e.target.value)} />
              <button type="submit" className="btn btn-primary" disabled={busy || !backendLive || !planGoal.trim()}>
                <Lightbulb size={14} /> Analyze, Compare Options & Plan
              </button>
            </form>
            {(state?.plans || []).slice(0, 3).map((pl) => (
              <div key={pl.id} style={{ padding: 10, borderRadius: 8, background: 'rgba(6, 6, 9, 0.58)', border: '1px solid rgba(255, 168, 56, 0.16)', display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                  <strong style={{ fontSize: 13, color: '#F2ECE1' }}>{pl.goal}</strong>
                  <span className="pill-badge gold mono" style={{ fontSize: 9.5 }}>{pl.provider?.toUpperCase()}</span>
                </div>
                <div style={{ fontSize: 12, color: '#C8BFAF' }}>{pl.analysis}</div>
                <div className="section-label" style={{ fontSize: 9.5 }}>Subtasks</div>
                {(pl.subtasks || []).map((st, idx) => (
                  <div key={idx} className="mono" style={{ fontSize: 11, color: '#E8DFD1' }}>• [{st.agent}] {st.step}</div>
                ))}
                <div className="section-label" style={{ fontSize: 9.5 }}>Options Comparison</div>
                {(pl.options || []).map((op, idx) => (
                  <div key={idx} style={{ fontSize: 11.5, color: op.recommended ? '#FFCA64' : '#B4AA9B' }}>
                    <strong>{op.recommended ? '★ ' : ''}{op.approach}</strong> — Pros: {op.pros} | Cons: {op.cons}
                  </div>
                ))}
                {(pl.clarifying_questions || []).length > 0 && (
                  <div style={{ fontSize: 11.5, color: '#9CC2FF' }}>
                    Clarifying: {pl.clarifying_questions.join(' · ')}
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label">Self-Reflection & Outcome Learning</div>
            <form onSubmit={handleReflect} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <input className="ultron-input" placeholder="Task or answer title" value={refTitle} onChange={(e) => setRefTitle(e.target.value)} />
              <textarea className="ultron-input" rows={2} placeholder="What actually happened?" value={refOutcome} onChange={(e) => setRefOutcome(e.target.value)} />
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                <button type="button" className={`btn ${refSuccess ? 'btn-primary' : ''}`} onClick={() => setRefSuccess(true)}>
                  <CheckCircle2 size={13} /> Worked
                </button>
                <button type="button" className={`btn ${!refSuccess ? 'btn-danger' : ''}`} onClick={() => setRefSuccess(false)}>
                  <AlertTriangle size={13} /> Mistake
                </button>
                <input className="ultron-input" placeholder="Lesson learned (optional)" value={refLesson} onChange={(e) => setRefLesson(e.target.value)} style={{ flex: '1 1 140px' }} />
              </div>
              <button type="submit" className="btn btn-primary" disabled={!backendLive || !refTitle.trim() || !refOutcome.trim()}>
                Log Reflection
              </button>
            </form>
            {(state?.reflections || []).slice(0, 5).map((r) => (
              <div key={r.id} style={{ padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.55)', border: '1px solid rgba(255, 168, 56, 0.12)', fontSize: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong style={{ color: '#F2ECE1' }}>{r.title}</strong>
                  <span className={`pill-badge mono ${r.success ? 'gold' : ''}`} style={{ fontSize: 9.5, color: r.success ? undefined : '#F06A72' }}>
                    {r.success ? 'SUCCESS' : 'MISTAKE'}
                  </span>
                </div>
                <div style={{ color: '#C8BFAF', marginTop: 3 }}>{r.outcome}</div>
                <div className="mono" style={{ fontSize: 10.5, color: '#FFCA64', marginTop: 3 }}>Rule: {r.improvement_rule}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: Social Intelligence */}
      {activeTab === 'social' && (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Users size={13} color="#FFCA64" /> Contacts, Speakers & Privacy Boundaries
            </div>
            <form onSubmit={handleAddContact} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <input className="ultron-input" placeholder="Name" value={cntName} onChange={(e) => setCntName(e.target.value)} style={{ flex: '1 1 110px' }} />
              <select className="ultron-input" value={cntRelation} onChange={(e) => setCntRelation(e.target.value)} style={{ width: 100 }}>
                <option value="friend">Friend</option>
                <option value="family">Family</option>
                <option value="professor">Professor</option>
                <option value="colleague">Colleague</option>
                <option value="guest">Guest</option>
              </select>
              <select className="ultron-input" value={cntStyle} onChange={(e) => setCntStyle(e.target.value)} style={{ width: 100 }}>
                <option value="casual">Casual</option>
                <option value="semi_formal">Semi-Formal</option>
                <option value="formal">Formal</option>
              </select>
              <select className="ultron-input" value={cntPrivacy} onChange={(e) => setCntPrivacy(e.target.value)} style={{ width: 85 }}>
                <option value="close">Close</option>
                <option value="public">Public</option>
              </select>
              <button type="submit" className="btn btn-primary" disabled={!backendLive}><Plus size={13} /></button>
            </form>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {(state?.contacts || []).map((c) => {
                const isActive = comm.active_speaker === c.name;
                return (
                  <div key={c.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 10px', borderRadius: 8, background: isActive ? 'rgba(255, 166, 43, 0.14)' : 'rgba(6, 6, 9, 0.55)', border: `1px solid ${isActive ? 'rgba(255, 202, 100, 0.4)' : 'rgba(255, 168, 56, 0.12)'}` }}>
                    <div>
                      <strong style={{ fontSize: 12.5, color: '#F2ECE1' }}>{c.name}</strong>
                      <span className="mono" style={{ fontSize: 10, color: '#988F82', marginLeft: 8 }}>{c.relation} · {c.style} · {c.privacy_level}</span>
                    </div>
                    <div style={{ display: 'flex', gap: 4 }}>
                      <button type="button" className={`btn ${isActive ? 'btn-primary' : ''}`} style={{ fontSize: 10.5, padding: '3px 8px' }} onClick={() => handleSetSpeaker(c.name)}>
                        {isActive ? 'Speaking' : 'Set Speaker'}
                      </button>
                      {c.id !== 'cnt_owner' && (
                        <button type="button" className="icon-btn" onClick={() => handleDeleteContact(c.id)}><Trash2 size={12} color="#F06A72" /></button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <MessageSquare size={13} color="#FFCA64" /> Smart Message Drafter
              </div>
              <form onSubmit={handleDraftMessage} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input className="ultron-input" placeholder="Recipient name" value={draftRecipient} onChange={(e) => setDraftRecipient(e.target.value)} style={{ flex: 1 }} />
                  <select className="ultron-input" value={draftFormality} onChange={(e) => setDraftFormality(e.target.value)} style={{ width: 120 }}>
                    <option value="auto">Auto Formality</option>
                    <option value="formal">Formal</option>
                    <option value="semi_formal">Semi-Formal</option>
                    <option value="casual">Casual</option>
                  </select>
                </div>
                <input className="ultron-input" placeholder="What do you want to tell them?" value={draftIntent} onChange={(e) => setDraftIntent(e.target.value)} />
                <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Draft Message</button>
              </form>
              {draftResult && (
                <pre className="mono" style={{ margin: 0, padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.65)', fontSize: 11.5, color: '#E8DFD1', whiteSpace: 'pre-wrap' }}>
                  {draftResult.draft}
                </pre>
              )}
            </div>

            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <FileText size={13} color="#FFCA64" /> Meeting Summarizer
              </div>
              <form onSubmit={handleSummarizeMeeting} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <textarea className="ultron-input mono" rows={3} placeholder="Paste meeting transcript (e.g. Shannu: ...)" value={meetingText} onChange={(e) => setMeetingText(e.target.value)} style={{ fontSize: 11.5 }} />
                <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Summarize Meeting</button>
              </form>
              {meetingResult && (
                <div style={{ padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.65)', fontSize: 12, color: '#E8DFD1', display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <div><strong>Summary:</strong> {meetingResult.summary}</div>
                  <div><strong>Decisions:</strong> {(meetingResult.decisions || []).join(' | ')}</div>
                  <div><strong>Actions:</strong> {(meetingResult.action_items || []).join(' | ')}</div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: Habits, Dream Mode, Curiosity & Self-Diagnostics */}
      {activeTab === 'habits' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Clock size={13} color="#FFCA64" /> Daily Habits & Routines
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(185px, 1fr))', gap: 8 }}>
              {(state?.habits || []).map((h) => {
                const isCurrent = state?.current_habit?.slot === h.slot;
                return (
                  <div key={h.slot} style={{ padding: 10, borderRadius: 8, background: isCurrent ? 'rgba(255, 166, 43, 0.12)' : 'rgba(6, 6, 9, 0.55)', border: `1px solid ${isCurrent ? 'rgba(255, 202, 100, 0.42)' : 'rgba(255, 168, 56, 0.12)'}`, display: 'flex', flexDirection: 'column', gap: 5 }}>
                    <div className="mono" style={{ fontSize: 9.5, color: '#FFCA64' }}>{h.window}{isCurrent ? ' · NOW' : ''}</div>
                    <strong style={{ fontSize: 12.5, color: '#F2ECE1' }}>{h.title}</strong>
                    <div style={{ fontSize: 11, color: '#B4AA9B' }}>{h.description}</div>
                    <button type="button" className="btn" style={{ marginTop: 'auto', fontSize: 11, padding: '4px 8px' }} disabled={busy || !backendLive} onClick={() => handleRunHabit(h.slot)}>
                      Run Now
                    </button>
                  </div>
                );
              })}
            </div>
            {(state?.habit_reports || []).slice(0, 1).map((hr) => (
              <div key={hr.id} style={{ padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.62)', border: '1px solid rgba(255, 168, 56, 0.16)', fontSize: 12, color: '#E8DFD1' }}>
                <strong style={{ color: '#FFCA64' }}>{hr.title}:</strong> {hr.report}
              </div>
            ))}
          </div>

          <div className="portfolio-grid-2" style={{ gap: 12 }}>
            {/* Dream Mode + Curiosity Engine */}
            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Moon size={13} color="#FFCA64" /> Dream Mode Consolidation
                </div>
                <button type="button" className="btn btn-primary" disabled={busy || !backendLive} onClick={handleRunDream}>
                  Run Dream Mode
                </button>
              </div>
              {state?.latest_dream && (
                <div style={{ padding: 9, borderRadius: 8, background: 'rgba(6, 6, 9, 0.62)', fontSize: 12, color: '#E8DFD1' }}>
                  <div>{state.latest_dream.insight}</div>
                  <div className="mono" style={{ fontSize: 10.5, color: '#FFCA64', marginTop: 4 }}>
                    +{state.latest_dream.new_graph_edges || 0} graph edge(s) · dominant mood: {state.latest_dream.dominant_mood}
                  </div>
                </div>
              )}

              <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 6 }}>
                <Compass size={13} color="#FFCA64" /> Curiosity Engine (Authorized Topics)
              </div>
              <form onSubmit={handleAddCuriosity} style={{ display: 'flex', gap: 6 }}>
                <input className="ultron-input" placeholder="Topic ULTRON may research..." value={curiosityTopic} onChange={(e) => setCuriosityTopic(e.target.value)} style={{ flex: 1 }} />
                <button type="submit" className="btn btn-primary" disabled={busy || !backendLive}>Explore</button>
              </form>
              {(state?.curiosity_topics || []).slice(0, 3).map((ct) => (
                <div key={ct.id} style={{ padding: 8, borderRadius: 8, background: 'rgba(6, 6, 9, 0.55)', fontSize: 11.5, color: '#D8CFC2' }}>
                  <strong style={{ color: '#FFCA64' }}>{ct.topic}:</strong> {ct.finding}
                </div>
              ))}
            </div>

            {/* Self-Diagnostics */}
            <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Activity size={13} color="#FFCA64" /> Self-Diagnostics & Improvement
                </div>
                <button type="button" className="btn btn-primary" disabled={busy || !backendLive} onClick={handleRunDiagnostics}>
                  Run Self-Diagnostics
                </button>
              </div>
              {state?.latest_diagnostics ? (
                <>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    <span className="mono" style={{ fontSize: 24, fontWeight: 700, color: '#FFCA64' }}>
                      {state.latest_diagnostics.health_score}/100
                    </span>
                    <span className="pill-badge gold mono" style={{ fontSize: 10, textTransform: 'uppercase' }}>
                      {state.latest_diagnostics.status}
                    </span>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                    {(state.latest_diagnostics.checks || []).map((chk) => (
                      <div key={chk.name} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, padding: '5px 8px', borderRadius: 6, background: 'rgba(6, 6, 9, 0.55)' }}>
                        <span style={{ color: '#E8DFD1' }}>{chk.name}</span>
                        <span className="mono" style={{ color: chk.status === 'ok' ? '#FFCA64' : '#F06A72' }}>{chk.detail}</span>
                      </div>
                    ))}
                  </div>
                  <div className="section-label" style={{ fontSize: 9.5 }}>Self-Improvement Suggestions</div>
                  {(state.latest_diagnostics.architecture_suggestions || []).map((sug, i) => (
                    <div key={i} style={{ fontSize: 11.5, color: '#C8BFAF' }}>• {sug}</div>
                  ))}
                </>
              ) : (
                <div style={{ fontSize: 12, color: '#988F82' }}>
                  Run Self-Diagnostics to inspect CPU/RAM/disk, memory DB, LLM providers, failed background jobs, and self-improvement tips.
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
