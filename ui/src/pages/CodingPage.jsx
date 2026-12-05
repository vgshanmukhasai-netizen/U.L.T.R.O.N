import React, { useState } from 'react';
import { Code2, Send } from 'lucide-react';

const TEMPLATES = [
  'Write a clean Python FastAPI endpoint with Pydantic validation',
  'Debug why an async WebSocket disconnects in React',
  'Refactor a Windows automation script for better error handling',
];

export default function CodingPage({ messages, onSendCodingTask }) {
  const [prompt, setPrompt] = useState('');

  const codingMessages = (messages || []).filter((m) => m.role === 'assistant' || m.role === 'user').slice(-10);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!prompt.trim()) return;
    onSendCodingTask(prompt.trim());
    setPrompt('');
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', minHeight: 0 }}>
      <div>
        <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
          <Code2 size={18} color="#FFB830" /> Coding Assistant
        </h2>
        <div style={{ fontSize: 12, color: '#9F9588', marginTop: 3 }}>
          Powered by ULTRON&apos;s Gemini / Ollama neural backend with Coding Agent context.
        </div>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {TEMPLATES.map((tpl) => (
          <button key={tpl} className="btn" style={{ fontSize: 11.5 }} onClick={() => setPrompt(tpl)}>
            {tpl}
          </button>
        ))}
      </div>

      <div className="glass-card scrollable" style={{ flex: 1, padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        {codingMessages.map((msg) => (
          <div
            key={msg.id}
            style={{
              padding: '10px 12px',
              borderRadius: 10,
              background: 'rgba(6, 7, 10, 0.84)',
              borderLeft: `3px solid ${msg.role === 'user' ? '#FFB830' : '#E82A38'}`,
            }}
          >
            <div className="mono" style={{ fontSize: 11, fontWeight: 700, color: msg.role === 'user' ? '#FFB830' : '#E82A38', marginBottom: 4 }}>
              {msg.role === 'user' ? 'PROMPT' : 'ULTRON CODE'}
            </div>
            <div className="mono" style={{ fontSize: 12.5, lineHeight: 1.55, whiteSpace: 'pre-wrap' }}>
              {msg.content}
            </div>
          </div>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="glass-card" style={{ padding: 10, display: 'flex', gap: 8 }}>
        <input
          className="ultron-input"
          placeholder="Describe code to generate, debug, or review..."
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />
        <button type="submit" className="btn btn-primary">
          <Send size={14} /> Run
        </button>
      </form>
    </div>
  );
}
