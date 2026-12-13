import React from 'react';
import { motion } from 'framer-motion';
import { Eye, CheckCircle2, X } from 'lucide-react';

export default function ScreenCopilotModal({ proposal, onDecision }) {
  if (!proposal) return null;

  const actions = Array.isArray(proposal.actions) ? proposal.actions : [];

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 60,
        background: 'rgba(2, 2, 3, 0.85)',
        backdropFilter: 'blur(12px)',
        display: 'grid',
        placeItems: 'center',
        padding: 20,
      }}
    >
      <motion.div
        initial={{ scale: 0.95, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        className="glass-card"
        style={{
          width: '100%',
          maxWidth: 490,
          padding: 22,
          borderColor: 'rgba(255, 184, 48, 0.45)',
          boxShadow: '0 24px 60px rgba(0,0,0,0.9)',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 10,
            color: '#FFB830',
            fontWeight: 700,
            fontSize: 12.5,
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Eye size={17} />
            LIVE SCREEN COPILOT // PERMISSION TO COMPLETE
          </span>
          <button
            className="icon-btn"
            title="Dismiss"
            onClick={() => onDecision(proposal.proposal_id, false)}
          >
            <X size={13} />
          </button>
        </div>

        <div style={{ marginTop: 10, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span className="pill-badge gold mono" style={{ fontSize: 10.5 }}>
            WINDOW: {proposal.active_window || 'Desktop'}
          </span>
          <span className="pill-badge mono" style={{ fontSize: 10.5, color: '#FFCA64' }}>
            CONFIDENCE: {Math.round((proposal.confidence || 0.78) * 100)}%
          </span>
          {proposal.detected_situation && (
            <span className="pill-badge mono" style={{ fontSize: 10.5, color: '#EAE0D5' }}>
              {proposal.detected_situation}
            </span>
          )}
        </div>

        <div
          style={{
            marginTop: 12,
            padding: 12,
            borderRadius: 9,
            background: 'rgba(2,2,3,0.94)',
            border: '1px solid rgba(255,168,56,0.14)',
            fontSize: 12.5,
            lineHeight: 1.55,
            color: '#F2ECE1',
          }}
        >
          <div style={{ fontWeight: 700, color: '#FFCA64', marginBottom: 4 }}>
            {proposal.suggestion_title || 'Complete current task'}
          </div>
          {proposal.screen_summary && (
            <div style={{ fontSize: 11.5, color: '#988F82', marginBottom: 6 }}>
              Observed: {proposal.screen_summary}
            </div>
          )}
          <div>{proposal.explanation}</div>

          {actions.length > 0 && (
            <div
              className="mono"
              style={{
                marginTop: 10,
                paddingTop: 8,
                borderTop: '1px solid rgba(255,168,56,0.12)',
                fontSize: 11,
                color: '#B4AA9D',
              }}
            >
              <div style={{ color: '#FFB830', marginBottom: 4 }}>PLANNED ACTIONS:</div>
              {actions.map((act, idx) => (
                <div key={`${act.tool}-${idx}`} style={{ wordBreak: 'break-word' }}>
                  • {act.tool}({JSON.stringify(act.args || {})})
                </div>
              ))}
            </div>
          )}
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 16 }}>
          <button className="btn" onClick={() => onDecision(proposal.proposal_id, false)}>
            Dismiss
          </button>
          <button className="btn btn-primary" onClick={() => onDecision(proposal.proposal_id, true)}>
            <CheckCircle2 size={14} /> Allow &amp; Complete
          </button>
        </div>
      </motion.div>
    </div>
  );
}
