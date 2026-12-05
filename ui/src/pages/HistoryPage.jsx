import React, { useState } from 'react';
import { History, Trash2, MessageSquarePlus, Search } from 'lucide-react';

export default function HistoryPage({ history, onNewConversation, onResumeOverview }) {
  const [query, setQuery] = useState('');

  const filtered = (history || []).filter((item) =>
    String(item.content || '').toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', minHeight: 0 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
            <History size={18} color="#FFB830" /> Conversation History
          </h2>
          <div style={{ fontSize: 12, color: '#9F9588', marginTop: 3 }}>
            Persisted operator conversations from MongoDB / local store
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button className="btn btn-primary" onClick={onResumeOverview}>
            <MessageSquarePlus size={14} />
            <span>Back to Command Chat</span>
          </button>
          <button className="btn btn-danger" onClick={onNewConversation}>
            <Trash2 size={14} />
            <span>Clear Active Context</span>
          </button>
        </div>
      </div>

      <div style={{ position: 'relative' }}>
        <Search size={15} color="#9F9588" style={{ position: 'absolute', left: 12, top: 12 }} />
        <input
          className="ultron-input"
          style={{ paddingLeft: 34 }}
          placeholder="Search past turns..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      <div className="glass-card scrollable" style={{ flex: 1, padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        {filtered.length === 0 ? (
          <div style={{ color: '#9F9588', fontSize: 13 }}>No persisted messages found yet.</div>
        ) : (
          filtered.map((item, idx) => (
            <div
              key={`${item.timestamp || idx}-${idx}`}
              style={{
                padding: '10px 12px',
                borderRadius: 10,
                background: 'rgba(6, 7, 10, 0.78)',
                border: '1px solid rgba(255,184,48,0.16)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 4 }}>
                <span className="mono" style={{ fontWeight: 700, color: item.role === 'user' ? '#FFB830' : '#E82A38' }}>
                  {String(item.role || '').toUpperCase()}
                </span>
                <span className="mono" style={{ color: '#9F9588' }}>
                  {item.provider ? `${item.provider} · ` : ''}
                  {item.timestamp ? new Date(item.timestamp).toLocaleString() : ''}
                </span>
              </div>
              <div style={{ fontSize: 13, lineHeight: 1.45, whiteSpace: 'pre-wrap' }}>{item.content}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
