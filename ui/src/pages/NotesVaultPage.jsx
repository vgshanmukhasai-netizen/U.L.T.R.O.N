import React, { useCallback, useEffect, useState } from 'react';
import {
  Camera,
  AlertTriangle,
  RefreshCw,
  Search,
  Pin,
  Trash2,
  GraduationCap,
  Plus,
  Layers,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api/client.js';

const CATEGORIES = ['all', 'error', 'code', 'lecture', 'notes'];

function categoryAccent(cat) {
  switch ((cat || '').toLowerCase()) {
    case 'error':
      return { color: '#F06A72', border: 'rgba(220, 62, 72, 0.35)', bg: 'rgba(200, 40, 50, 0.14)' };
    case 'code':
      return { color: '#FFCA64', border: 'rgba(255, 198, 88, 0.35)', bg: 'rgba(255, 166, 43, 0.12)' };
    case 'lecture':
      return { color: '#9CC2FF', border: 'rgba(136, 168, 224, 0.35)', bg: 'rgba(92, 128, 200, 0.14)' };
    default:
      return { color: '#D8CFC2', border: 'rgba(255, 168, 56, 0.22)', bg: 'rgba(255, 168, 56, 0.08)' };
  }
}

export default function NotesVaultPage({ backendLive = false, refreshNonce = 0 }) {
  const [notes, setNotes] = useState([]);
  const [summary, setSummary] = useState({ total: 0, pinned: 0, flashcards: 0, categories: {} });
  const [category, setCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [flippedMap, setFlippedMap] = useState({});
  const [showPasteForm, setShowPasteForm] = useState(false);
  const [pasteTitle, setPasteTitle] = useState('');
  const [pasteCategory, setPasteCategory] = useState('error');
  const [pasteText, setPasteText] = useState('');

  const loadNotes = useCallback(async (cat = category, q = search) => {
    try {
      const qs = new URLSearchParams();
      if (cat && cat !== 'all') qs.set('category', cat);
      if (q.trim()) qs.set('q', q.trim());
      const suffix = qs.toString() ? `?${qs.toString()}` : '';
      const data = await apiGet(`/api/notes${suffix}`);
      setNotes(Array.isArray(data.notes) ? data.notes : []);
      if (data.summary) setSummary(data.summary);
    } catch {
      setStatusMsg('Could not load notes vault right now.');
    }
  }, [category, search]);

  useEffect(() => {
    loadNotes(category, search);
  }, [category, refreshNonce, loadNotes, search]);

  const handleClipScreen = async (mode = 'auto') => {
    setBusy(true);
    setStatusMsg(mode === 'error' ? 'Capturing screen error...' : 'Capturing screen note...');
    try {
      const res = await apiPost('/api/notes/clip-screen', {
        mode,
        prompt: mode === 'error' ? 'Explain this screen error and how to fix it.' : '',
      });
      if (res.ok && res.note) {
        setStatusMsg(`Clipped "${res.note.title}" (${res.note.provider || 'offline'}).`);
      }
      await loadNotes(category, search);
    } catch (err) {
      setStatusMsg(`Clip failed: ${err?.message || 'screen capture unavailable'}`);
    } finally {
      setBusy(false);
    }
  };

  const handleClipText = async (e) => {
    e.preventDefault();
    if (!pasteText.trim()) return;
    setBusy(true);
    setStatusMsg('Analyzing pasted snippet...');
    try {
      const res = await apiPost('/api/notes/clip-text', {
        title: pasteTitle.trim(),
        category: pasteCategory,
        text: pasteText.trim(),
      });
      if (res.ok) {
        setPasteTitle('');
        setPasteText('');
        setShowPasteForm(false);
        setStatusMsg(`Saved "${res.note?.title || 'note'}" with ${res.note?.flashcards?.length || 0} flashcard(s).`);
        await loadNotes(category, search);
      }
    } catch (err) {
      setStatusMsg(`Save failed: ${err?.message || 'invalid input'}`);
    } finally {
      setBusy(false);
    }
  };

  const handleTogglePin = async (noteId) => {
    try {
      await apiPost(`/api/notes/${encodeURIComponent(noteId)}/pin`, {});
      await loadNotes(category, search);
    } catch {
      setStatusMsg('Failed to update pin.');
    }
  };

  const handlePromoteKb = async (noteId) => {
    setBusy(true);
    try {
      const res = await apiPost(`/api/notes/${encodeURIComponent(noteId)}/promote-kb`, {});
      setStatusMsg(`Promoted ${res.promoted_count || 0} flashcard(s) into ULTRON Personal KB.`);
    } catch {
      setStatusMsg('Could not promote flashcards to KB.');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (noteId) => {
    try {
      await apiDelete(`/api/notes/${encodeURIComponent(noteId)}`);
      setStatusMsg('Note removed from vault.');
      await loadNotes(category, search);
    } catch {
      setStatusMsg('Delete failed.');
    }
  };

  const toggleFlip = (key) => {
    setFlippedMap((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div
      className="scrollable"
      style={{
        height: '100%',
        minHeight: 0,
        display: 'flex',
        flexDirection: 'column',
        gap: 14,
        padding: '4px 4px 16px',
      }}
    >
      {/* Header Card */}
      <div className="glass-card" style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="section-label">Screen-to-Note & Error Clipper</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: '#F2ECE1', marginTop: 2 }}>
              Notes & Flashcards Vault
            </div>
            <div className="mono" style={{ fontSize: 11, color: '#988F82', marginTop: 3 }}>
              {summary.total || 0} NOTES · {summary.flashcards || 0} FLASHCARDS · {summary.pinned || 0} PINNED · HOTKEY: CTRL+SHIFT+U
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <button className="btn btn-primary" disabled={busy || !backendLive} onClick={() => handleClipScreen('auto')}>
              <Camera size={14} />
              <span>Clip Screen (Ctrl+Shift+U)</span>
            </button>
            <button className="btn" disabled={busy || !backendLive} onClick={() => handleClipScreen('error')}>
              <AlertTriangle size={14} color="#F06A72" />
              <span>Explain Screen Error</span>
            </button>
            <button className="btn" onClick={() => setShowPasteForm((v) => !v)}>
              <Plus size={14} color="#FFCA64" />
              <span>Paste Clip</span>
              {showPasteForm ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
            </button>
            <button className="btn" onClick={() => loadNotes(category, search)} title="Refresh Vault">
              <RefreshCw size={14} />
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                className={`pill-badge ${category === cat ? 'gold' : ''}`}
                style={{ cursor: 'pointer', textTransform: 'uppercase', fontSize: 10.5, letterSpacing: '0.06em' }}
                onClick={() => setCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>
          <div style={{ position: 'relative', minWidth: 220, flex: '0 1 280px' }}>
            <Search
              size={13}
              color="#988F82"
              style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', pointerEvents: 'none' }}
            />
            <input
              type="text"
              className="ultron-input"
              placeholder="Search notes, errors, code..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ paddingLeft: 30, width: '100%' }}
            />
          </div>
        </div>

        {statusMsg && (
          <div
            className="mono"
            style={{
              fontSize: 11,
              color: '#FFCA64',
              padding: '6px 10px',
              borderRadius: 8,
              background: 'rgba(255, 166, 43, 0.08)',
              border: '1px solid rgba(255, 166, 43, 0.2)',
            }}
          >
            {statusMsg}
          </div>
        )}
      </div>

      {/* Quick Paste Clipper Form */}
      {showPasteForm && (
        <form
          onSubmit={handleClipText}
          className="glass-card"
          style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}
        >
          <div className="section-label">Quick Error / Code / Lecture Clipper</div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <input
              type="text"
              className="ultron-input"
              placeholder="Note title (optional — auto-generated if empty)"
              value={pasteTitle}
              onChange={(e) => setPasteTitle(e.target.value)}
              style={{ flex: '1 1 240px' }}
            />
            <select
              className="ultron-input"
              value={pasteCategory}
              onChange={(e) => setPasteCategory(e.target.value)}
              style={{ flex: '0 0 140px' }}
            >
              <option value="error">Error</option>
              <option value="code">Code</option>
              <option value="lecture">Lecture</option>
              <option value="notes">Notes</option>
            </select>
          </div>
          <textarea
            className="ultron-input mono"
            rows={4}
            placeholder="Paste a traceback, code snippet, or lecture notes..."
            value={pasteText}
            onChange={(e) => setPasteText(e.target.value)}
            style={{ width: '100%', resize: 'vertical', fontSize: 12 }}
          />
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button type="button" className="btn" onClick={() => setShowPasteForm(false)}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={busy || !pasteText.trim()}>
              <Layers size={14} />
              <span>Save & Generate Flashcards</span>
            </button>
          </div>
        </form>
      )}

      {/* Notes Grid */}
      {notes.length === 0 ? (
        <div
          className="glass-card"
          style={{
            padding: 32,
            textAlign: 'center',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 10,
          }}
        >
          <Camera size={26} color="#FFCA64" style={{ opacity: 0.8 }} />
          <div style={{ fontSize: 15, fontWeight: 600, color: '#F2ECE1' }}>Your vault is empty</div>
          <div style={{ fontSize: 12.5, color: '#988F82', maxWidth: 420 }}>
            Press <span className="mono" style={{ color: '#FFCA64' }}>Ctrl+Shift+U</span> anytime to capture your screen into structured notes and flashcards, or paste an error traceback above.
          </div>
        </div>
      ) : (
        <div className="portfolio-grid-2" style={{ gap: 12 }}>
          {notes.map((note) => {
            const acc = categoryAccent(note.category);
            const cards = Array.isArray(note.flashcards) ? note.flashcards : [];
            return (
              <div
                key={note.id}
                className="glass-card glass-card-interactive"
                style={{
                  padding: 14,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                  borderColor: note.pinned ? 'rgba(255, 202, 100, 0.45)' : undefined,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center', marginBottom: 4 }}>
                      <span
                        className="pill-badge mono"
                        style={{
                          fontSize: 9.5,
                          textTransform: 'uppercase',
                          color: acc.color,
                          borderColor: acc.border,
                          background: acc.bg,
                        }}
                      >
                        {note.category || 'notes'}
                      </span>
                      <span className="pill-badge mono" style={{ fontSize: 9.5, textTransform: 'uppercase' }}>
                        {note.provider || 'offline'}
                      </span>
                      {note.pinned && (
                        <span className="pill-badge gold mono" style={{ fontSize: 9.5 }}>
                          PINNED
                        </span>
                      )}
                    </div>
                    <div style={{ fontSize: 14.5, fontWeight: 700, color: '#F2ECE1' }}>{note.title}</div>
                  </div>
                  <div style={{ display: 'flex', gap: 4, flexShrink: 0 }}>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() => handleTogglePin(note.id)}
                      title={note.pinned ? 'Unpin note' : 'Pin note'}
                    >
                      <Pin size={13} color={note.pinned ? '#FFCA64' : '#988F82'} />
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() => handleDelete(note.id)}
                      title="Delete note"
                    >
                      <Trash2 size={13} color="#F06A72" />
                    </button>
                  </div>
                </div>

                {note.preview_data_url && (
                  <img
                    src={note.preview_data_url}
                    alt={note.title}
                    style={{
                      width: '100%',
                      maxHeight: 160,
                      objectFit: 'cover',
                      borderRadius: 8,
                      border: '1px solid rgba(255, 168, 56, 0.16)',
                    }}
                  />
                )}

                <div style={{ fontSize: 12.5, color: '#E8DFD1', lineHeight: 1.45 }}>{note.summary}</div>

                {note.extracted_text && (
                  <pre
                    className="mono"
                    style={{
                      margin: 0,
                      padding: '8px 10px',
                      borderRadius: 8,
                      fontSize: 11,
                      lineHeight: 1.4,
                      background: 'rgba(6, 6, 9, 0.72)',
                      border: '1px solid rgba(255, 168, 56, 0.12)',
                      color: '#D8CFC2',
                      whiteSpace: 'pre-wrap',
                      maxHeight: 120,
                      overflow: 'auto',
                    }}
                  >
                    {note.extracted_text}
                  </pre>
                )}

                {note.explanation && note.explanation !== note.summary && (
                  <div style={{ fontSize: 12, color: '#B4AA9B', lineHeight: 1.45 }}>{note.explanation}</div>
                )}

                {cards.length > 0 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <div className="section-label" style={{ fontSize: 10 }}>
                      Flashcards ({cards.length}) — click to flip
                    </div>
                    {cards.map((card, idx) => {
                      const flipKey = `${note.id}:${idx}`;
                      const flipped = Boolean(flippedMap[flipKey]);
                      return (
                        <button
                          key={flipKey}
                          type="button"
                          onClick={() => toggleFlip(flipKey)}
                          style={{
                            textAlign: 'left',
                            padding: '8px 10px',
                            borderRadius: 8,
                            cursor: 'pointer',
                            background: flipped ? 'rgba(255, 166, 43, 0.14)' : 'rgba(18, 16, 14, 0.65)',
                            border: flipped
                              ? '1px solid rgba(255, 202, 100, 0.35)'
                              : '1px solid rgba(255, 168, 56, 0.14)',
                            color: flipped ? '#FFCA64' : '#F2ECE1',
                            fontSize: 12,
                            lineHeight: 1.38,
                          }}
                        >
                          <span className="mono" style={{ fontSize: 10, opacity: 0.75, marginRight: 6 }}>
                            {flipped ? 'A:' : 'Q:'}
                          </span>
                          {flipped ? card.a : card.q}
                        </button>
                      );
                    })}
                  </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 'auto', paddingTop: 4 }}>
                  <span className="mono" style={{ fontSize: 10, color: '#988F82' }}>
                    {note.created_at ? new Date(note.created_at).toLocaleString() : ''}
                  </span>
                  {cards.length > 0 && (
                    <button
                      type="button"
                      className="btn"
                      style={{ fontSize: 11, padding: '5px 10px' }}
                      disabled={busy || !backendLive}
                      onClick={() => handlePromoteKb(note.id)}
                    >
                      <GraduationCap size={13} color="#FFCA64" />
                      <span>Train to ULTRON KB</span>
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
