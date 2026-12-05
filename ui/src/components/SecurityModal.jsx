import React from 'react';
import { motion } from 'framer-motion';
import { ShieldAlert } from 'lucide-react';

export default function SecurityModal({ request, onDecision }) {
  if (!request) return null;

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
          maxWidth: 450,
          padding: 22,
          borderColor: 'rgba(200, 40, 50, 0.45)',
          boxShadow: '0 24px 60px rgba(0,0,0,0.9)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: '#C82832', fontWeight: 700, fontSize: 12.5 }}>
          <ShieldAlert size={17} />
          <span>SECURITY GATE // AUTHORIZATION REQUIRED</span>
        </div>

        <div
          className="mono"
          style={{
            marginTop: 14,
            padding: 12,
            borderRadius: 9,
            background: 'rgba(2,2,3,0.94)',
            border: '1px solid rgba(255,168,56,0.12)',
            fontSize: 12,
            lineHeight: 1.6,
          }}
        >
          <div>ACTION: {request.action_name}</div>
          <div>RISK  : {String(request.risk_level || '').toUpperCase()}</div>
          <div>TARGET: {request.target || '-'}</div>
          <div style={{ marginTop: 8, color: '#EDE7DC' }}>{request.description}</div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 16 }}>
          <button className="btn" onClick={() => onDecision(request.request_id, false)}>
            Deny
          </button>
          <button className="btn btn-danger" onClick={() => onDecision(request.request_id, true)}>
            Authorize Execution
          </button>
        </div>
      </motion.div>
    </div>
  );
}
