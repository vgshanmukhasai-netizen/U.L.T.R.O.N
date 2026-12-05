import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Mic, Paperclip, Send, AudioWaveform, X } from 'lucide-react';

export default function ChatDock({
  messages,
  operatorName,
  voiceState,
  onSend,
  onMicClick,
  onOpenVoiceMode,
}) {
  const [input, setInput] = useState('');
  const [attachment, setAttachment] = useState(null);
  const fileRef = useRef(null);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!input.trim() && !attachment) return;
    onSend(input.trim() || `Analyze attached file: ${attachment.name}`, attachment);
    setInput('');
    setAttachment(null);
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setAttachment({
        name: file.name,
        text: typeof reader.result === 'string' ? reader.result.slice(0, 6000) : '',
      });
    };
    reader.readAsText(file);
    e.target.value = '';
  };

  const userLabel = (operatorName || 'Shannu').toUpperCase();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, flex: 1, minHeight: 0, width: '100%' }}>
      <div
        className="scrollable"
        style={{
          flex: 1,
          minHeight: 0,
          padding: '2px 2px',
          display: 'flex',
          flexDirection: 'column',
          gap: 7,
        }}
      >
        <AnimatePresence initial={false}>
          {messages.map((msg) => {
            const isUser = msg.role === 'user';
            return (
              <motion.div
                key={msg.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.16 }}
                style={{
                  alignSelf: isUser ? 'flex-end' : 'flex-start',
                  maxWidth: '92%',
                  padding: '6px 9px',
                  borderRadius: 10,
                  background: isUser
                    ? 'rgba(255, 166, 43, 0.08)'
                    : 'rgba(10, 10, 14, 0.18)',
                  border: isUser
                    ? '1px solid rgba(255, 184, 78, 0.22)'
                    : '1px solid rgba(255, 200, 110, 0.10)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 2 }}>
                  <span
                    className="mono"
                    style={{
                      fontSize: 9,
                      fontWeight: 700,
                      letterSpacing: '0.09em',
                      color: isUser ? '#FFCA64' : '#E0444E',
                      textShadow: '0 1px 4px rgba(0, 0, 0, 0.85)',
                    }}
                  >
                    {isUser ? userLabel : 'ULTRON'}
                  </span>
                  {msg.badge && (
                    <span className="mono" style={{ fontSize: 8.5, color: '#A39889' }}>
                      {msg.badge}
                    </span>
                  )}
                </div>
                <div
                  style={{
                    fontSize: 11.5,
                    lineHeight: 1.4,
                    whiteSpace: 'pre-wrap',
                    color: '#F7F2E8',
                    textShadow: '0 1px 4px rgba(0, 0, 0, 0.85)',
                  }}
                >
                  {msg.content}
                </div>
              </motion.div>
            );
          })}
        </AnimatePresence>
        <div ref={endRef} />
      </div>

      {attachment && (
        <div
          className="pill-badge amber"
          style={{ alignSelf: 'flex-start', padding: '3px 8px', fontSize: 10, justifyContent: 'space-between' }}
        >
          <span>Attached: {attachment.name}</span>
          <X size={11} style={{ cursor: 'pointer' }} onClick={() => setAttachment(null)} />
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        style={{
          padding: '4px 6px',
          borderRadius: 10,
          background: 'rgba(6, 6, 10, 0.22)',
          border: '1px solid rgba(255, 200, 110, 0.14)',
          display: 'flex',
          alignItems: 'center',
          gap: 4,
        }}
      >
        <input ref={fileRef} type="file" style={{ display: 'none' }} onChange={handleFileChange} />
        <button
          type="button"
          className="icon-btn"
          style={{ width: 26, height: 26, background: 'transparent', borderColor: 'transparent' }}
          title="Attach file"
          onClick={() => fileRef.current?.click()}
        >
          <Paperclip size={13} />
        </button>

        <input
          className="ultron-input"
          style={{ border: 'none', background: 'transparent', padding: '4px 3px', fontSize: 11.5 }}
          placeholder="Ask ULTRON..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />

        <button
          type="button"
          className={`icon-btn ${voiceState === 'listening' ? 'red-active' : ''}`}
          style={{ width: 26, height: 26, background: 'transparent', borderColor: 'transparent' }}
          title="Speak a command"
          onClick={onMicClick}
        >
          <Mic size={13} />
        </button>

        <button
          type="button"
          className="icon-btn"
          style={{ width: 26, height: 26, background: 'transparent', borderColor: 'transparent' }}
          title="Voice Mode"
          onClick={onOpenVoiceMode}
        >
          <AudioWaveform size={13} />
        </button>

        <button type="submit" className="btn btn-primary" style={{ padding: '4px 8px' }}>
          <Send size={12} />
        </button>
      </form>
    </div>
  );
}
