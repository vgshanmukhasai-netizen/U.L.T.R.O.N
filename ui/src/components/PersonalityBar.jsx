import React from 'react';
import { motion } from 'framer-motion';

export default function PersonalityBar({ personalities = [], activeId = 'sovereign', onSelect }) {
  if (!personalities.length) return null;

  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: 'center',
        gap: 6,
      }}
    >
      {personalities.map((p) => {
        const isActive = p.id === activeId;
        return (
          <motion.button
            key={p.id}
            whileHover={{ scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
            onClick={() => onSelect(p.id)}
            title={p.tagline}
            className="mono"
            style={{
              padding: '3px 10px',
              borderRadius: 999,
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: '0.11em',
              cursor: 'pointer',
              background: isActive ? 'rgba(255, 166, 43, 0.10)' : 'rgba(6, 6, 8, 0.85)',
              color: isActive ? '#FFCA64' : '#78736C',
              border: `1px solid ${isActive ? 'rgba(255, 168, 56, 0.38)' : 'rgba(255, 168, 56, 0.08)'}`,
              transition: 'all 0.2s ease',
            }}
          >
            {p.short_label}
          </motion.button>
        );
      })}
    </div>
  );
}
