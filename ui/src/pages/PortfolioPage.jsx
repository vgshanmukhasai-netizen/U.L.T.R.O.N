import React, { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  Award,
  Cpu,
  Edit3,
  ExternalLink,
  GitBranch,
  Github,
  Globe,
  Layers,
  Mail,
  MapPin,
  Palette,
  RefreshCw,
  Save,
  Send,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

const OFFLINE_FALLBACK = {
  monogram: 'SV · SHANNU',
  display_name: 'SHANMUKH VARANASI',
  handle: 'vgshanmukhasai-netizen',
  role: 'AI SYSTEMS ARCHITECT · FULL-STACK & CLOUD ENGINEER',
  tagline:
    'Building sovereign multi-agent ecosystems, low-latency PC <-> iOS continuity, cloud IoT architectures, and full-stack platforms from first principles.',
  availability: 'AVAILABLE',
  location: 'Hyderabad, India',
  education: 'B.Tech Computer Science & Engineering · KL University Hyderabad (KLH)',
  github_url: 'https://github.com/vgshanmukhasai-netizen',
  email: '',
  linkedin_url: '',
  theme: 'ultron_gold',
  metrics: [
    { label: 'GitHub Repositories', value: '33' },
    { label: 'Live Deployments', value: '3 Vercel' },
    { label: 'Core OS Platforms', value: 'Win11 + iOS' },
    { label: 'Credentials', value: 'KLH CSE · Sec Intern' },
  ],
  ticker: [
    { code: '01. RUNTIME', detail: 'ULTRON PRIME Core · Gemini + Local Ollama Multi-Agent Orchestration' },
    { code: '02. PRODUCTION', detail: 'Windows 11 HUD + Native Swift iPhone 15 Companion + AnyDesk Mirror' },
    { code: '03. EXECUTION', detail: 'Sub-50ms Direct P2P LAN & 5G Tailscale Telemetry · AWS & IoT Edge' },
  ],
  about_bio:
    'Computer Science & Engineering builder at KL University Hyderabad focused on autonomous AI orchestration, Windows & iOS systems engineering, AWS cloud monitoring, and cybersecurity.',
  qualifications: [],
  tenets: [],
  flagships: [],
  systems_matrix: [],
  tech_stack: [],
  github_repos: [],
  dispatches: [],
};

export default function PortfolioPage({ backendLive }) {
  const [data, setData] = useState(OFFLINE_FALLBACK);
  const [editMode, setEditMode] = useState(false);
  const [draft, setDraft] = useState({});
  const [repoSearch, setRepoSearch] = useState('');
  const [syncing, setSyncing] = useState(false);
  const [dispatchSender, setDispatchSender] = useState('');
  const [dispatchContact, setDispatchContact] = useState('');
  const [dispatchMsg, setDispatchMsg] = useState('');
  const [notice, setNotice] = useState('');

  const aboutRef = useRef(null);
  const flagshipsRef = useRef(null);
  const matrixRef = useRef(null);
  const stackRef = useRef(null);
  const contactRef = useRef(null);

  const loadPortfolio = async () => {
    if (!backendLive) return;
    try {
      const res = await apiGet('/api/portfolio');
      if (res?.handle) {
        setData(res);
        setDraft({
          monogram: res.monogram || '',
          display_name: res.display_name || '',
          role: res.role || '',
          tagline: res.tagline || '',
          availability: res.availability || 'AVAILABLE',
          location: res.location || '',
          education: res.education || '',
          about_bio: res.about_bio || '',
          email: res.email || '',
          linkedin_url: res.linkedin_url || '',
        });
      }
    } catch {
      // keep existing state
    }
  };

  useEffect(() => {
    loadPortfolio();
  }, [backendLive]);

  const scrollTo = (ref) => {
    ref?.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleToggleTheme = async () => {
    const nextTheme = data.theme === 'mono' ? 'ultron_gold' : 'mono';
    setData((prev) => ({ ...prev, theme: nextTheme }));
    if (backendLive) {
      await apiPost('/api/portfolio', { theme: nextTheme }).catch(() => null);
    }
  };

  const handleSyncGithub = async () => {
    if (!backendLive) {
      setNotice('Start ULTRON backend to sync live GitHub API.');
      return;
    }
    setSyncing(true);
    setNotice(`Syncing repositories from github.com/${data.handle}...`);
    try {
      const res = await apiPost('/api/portfolio/sync-github', { username: data.handle });
      if (res?.ok && res?.portfolio) {
        setData(res.portfolio);
        setNotice(`Synced ${res.synced_repos} repositories live from GitHub.`);
      } else {
        setNotice(`GitHub sync note: ${res?.error || 'Check internet connection.'}`);
      }
    } catch (err) {
      setNotice(`GitHub sync error: ${err.message}`);
    } finally {
      setSyncing(false);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    try {
      const res = await apiPost('/api/portfolio', draft);
      if (res?.ok && res?.portfolio) {
        setData(res.portfolio);
        setEditMode(false);
        setNotice('Portfolio profile saved cleanly.');
      }
    } catch (err) {
      setNotice(`Save failed: ${err.message}`);
    }
  };

  const handleDispatchSubmit = async (e) => {
    e.preventDefault();
    if (!dispatchMsg.trim()) return;
    try {
      const res = await apiPost('/api/portfolio/dispatch', {
        sender: dispatchSender.trim() || 'Operator',
        contact: dispatchContact.trim(),
        message: dispatchMsg.trim(),
      });
      if (res?.ok && res?.portfolio) {
        setData(res.portfolio);
        setDispatchSender('');
        setDispatchContact('');
        setDispatchMsg('');
        setNotice('Dispatch transmitted & logged.');
      } else {
        setNotice(res?.error || 'Dispatch failed.');
      }
    } catch (err) {
      setNotice(`Dispatch error: ${err.message}`);
    }
  };

  const isMono = data.theme === 'mono';
  const filteredRepos = (data.github_repos || []).filter((r) => {
    const q = repoSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      (r.name || '').toLowerCase().includes(q) ||
      (r.desc || '').toLowerCase().includes(q) ||
      (r.lang || '').toLowerCase().includes(q)
    );
  });

  return (
    <div className={`portfolio-shell ${isMono ? 'mono-theme' : ''}`}>
      {/* Sticky saailab.org-style Top Navigation Bar */}
      <div className="portfolio-topbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <span className="mono" style={{ fontWeight: 800, fontSize: 13, letterSpacing: 1.6, color: 'var(--pf-accent)' }}>
            {data.monogram || 'SV · SHANNU'}
          </span>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {[
              { label: 'About', ref: aboutRef },
              { label: 'Flagships', ref: flagshipsRef },
              { label: 'Matrix', ref: matrixRef },
              { label: 'Stack', ref: stackRef },
              { label: 'Contact', ref: contactRef },
            ].map((nav) => (
              <button
                key={nav.label}
                type="button"
                className="side-tab-btn mono"
                onClick={() => scrollTo(nav.ref)}
                style={{ fontSize: 11 }}
              >
                {nav.label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
          <span className="pill-badge mono" style={{ color: '#4ADE80', borderColor: 'rgba(74, 222, 128, 0.35)', background: 'rgba(74, 222, 128, 0.10)' }}>
            ● {data.availability || 'AVAILABLE'}
          </span>
          <button type="button" className="btn" style={{ padding: '5px 9px', fontSize: 11 }} onClick={handleToggleTheme}>
            <Palette size={12} /> {isMono ? 'ULTRON GOLD' : 'SOVEREIGN MONO'}
          </button>
          <button type="button" className="btn" style={{ padding: '5px 9px', fontSize: 11 }} onClick={handleSyncGithub} disabled={syncing}>
            <RefreshCw size={12} /> {syncing ? 'Syncing...' : 'Sync GitHub'}
          </button>
          <button type="button" className="btn" style={{ padding: '5px 9px', fontSize: 11 }} onClick={() => setEditMode((v) => !v)}>
            <Edit3 size={12} /> {editMode ? 'Close Edit' : 'Edit Profile'}
          </button>
          <button type="button" className="btn btn-primary mono" style={{ padding: '5px 10px', fontSize: 11 }} onClick={() => scrollTo(contactRef)}>
            DISPATCH <ArrowRight size={12} />
          </button>
        </div>
      </div>

      {notice && (
        <div className="glass-card" style={{ padding: '8px 12px', borderColor: 'var(--pf-border)', fontSize: 11.5, color: 'var(--pf-accent)' }}>
          {notice}
        </div>
      )}

      {/* Optional Inline Profile Editor */}
      {editMode && (
        <form onSubmit={handleSaveProfile} className="glass-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="section-label" style={{ color: 'var(--pf-accent)' }}>Edit Portfolio Identity & Contact Links</div>
          <div className="portfolio-grid-2">
            <input className="ultron-input" placeholder="Display Name" value={draft.display_name || ''} onChange={(e) => setDraft((p) => ({ ...p, display_name: e.target.value }))} />
            <input className="ultron-input mono" placeholder="Monogram (e.g., SV · SHANNU)" value={draft.monogram || ''} onChange={(e) => setDraft((p) => ({ ...p, monogram: e.target.value }))} />
            <input className="ultron-input" placeholder="Headline Role" value={draft.role || ''} onChange={(e) => setDraft((p) => ({ ...p, role: e.target.value }))} />
            <input className="ultron-input" placeholder="Education / Qualification" value={draft.education || ''} onChange={(e) => setDraft((p) => ({ ...p, education: e.target.value }))} />
            <input className="ultron-input" placeholder="Contact Email" value={draft.email || ''} onChange={(e) => setDraft((p) => ({ ...p, email: e.target.value }))} />
            <input className="ultron-input" placeholder="LinkedIn URL" value={draft.linkedin_url || ''} onChange={(e) => setDraft((p) => ({ ...p, linkedin_url: e.target.value }))} />
            <input className="ultron-input" placeholder="Location" value={draft.location || ''} onChange={(e) => setDraft((p) => ({ ...p, location: e.target.value }))} />
            <input className="ultron-input mono" placeholder="Availability (AVAILABLE / BUSY)" value={draft.availability || ''} onChange={(e) => setDraft((p) => ({ ...p, availability: e.target.value }))} />
          </div>
          <textarea className="ultron-input" rows={2} placeholder="Short Bio" value={draft.about_bio || ''} onChange={(e) => setDraft((p) => ({ ...p, about_bio: e.target.value }))} />
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="submit" className="btn btn-primary">
              <Save size={13} /> Save Portfolio
            </button>
          </div>
        </form>
      )}

      {/* Hero Section */}
      <section className="portfolio-hero">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 14 }}>
          <div style={{ maxWidth: 740 }}>
            <div className="mono" style={{ fontSize: 11, letterSpacing: 2.2, color: 'var(--pf-accent)', fontWeight: 700 }}>
              // SOVEREIGN SYSTEMS &amp; AI ARCHITECTURE · @{data.handle}
            </div>
            <h1 style={{ margin: '8px 0 6px', fontSize: 34, fontWeight: 900, letterSpacing: 1.5, lineHeight: 1.05, color: '#F5F2EB' }}>
              {data.display_name}
            </h1>
            <div className="mono" style={{ fontSize: 13, fontWeight: 700, letterSpacing: 1.4, color: 'var(--pf-accent)', marginBottom: 10 }}>
              {data.role}
            </div>
            <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.6, color: 'var(--pf-subtle)', maxWidth: 680 }}>
              {data.tagline}
            </p>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 6 }}>
            <span className="portfolio-tag mono">
              <MapPin size={11} color="var(--pf-accent)" /> {data.location || 'Hyderabad, India'}
            </span>
            <span className="portfolio-tag mono">
              <Award size={11} color="var(--pf-accent)" /> {data.education}
            </span>
          </div>
        </div>

        {/* Hero CTAs */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 4 }}>
          <button type="button" className="btn btn-primary mono" onClick={() => scrollTo(contactRef)}>
            INITIATE DISPATCH <ArrowRight size={13} />
          </button>
          <button type="button" className="btn mono" onClick={() => scrollTo(flagshipsRef)}>
            <Layers size={13} /> EXPLORE ARCHITECTURE
          </button>
          <a
            href={data.github_url}
            target="_blank"
            rel="noreferrer"
            className="btn mono"
            style={{ textDecoration: 'none' }}
          >
            <Github size={13} /> GITHUB PROFILE <ExternalLink size={11} />
          </a>
        </div>

        {/* 4 Key Scale Metric Callout Pills */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, marginTop: 6 }}>
          {(data.metrics || []).map((m) => (
            <div
              key={m.label}
              className="glass-card"
              style={{
                padding: '10px 12px',
                background: 'var(--pf-card-bg)',
                borderColor: 'var(--pf-border)',
              }}
            >
              <div className="mono" style={{ fontSize: 18, fontWeight: 800, color: 'var(--pf-accent)' }}>
                {m.value}
              </div>
              <div className="section-label" style={{ fontSize: 9.5, marginTop: 3 }}>
                {m.label}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Sovereign Silicon Status Ticker */}
      <div className="portfolio-ticker">
        {(data.ticker || []).map((t) => (
          <div
            key={t.code}
            className="glass-card"
            style={{
              padding: '10px 12px',
              background: 'var(--pf-card-bg)',
              borderColor: 'var(--pf-border)',
            }}
          >
            <div className="mono" style={{ fontSize: 10.5, fontWeight: 700, color: 'var(--pf-accent)' }}>
              {t.code}
            </div>
            <div style={{ fontSize: 11.5, color: '#E5E0D5', marginTop: 3, lineHeight: 1.4 }}>
              {t.detail}
            </div>
          </div>
        ))}
      </div>

      {/* 01.00 SEC_ABOUT & QUALIFICATIONS */}
      <section ref={aboutRef} className="glass-card" style={{ padding: 16, background: 'var(--pf-card-bg)', borderColor: 'var(--pf-border)' }}>
        <div className="portfolio-index-header">
          <span className="mono" style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--pf-accent)' }}>
            // 01.00 SEC_ABOUT &amp; QUALIFICATIONS INDEX [01 / 05]
          </span>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--pf-subtle)' }}>
            PROFILE &amp; CREDENTIALS
          </span>
        </div>

        <p style={{ margin: '0 0 14px', fontSize: 13.5, lineHeight: 1.65, color: '#EDE8DD' }}>
          {data.about_bio}
        </p>

        {/* Qualifications Grid */}
        <div className="portfolio-grid-2" style={{ marginBottom: 14 }}>
          {(data.qualifications || []).map((q) => (
            <div
              key={q.id}
              style={{
                padding: '11px 13px',
                borderRadius: 11,
                border: '1px solid var(--pf-border)',
                background: 'rgba(255, 255, 255, 0.02)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 13, color: '#F5F2EB' }}>
                <ShieldCheck size={14} color="var(--pf-accent)" />
                {q.title}
              </div>
              <div className="mono" style={{ fontSize: 10.5, color: 'var(--pf-accent)', marginTop: 3 }}>
                {q.org}
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--pf-subtle)', marginTop: 5, lineHeight: 1.45 }}>
                {q.detail}
              </div>
            </div>
          ))}
        </div>

        {/* Design Tenets */}
        <div className="portfolio-grid-3">
          {(data.tenets || []).map((tenet) => (
            <div
              key={tenet.id}
              style={{
                padding: '10px 12px',
                borderRadius: 10,
                borderLeft: '3px solid var(--pf-accent)',
                background: 'rgba(255, 255, 255, 0.025)',
              }}
            >
              <div className="mono" style={{ fontSize: 11, fontWeight: 700, color: 'var(--pf-accent)' }}>
                {tenet.title}
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--pf-subtle)', marginTop: 4, lineHeight: 1.45 }}>
                {tenet.detail}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 02.00 SEC_FLAGSHIPS */}
      <section ref={flagshipsRef} className="glass-card" style={{ padding: 16, background: 'var(--pf-card-bg)', borderColor: 'var(--pf-border)' }}>
        <div className="portfolio-index-header">
          <span className="mono" style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--pf-accent)' }}>
            // 02.00 SEC_FLAGSHIPS INDEX [02 / 05]
          </span>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--pf-subtle)' }}>
            CORE DEPLOYED ARCHITECTURES
          </span>
        </div>

        <div className="portfolio-grid-2">
          {(data.flagships || []).map((proj) => (
            <div
              key={proj.id}
              className="glass-card-interactive"
              style={{
                padding: 14,
                background: 'rgba(10, 10, 16, 0.78)',
                borderColor: 'var(--pf-border)',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: 10,
              }}
            >
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <span className="mono" style={{ fontSize: 10, fontWeight: 700, color: 'var(--pf-accent)' }}>
                    {proj.tag}
                  </span>
                  <span className="pill-badge mono" style={{ fontSize: 9.5, color: '#4ADE80', borderColor: 'rgba(74, 222, 128, 0.35)' }}>
                    {proj.status}
                  </span>
                </div>
                <h3 style={{ margin: '6px 0', fontSize: 16, fontWeight: 800, color: '#F5F2EB' }}>
                  {proj.name}
                </h3>
                <p style={{ margin: 0, fontSize: 12, lineHeight: 1.5, color: 'var(--pf-subtle)' }}>
                  {proj.summary}
                </p>
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                {(proj.stack || []).map((s) => (
                  <span key={s} className="portfolio-tag mono">
                    {s}
                  </span>
                ))}
              </div>

              <div style={{ display: 'flex', gap: 8, paddingTop: 4 }}>
                {proj.repo_url && (
                  <a href={proj.repo_url} target="_blank" rel="noreferrer" className="btn mono" style={{ fontSize: 11, textDecoration: 'none', padding: '5px 10px' }}>
                    <GitBranch size={12} /> Repository
                  </a>
                )}
                {proj.live_url && (
                  <a href={proj.live_url} target="_blank" rel="noreferrer" className="btn btn-primary mono" style={{ fontSize: 11, textDecoration: 'none', padding: '5px 10px' }}>
                    <Globe size={12} /> Live Demo <ExternalLink size={11} />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 03.00 SEC_MATRIX & LIVE GITHUB REPOSITORY INDEX */}
      <section ref={matrixRef} className="glass-card" style={{ padding: 16, background: 'var(--pf-card-bg)', borderColor: 'var(--pf-border)' }}>
        <div className="portfolio-index-header">
          <span className="mono" style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--pf-accent)' }}>
            // 03.00 SEC_MATRIX &amp; REPOSITORIES INDEX [03 / 05]
          </span>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--pf-subtle)' }}>
            ALL ENGINEERING DOMAINS
          </span>
        </div>

        <div className="portfolio-grid-3" style={{ marginBottom: 14 }}>
          {(data.systems_matrix || []).map((sys) => (
            <div
              key={sys.code}
              style={{
                padding: 12,
                borderRadius: 11,
                border: '1px solid var(--pf-border)',
                background: 'rgba(255, 255, 255, 0.02)',
                display: 'flex',
                flexDirection: 'column',
                gap: 6,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span className="mono" style={{ fontSize: 10, fontWeight: 700, color: 'var(--pf-accent)' }}>
                  {sys.code}
                </span>
                {sys.url && (
                  <a href={sys.url} target="_blank" rel="noreferrer" style={{ color: 'var(--pf-subtle)' }} title="Open on GitHub">
                    <ExternalLink size={12} />
                  </a>
                )}
              </div>
              <div style={{ fontWeight: 700, fontSize: 13, color: '#F5F2EB' }}>{sys.title}</div>
              <div style={{ fontSize: 11.5, color: 'var(--pf-subtle)', lineHeight: 1.45 }}>{sys.summary}</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 'auto', paddingTop: 4 }}>
                {(sys.repos || []).map((r) => (
                  <span key={r} className="mono" style={{ fontSize: 9.5, color: 'var(--pf-accent)', opacity: 0.88 }}>
                    [{r}]
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>

        {/* Searchable GitHub Repository Directory */}
        <div style={{ borderTop: '1px solid var(--pf-border)', paddingTop: 12 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
            <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Cpu size={13} color="var(--pf-accent)" /> GITHUB REPOSITORY DIRECTORY ({filteredRepos.length})
            </div>
            <input
              className="ultron-input mono"
              style={{ width: 240, padding: '6px 10px', fontSize: 11.5 }}
              placeholder="Filter repos by name or tech..."
              value={repoSearch}
              onChange={(e) => setRepoSearch(e.target.value)}
            />
          </div>

          <div className="portfolio-grid-2">
            {filteredRepos.map((repo) => (
              <div
                key={repo.name}
                style={{
                  padding: '9px 11px',
                  borderRadius: 9,
                  border: '1px solid var(--pf-border)',
                  background: 'rgba(0, 0, 0, 0.42)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: 10,
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div className="mono" style={{ fontSize: 12, fontWeight: 700, color: '#F5F2EB', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {repo.name}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--pf-subtle)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {repo.desc}
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                  <span className="portfolio-tag mono" style={{ fontSize: 9.5 }}>{repo.lang}</span>
                  {repo.homepage && (
                    <a href={repo.homepage} target="_blank" rel="noreferrer" className="icon-btn" title="Live Demo">
                      <Globe size={12} />
                    </a>
                  )}
                  <a href={repo.url} target="_blank" rel="noreferrer" className="icon-btn" title="GitHub">
                    <ExternalLink size={12} />
                  </a>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 04.00 SEC_STACK */}
      <section ref={stackRef} className="glass-card" style={{ padding: 16, background: 'var(--pf-card-bg)', borderColor: 'var(--pf-border)' }}>
        <div className="portfolio-index-header">
          <span className="mono" style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--pf-accent)' }}>
            // 04.00 SEC_STACK INDEX [04 / 05]
          </span>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--pf-subtle)' }}>
            LANGUAGES · AI · CLOUD · SYSTEMS
          </span>
        </div>

        <div className="portfolio-grid-2">
          {(data.tech_stack || []).map((grp) => (
            <div
              key={grp.group}
              style={{
                padding: 12,
                borderRadius: 10,
                border: '1px solid var(--pf-border)',
                background: 'rgba(255, 255, 255, 0.02)',
              }}
            >
              <div className="mono" style={{ fontSize: 10.5, fontWeight: 700, color: 'var(--pf-accent)', marginBottom: 8 }}>
                {grp.group}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {(grp.items || []).map((item) => (
                  <span key={item} className="portfolio-tag mono">
                    {item}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 05.00 SEC_DISPATCH */}
      <section ref={contactRef} className="glass-card" style={{ padding: 16, background: 'var(--pf-card-bg)', borderColor: 'var(--pf-border)' }}>
        <div className="portfolio-index-header">
          <span className="mono" style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--pf-accent)' }}>
            // 05.00 SEC_DISPATCH INDEX [05 / 05]
          </span>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--pf-subtle)' }}>
            COLLABORATION &amp; TERMINAL CONTACT
          </span>
        </div>

        <div className="portfolio-grid-2">
          <form onSubmit={handleDispatchSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <input
              className="ultron-input mono"
              placeholder="Your Name / Organization"
              value={dispatchSender}
              onChange={(e) => setDispatchSender(e.target.value)}
            />
            <input
              className="ultron-input mono"
              placeholder="Email / Handle (optional)"
              value={dispatchContact}
              onChange={(e) => setDispatchContact(e.target.value)}
            />
            <textarea
              className="ultron-input"
              rows={3}
              placeholder="Initiate dispatch: project inquiry, collaboration, or engineering note..."
              value={dispatchMsg}
              onChange={(e) => setDispatchMsg(e.target.value)}
            />
            <button type="submit" className="btn btn-primary mono">
              <Send size={13} /> TRANSMIT DISPATCH
            </button>
          </form>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <a href={data.github_url} target="_blank" rel="noreferrer" className="btn mono" style={{ textDecoration: 'none' }}>
                <Github size={13} /> GitHub (@{data.handle})
              </a>
              {data.email && (
                <a href={`mailto:${data.email}`} className="btn mono" style={{ textDecoration: 'none' }}>
                  <Mail size={13} /> {data.email}
                </a>
              )}
              {data.linkedin_url && (
                <a href={data.linkedin_url} target="_blank" rel="noreferrer" className="btn mono" style={{ textDecoration: 'none' }}>
                  <ExternalLink size={13} /> LinkedIn
                </a>
              )}
            </div>

            <div
              style={{
                flex: 1,
                padding: 10,
                borderRadius: 10,
                border: '1px solid var(--pf-border)',
                background: 'rgba(0, 0, 0, 0.45)',
                maxHeight: 160,
                overflowY: 'auto',
              }}
            >
              <div className="mono" style={{ fontSize: 10, color: 'var(--pf-accent)', marginBottom: 6, display: 'flex', alignItems: 'center', gap: 5 }}>
                <Terminal size={11} /> DISPATCH LOG ({(data.dispatches || []).length})
              </div>
              {(data.dispatches || []).length === 0 ? (
                <div style={{ fontSize: 11.5, color: 'var(--pf-subtle)' }}>
                  No dispatches recorded yet. Use the terminal form to log notes or contact inquiries.
                </div>
              ) : (
                (data.dispatches || []).map((d) => (
                  <div key={d.id} style={{ padding: '5px 0', borderBottom: '1px solid rgba(255,255,255,0.06)', fontSize: 11.5 }}>
                    <span className="mono" style={{ color: 'var(--pf-accent)' }}>{d.sender}</span>
                    {d.contact ? <span className="mono" style={{ color: 'var(--pf-subtle)' }}> ({d.contact})</span> : null}
                    <div style={{ color: '#EDE8DD', marginTop: 2 }}>{d.message}</div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
