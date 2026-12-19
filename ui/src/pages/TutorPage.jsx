import React, { useCallback, useEffect, useState } from 'react';
import {
  Award,
  BookOpen,
  CheckCircle2,
  GraduationCap,
  Play,
  Plus,
  Sparkles,
  Trash2,
  Workflow,
  AlertTriangle,
} from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api/client.js';

const LESSON_CATEGORIES = ['custom', 'reasoning', 'tools', 'workflow', 'persona', 'safety'];

const SKILL_TOOL_OPTIONS = [
  { id: 'open_url', label: 'Open Website (URL)', argKey: 'url', placeholder: 'https://www.codetantra.com' },
  { id: 'open_app', label: 'Launch Windows App', argKey: 'app_key', placeholder: 'Visual Studio Code' },
  { id: 'web_search', label: 'Web Search', argKey: 'query', placeholder: 'latest AI papers' },
  { id: 'play_yt_music', label: 'Play YouTube Music', argKey: 'query', placeholder: 'Starboy (or blank)' },
  { id: 'check_gmail', label: 'Check Gmail Unread', argKey: 'limit', placeholder: '5' },
  { id: 'check_calendar', label: 'Check Calendar', argKey: 'hours_ahead', placeholder: '24' },
  { id: 'run_powershell', label: 'Run PowerShell', argKey: 'command', placeholder: 'Get-Date' },
];

export default function TutorPage({ backendLive = false }) {
  const [status, setStatus] = useState({
    lessons: [],
    skills: [],
    last_audit: null,
    summary: { lessons_count: 0, active_lessons: 0, skills_count: 0, active_skills: 0, total_skill_runs: 0 },
  });
  const [auditing, setAuditing] = useState(false);
  const [feedback, setFeedback] = useState('');

  // Teach Lesson Form
  const [lessonTitle, setLessonTitle] = useState('');
  const [lessonCategory, setLessonCategory] = useState('custom');
  const [lessonRule, setLessonRule] = useState('');

  // Teach Skill Form
  const [skillName, setSkillName] = useState('');
  const [skillTrigger, setSkillTrigger] = useState('');
  const [skillTool, setSkillTool] = useState('open_url');
  const [skillTarget, setSkillTarget] = useState('');
  const [skillReply, setSkillReply] = useState('');

  // Personal Q&A Mastery Trainer
  const [kbEntries, setKbEntries] = useState([]);
  const [kbSummary, setKbSummary] = useState({ total: 0, categories: {} });
  const [kbCategory, setKbCategory] = useState('all');
  const [kbSearch, setKbSearch] = useState('');
  const [kbTestQuery, setKbTestQuery] = useState('');
  const [kbTestResult, setKbTestResult] = useState(null);
  const [kbNewQ, setKbNewQ] = useState('');
  const [kbNewCat, setKbNewCat] = useState('custom');
  const [kbNewA, setKbNewA] = useState('');

  const loadKb = useCallback(async (cat = kbCategory, q = kbSearch) => {
    if (!backendLive) return;
    try {
      const data = await apiGet(`/api/tutor/kb?category=${encodeURIComponent(cat)}&q=${encodeURIComponent(q)}`);
      if (data?.entries) setKbEntries(data.entries);
      if (data?.summary) setKbSummary(data.summary);
    } catch {
      // ignore offline
    }
  }, [backendLive, kbCategory, kbSearch]);

  const loadStatus = useCallback(async () => {
    if (!backendLive) return;
    try {
      const data = await apiGet('/api/tutor/status');
      if (data) setStatus(data);
    } catch {
      // ignore offline
    }
    loadKb();
  }, [backendLive, loadKb]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const handleRunAudit = async () => {
    if (!backendLive) {
      setFeedback('Connect ULTRON backend to run a live Antigravity Mastery Audit.');
      return;
    }
    setAuditing(true);
    setFeedback('');
    try {
      const res = await apiPost('/api/tutor/audit', {});
      if (res?.status) setStatus(res.status);
      if (res?.audit) {
        setFeedback(`Mastery Audit finished: ${res.audit.score}/100 (Grade ${res.audit.grade}).`);
      }
    } catch (err) {
      setFeedback(String(err?.message || 'Audit failed'));
    } finally {
      setAuditing(false);
    }
  };

  const handleAddLesson = async (e) => {
    e.preventDefault();
    if (!lessonRule.trim() || !backendLive) return;
    try {
      const res = await apiPost('/api/tutor/lessons', {
        title: lessonTitle.trim() || lessonRule.trim().slice(0, 42),
        rule: lessonRule.trim(),
        category: lessonCategory,
        priority: 5,
      });
      if (res?.status) setStatus(res.status);
      setLessonTitle('');
      setLessonRule('');
      setFeedback('Rule memorized permanently into ULTRON’s brain.');
    } catch (err) {
      setFeedback(String(err?.message || 'Could not save lesson'));
    }
  };

  const handleToggleLesson = async (id) => {
    if (!backendLive) return;
    const res = await apiPost(`/api/tutor/lessons/${id}/toggle`, {}).catch(() => null);
    if (res?.status) setStatus(res.status);
  };

  const handleDeleteLesson = async (id) => {
    if (!backendLive) return;
    const res = await apiDelete(`/api/tutor/lessons/${id}`).catch(() => null);
    if (res?.status) setStatus(res.status);
  };

  const handleAddSkill = async (e) => {
    e.preventDefault();
    if (!skillName.trim() || !backendLive) return;
    const toolMeta = SKILL_TOOL_OPTIONS.find((t) => t.id === skillTool) || SKILL_TOOL_OPTIONS[0];
    let argVal = skillTarget.trim();
    if (toolMeta.argKey === 'limit' || toolMeta.argKey === 'hours_ahead') {
      argVal = Number(argVal || (toolMeta.argKey === 'limit' ? 5 : 24));
    }
    const actionArgs = { [toolMeta.argKey]: argVal };
    if (skillTool === 'open_url') actionArgs.browser = 'chrome';

    try {
      const res = await apiPost('/api/tutor/skills', {
        name: skillName.trim(),
        triggers: (skillTrigger || skillName)
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
        description: `${toolMeta.label}: ${String(argVal || 'default')}`,
        actions: [{ tool: skillTool, args: actionArgs }],
        spoken_reply: skillReply.trim() || `Executing ${skillName.trim()}, Shannu.`,
      });
      if (res?.status) setStatus(res.status);
      setSkillName('');
      setSkillTrigger('');
      setSkillTarget('');
      setSkillReply('');
      setFeedback(`Taught new skill '${skillName.trim()}'. Say or type its trigger anytime!`);
    } catch (err) {
      setFeedback(String(err?.message || 'Could not save skill'));
    }
  };

  const handleRunSkill = async (id) => {
    if (!backendLive) return;
    const res = await apiPost(`/api/tutor/skills/${id}/run`, {}).catch(() => null);
    if (res?.skill) {
      await loadStatus();
      setFeedback(`Executed skill: ${res.skill.name}`);
    }
  };

  const handleDeleteSkill = async (id) => {
    if (!backendLive) return;
    const res = await apiDelete(`/api/tutor/skills/${id}`).catch(() => null);
    if (res?.status) setStatus(res.status);
  };

  const handleTestKb = async (e) => {
    e.preventDefault();
    if (!kbTestQuery.trim() || !backendLive) return;
    const res = await apiPost('/api/tutor/kb/test', { question: kbTestQuery.trim() }).catch(() => null);
    if (res) setKbTestResult(res);
  };

  const handleAddKb = async (e) => {
    e.preventDefault();
    if (!kbNewQ.trim() || !kbNewA.trim() || !backendLive) return;
    try {
      const res = await apiPost('/api/tutor/kb', {
        question: kbNewQ.trim(),
        answer: kbNewA.trim(),
        category: kbNewCat,
      });
      if (res?.ok) {
        setKbNewQ('');
        setKbNewA('');
        setFeedback(`Trained Personal Q&A into ULTRON (${res.summary?.total || 0} total entries).`);
        await loadKb();
      }
    } catch (err) {
      setFeedback(String(err?.message || 'Could not train Q&A'));
    }
  };

  const handleDeleteKb = async (id) => {
    if (!backendLive) return;
    const res = await apiDelete(`/api/tutor/kb/${id}`).catch(() => null);
    if (res?.ok) await loadKb();
  };

  const audit = status.last_audit;
  const lessons = status.lessons || [];
  const skills = status.skills || [];
  const summary = status.summary || {};
  const activeToolMeta = SKILL_TOOL_OPTIONS.find((t) => t.id === skillTool) || SKILL_TOOL_OPTIONS[0];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%', minHeight: 0, overflowY: 'auto', paddingRight: 4 }}>
      {/* Top Header */}
      <div
        className="glass-card"
        style={{
          padding: '12px 16px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 10,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <GraduationCap size={18} color="#FFCA64" />
          <span style={{ fontWeight: 700, fontSize: 14, letterSpacing: '0.12em', color: '#FFCA64' }}>
            TUTOR STUDIO
          </span>
          <span className="pill-badge gold mono">{summary.active_lessons || 0} LESSONS</span>
          <span className="pill-badge mono">{summary.active_skills || 0} SKILLS</span>
          {audit && (
            <span className={`pill-badge ${audit.score >= 85 ? 'gold' : 'warn'} mono`}>
              MASTERY {audit.score}/100 · GRADE {audit.grade}
            </span>
          )}
        </div>

        <button type="button" className="btn btn-primary" onClick={handleRunAudit} disabled={auditing}>
          <Award size={14} />
          <span>{auditing ? 'Auditing ULTRON...' : 'Run Mastery Audit'}</span>
        </button>
      </div>

      {feedback && (
        <div
          className="glass-card"
          style={{
            padding: '8px 12px',
            borderColor: 'rgba(255, 198, 100, 0.35)',
            fontSize: 12,
            color: '#FFE6B0',
            display: 'flex',
            alignItems: 'center',
            gap: 8,
          }}
        >
          <Sparkles size={14} color="#FFCA64" />
          <span>{feedback}</span>
        </div>
      )}

      {/* Mastery Audit Scorecard */}
      <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span className="section-label">Antigravity Mastery Scorecard</span>
          <span className="mono" style={{ fontSize: 10.5, color: '#988F82' }}>
            Say &quot;teach: &lt;rule&gt;&quot; or &quot;run tutor audit&quot; anytime
          </span>
        </div>

        {audit?.domains?.length ? (
          <>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                gap: 8,
              }}
            >
              {audit.domains.map((dom) => {
                const isOptimal = dom.status === 'optimal';
                return (
                  <div
                    key={dom.id}
                    style={{
                      padding: '9px 11px',
                      borderRadius: 10,
                      background: 'rgba(6, 6, 10, 0.58)',
                      border: `1px solid ${isOptimal ? 'rgba(255, 168, 56, 0.24)' : 'rgba(200, 40, 50, 0.34)'}`,
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                      <span style={{ fontSize: 12, fontWeight: 600, color: '#F2ECE1' }}>{dom.name}</span>
                      <span className="mono" style={{ fontSize: 11, color: isOptimal ? '#FFCA64' : '#E8969C' }}>
                        {dom.score}%
                      </span>
                    </div>
                    <div
                      style={{
                        height: 4,
                        borderRadius: 999,
                        background: 'rgba(255,255,255,0.08)',
                        overflow: 'hidden',
                        margin: '6px 0',
                      }}
                    >
                      <div
                        style={{
                          width: `${Math.max(0, Math.min(100, dom.score))}%`,
                          height: '100%',
                          background: isOptimal ? '#FFA62B' : '#C82832',
                        }}
                      />
                    </div>
                    <div style={{ fontSize: 10.5, color: '#988F82', lineHeight: 1.35 }}>{dom.details}</div>
                  </div>
                );
              })}
            </div>

            {Array.isArray(audit.recommendations) && audit.recommendations.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 2 }}>
                {audit.recommendations.map((rec, i) => (
                  <div
                    key={i}
                    style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 11.5, color: '#F2B566' }}
                  >
                    <AlertTriangle size={12} color="#FFA62B" />
                    <span>{rec}</span>
                  </div>
                ))}
              </div>
            )}
          </>
        ) : (
          <div style={{ fontSize: 12, color: '#988F82' }}>
            Click <strong>Run Mastery Audit</strong> to inspect ULTRON’s cache hygiene, tool parsing, curriculum, memory safety, and live LLM readiness.
          </div>
        )}
      </div>

      {/* Lessons & Skills Split */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))',
          gap: 12,
        }}
      >
        {/* Left: Curriculum Lessons */}
        <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
              <BookOpen size={15} color="#FFCA64" />
              <span className="section-label">Master Lessons & Rules</span>
            </div>
            <span className="mono" style={{ fontSize: 10.5, color: '#988F82' }}>
              Injected into Brain
            </span>
          </div>

          <form onSubmit={handleAddLesson} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                className="ultron-input"
                placeholder="Rule title (e.g. Always open LeetCode in Chrome)"
                value={lessonTitle}
                onChange={(e) => setLessonTitle(e.target.value)}
                style={{ flex: 1, padding: '7px 10px', fontSize: 12 }}
              />
              <select
                className="ultron-input"
                value={lessonCategory}
                onChange={(e) => setLessonCategory(e.target.value)}
                style={{ width: 112, padding: '7px 8px', fontSize: 11.5 }}
              >
                {LESSON_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.toUpperCase()}
                  </option>
                ))}
              </select>
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                className="ultron-input"
                placeholder="Exact rule ULTRON must follow..."
                value={lessonRule}
                onChange={(e) => setLessonRule(e.target.value)}
                style={{ flex: 1, padding: '7px 10px', fontSize: 12 }}
              />
              <button type="submit" className="btn btn-primary" style={{ padding: '7px 11px', fontSize: 11.5 }}>
                <Plus size={13} />
                <span>Teach</span>
              </button>
            </div>
          </form>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 7, maxHeight: 340, overflowY: 'auto' }}>
            {lessons.map((lesson) => (
              <div
                key={lesson.id}
                style={{
                  padding: '8px 10px',
                  borderRadius: 9,
                  background: 'rgba(6, 6, 10, 0.56)',
                  border: `1px solid ${lesson.enabled ? 'rgba(255, 198, 100, 0.16)' : 'rgba(255, 255, 255, 0.06)'}`,
                  opacity: lesson.enabled ? 1 : 0.58,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                    <span style={{ fontSize: 12, fontWeight: 600, color: '#F2ECE1' }}>{lesson.title}</span>
                    <span className="pill-badge gold mono" style={{ fontSize: 9, padding: '1px 6px' }}>
                      {lesson.category.toUpperCase()}
                    </span>
                    <span className="pill-badge mono" style={{ fontSize: 9, padding: '1px 6px' }}>
                      {lesson.source}
                    </span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                    <button
                      type="button"
                      className={`icon-btn ${lesson.enabled ? 'active' : ''}`}
                      style={{ width: 24, height: 24 }}
                      title={lesson.enabled ? 'Disable lesson' : 'Enable lesson'}
                      onClick={() => handleToggleLesson(lesson.id)}
                    >
                      <CheckCircle2 size={12} />
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ width: 24, height: 24 }}
                      title="Delete lesson"
                      onClick={() => handleDeleteLesson(lesson.id)}
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
                <div style={{ fontSize: 11, color: '#B4AA9D', marginTop: 4, lineHeight: 1.4 }}>{lesson.rule}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Right: Taught Skills & Routines */}
        <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
              <Workflow size={15} color="#FFCA64" />
              <span className="section-label">Taught Skills & Routines</span>
            </div>
            <span className="mono" style={{ fontSize: 10.5, color: '#988F82' }}>
              Voice / Chat Triggers
            </span>
          </div>

          <form onSubmit={handleAddSkill} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                className="ultron-input"
                placeholder="Skill Name (e.g. DSA Practice)"
                value={skillName}
                onChange={(e) => setSkillName(e.target.value)}
                style={{ flex: 1, padding: '7px 10px', fontSize: 12 }}
              />
              <input
                className="ultron-input"
                placeholder="Triggers (comma-separated)"
                value={skillTrigger}
                onChange={(e) => setSkillTrigger(e.target.value)}
                style={{ flex: 1, padding: '7px 10px', fontSize: 12 }}
              />
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
              <select
                className="ultron-input"
                value={skillTool}
                onChange={(e) => setSkillTool(e.target.value)}
                style={{ width: 150, padding: '7px 8px', fontSize: 11.5 }}
              >
                {SKILL_TOOL_OPTIONS.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
              <input
                className="ultron-input"
                placeholder={activeToolMeta.placeholder}
                value={skillTarget}
                onChange={(e) => setSkillTarget(e.target.value)}
                style={{ flex: 1, padding: '7px 10px', fontSize: 12 }}
              />
              <button type="submit" className="btn btn-primary" style={{ padding: '7px 11px', fontSize: 11.5 }}>
                <Plus size={13} />
                <span>Add</span>
              </button>
            </div>
            <input
              className="ultron-input"
              placeholder="Optional spoken reply (e.g. Opening your DSA workspace, Shannu!)"
              value={skillReply}
              onChange={(e) => setSkillReply(e.target.value)}
              style={{ padding: '6px 10px', fontSize: 11.5 }}
            />
          </form>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 7, maxHeight: 340, overflowY: 'auto' }}>
            {skills.map((skill) => (
              <div
                key={skill.id}
                style={{
                  padding: '9px 10px',
                  borderRadius: 9,
                  background: 'rgba(6, 6, 10, 0.56)',
                  border: '1px solid rgba(255, 198, 100, 0.16)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span style={{ fontSize: 12.5, fontWeight: 600, color: '#F2ECE1' }}>{skill.name}</span>
                      <span className="pill-badge mono" style={{ fontSize: 9, padding: '1px 6px' }}>
                        {skill.runs || 0} runs
                      </span>
                    </div>
                    <div style={{ fontSize: 10.5, color: '#988F82', marginTop: 2 }}>
                      Say: {(skill.triggers || []).map((t) => `"${t}"`).join(' · ')}
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                    <button
                      type="button"
                      className="btn btn-primary"
                      style={{ padding: '4px 9px', fontSize: 11 }}
                      onClick={() => handleRunSkill(skill.id)}
                    >
                      <Play size={11} />
                      <span>Run</span>
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ width: 26, height: 26 }}
                      title="Delete skill"
                      onClick={() => handleDeleteSkill(skill.id)}
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
                {skill.description && (
                  <div style={{ fontSize: 11, color: '#B4AA9D', marginTop: 4 }}>{skill.description}</div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Personal Probable-Question Mastery Trainer */}
      <div className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <Sparkles size={15} color="#FFCA64" />
            <span style={{ fontSize: 13.5, fontWeight: 700, color: '#F2ECE1' }}>
              Personal Q&amp;A Mastery Trainer (RAG + Offline Knowledge Base)
            </span>
          </div>
          <span className="pill-badge live mono" style={{ fontSize: 10.5 }}>
            {kbSummary.total || kbEntries.length} TRAINED Q&amp;A
          </span>
        </div>

        <form onSubmit={handleTestKb} style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <input
            className="ultron-input"
            style={{ flex: 1, minWidth: 220, padding: '7px 10px', fontSize: 12 }}
            placeholder="Test any probable question (e.g., What is Deadlock? / Explain Shannu's projects)..."
            value={kbTestQuery}
            onChange={(e) => setKbTestQuery(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" style={{ padding: '7px 12px', fontSize: 12 }}>
            Test Match
          </button>
        </form>

        {kbTestResult && (
          <div
            style={{
              padding: '10px 12px',
              borderRadius: 9,
              background: 'rgba(6, 7, 10, 0.78)',
              border: '1px solid rgba(255, 202, 100, 0.35)',
              fontSize: 12,
            }}
          >
            {kbTestResult.best ? (
              <>
                <div className="mono" style={{ fontSize: 10.5, color: '#4ADE80', marginBottom: 4 }}>
                  BEST MATCH ({Math.round((kbTestResult.best.score || 0) * 100)}% confidence · {kbTestResult.best.category}) — {kbTestResult.best.question}
                </div>
                <div style={{ color: '#F2ECE1', lineHeight: 1.5 }}>{kbTestResult.best.answer}</div>
              </>
            ) : (
              <div style={{ color: '#988F82' }}>No close Personal KB match yet — Gemini/Ollama will answer or train it below!</div>
            )}
          </div>
        )}

        <form onSubmit={handleAddKb} style={{ display: 'flex', flexDirection: 'column', gap: 7, borderTop: '1px solid rgba(255, 200, 110, 0.12)', paddingTop: 10 }}>
          <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap' }}>
            <input
              className="ultron-input"
              style={{ flex: 2, minWidth: 200, padding: '6px 10px', fontSize: 12 }}
              placeholder="Train Question (e.g., What is my target internship role?)"
              value={kbNewQ}
              onChange={(e) => setKbNewQ(e.target.value)}
            />
            <select
              className="ultron-input mono"
              style={{ width: 140, padding: '6px 8px', fontSize: 11.5 }}
              value={kbNewCat}
              onChange={(e) => setKbNewCat(e.target.value)}
            >
              {['custom', 'human', 'personal', 'projects', 'cse_core', 'ai_cloud_sec', 'ultron_mastery', 'general'].map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <button type="submit" className="btn btn-primary" style={{ padding: '6px 12px', fontSize: 12 }}>
              <Plus size={12} /> Train Q&amp;A
            </button>
          </div>
          <textarea
            className="ultron-input"
            rows={2}
            style={{ padding: '6px 10px', fontSize: 12 }}
            placeholder="Verified accurate answer ULTRON should use..."
            value={kbNewA}
            onChange={(e) => setKbNewA(e.target.value)}
          />
        </form>

        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
          <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
            {['all', 'human', 'personal', 'projects', 'cse_core', 'ai_cloud_sec', 'ultron_mastery', 'general', 'custom'].map((cat) => (
              <button
                key={cat}
                type="button"
                className={`side-tab-btn mono ${kbCategory === cat ? 'active' : ''}`}
                onClick={() => setKbCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>
          <input
            className="ultron-input mono"
            style={{ width: 190, padding: '5px 8px', fontSize: 11 }}
            placeholder="Filter Q&As..."
            value={kbSearch}
            onChange={(e) => setKbSearch(e.target.value)}
          />
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 280, overflowY: 'auto' }}>
          {kbEntries.map((item) => (
            <div
              key={item.id}
              style={{
                padding: '8px 10px',
                borderRadius: 8,
                background: 'rgba(6, 6, 10, 0.56)',
                border: '1px solid rgba(255, 198, 100, 0.14)',
                display: 'flex',
                justifyContent: 'space-between',
                gap: 8,
              }}
            >
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#FFCA64' }}>
                  [{item.category}] {item.question}
                </div>
                <div style={{ fontSize: 11.5, color: '#D6CFC4', marginTop: 3, lineHeight: 1.45 }}>
                  {item.answer}
                </div>
              </div>
              <button
                type="button"
                className="icon-btn"
                style={{ width: 26, height: 26, flexShrink: 0 }}
                title="Delete Q&A"
                onClick={() => handleDeleteKb(item.id)}
              >
                <Trash2 size={12} />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
