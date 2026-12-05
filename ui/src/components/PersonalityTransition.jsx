import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';

export default function PersonalityTransition({ personality, visible }) {
  if (!personality) return null;

  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.28 }}
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 55,
            pointerEvents: 'none',
            display: 'grid',
            placeItems: 'center',
            background: 'radial-gradient(circle at 50% 42%, rgba(255, 166, 43, 0.07), rgba(2, 2, 3, 0.65))',
          }}
        >
          <div className="holo-scanline" />

          <motion.div
            initial={{ y: 10, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: -8, opacity: 0 }}
            transition={{ duration: 0.26 }}
            style={{
              padding: '14px 26px',
              textAlign: 'center',
              background: 'rgba(6, 6, 8, 0.86)',
              backdropFilter: 'blur(16px)',
              borderRadius: 12,
              border: '1px solid rgba(255, 168, 56, 0.22)',
            }}
          >
            <div className="mono" style={{ fontSize: 10, letterSpacing: '0.26em', color: '#C82832' }}>
              SYNAPTIC RECALIBRATION
            </div>
            <div
              style={{
                marginTop: 5,
                fontSize: 17,
                fontWeight: 700,
                letterSpacing: '0.18em',
                color: '#FFCA64',
              }}
            >
              {personality.name}
            </div>
            <div style={{ marginTop: 4, fontSize: 11.5, color: '#9F9588' }}>
              {personality.tagline}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
