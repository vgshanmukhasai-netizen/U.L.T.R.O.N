import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  Search,
  Code2,
  Monitor,
  Eye,
  Workflow,
  BarChart3,
  Power,
  Play,
} from 'lucide-react';

const AGENT_ICONS = {
  research: Search,
  coding: Code2,
  computer_control: Monitor,
  vision: Eye,
  automation: Workflow,
  data_analysis: BarChart3,
};

export default function AgentsPage({ agents, onToggleAgent, onRunAgent }) {
  const [taskInputs, setTaskInputs] = useState({});
  const [runningId, setRunningId] = useState(null);

  const handleRun = async (agentId) => {
    const task = (taskInputs[agentId] || '').trim();
    if (!task) return;
    setRunningId(agentId);
    try {
      await onRunAgent(agentId, task);
      setTaskInputs((prev) => ({ ...prev, [agentId]: '' }));
    } finally {
      setRunningId(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', minHeight: 0 }}>
      <div>
        <h2 style={{ margin: 0, fontSize: 18 }}>Specialized AI Agents</h2>
        <div style={{ fontSize: 12, color: '#9F9588', marginTop: 3 }}>
          Activate and dispatch specialized modules. Live modules control Windows &amp; code; preview modules route via ULTRON&apos;s core brain.
        </div>
      </div>

      <div
        className="scrollable"
        style={{
          flex: 1,
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(290px, 1fr))',
          gap: 12,
          alignContent: 'start',
          paddingRight: 4,
        }}
      >
        {(agents || []).map((agent) => {
          const Icon = AGENT_ICONS[agent.id] || Workflow;
          const isLiveCap = agent.capability === 'live';
          return (
            <motion.div
              key={agent.id}
              whileHover={{ y: -2 }}
              className="glass-card-interactive"
              style={{
                padding: 15,
                display: 'flex',
                flexDirection: 'column',
                gap: 11,
                borderColor: agent.active ? 'rgba(255, 168, 56, 0.30)' : undefined,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: 10,
                      display: 'grid',
                      placeItems: 'center',
                      background: agent.active ? 'rgba(255,184,48,0.16)' : 'rgba(6,7,10,0.85)',
                      border: `1px solid ${agent.active ? 'rgba(255,184,48,0.5)' : 'rgba(255,184,48,0.16)'}`,
                    }}
                  >
                    <Icon size={18} color={agent.active ? '#FFB830' : '#9F9588'} />
                  </div>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 14 }}>{agent.name}</div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 2 }}>
                      <span className={`pill-badge ${agent.active ? 'gold' : ''}`} style={{ padding: '1px 7px', fontSize: 10 }}>
                        {agent.status}
                      </span>
                      <span className={`pill-badge ${isLiveCap ? 'amber' : 'warn'}`} style={{ padding: '1px 7px', fontSize: 10 }}>
                        {isLiveCap ? 'LIVE' : 'PREVIEW'}
                      </span>
                    </div>
                  </div>
                </div>

                <button
                  className={`btn ${agent.active ? 'btn-primary' : ''}`}
                  style={{ padding: '6px 10px', fontSize: 11.5 }}
                  onClick={() => onToggleAgent(agent.id)}
                >
                  <Power size={13} />
                  <span>{agent.active ? 'Active' : 'Activate'}</span>
                </button>
              </div>

              <div style={{ fontSize: 12.5, color: '#9F9588', lineHeight: 1.45 }}>
                {agent.description}
              </div>

              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  className="ultron-input"
                  style={{ padding: '7px 10px', fontSize: 12 }}
                  placeholder={`Assign task to ${agent.name}...`}
                  value={taskInputs[agent.id] || ''}
                  onChange={(e) => setTaskInputs((prev) => ({ ...prev, [agent.id]: e.target.value }))}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleRun(agent.id);
                  }}
                />
                <button
                  className="btn btn-primary"
                  style={{ padding: '6px 11px' }}
                  disabled={runningId === agent.id}
                  onClick={() => handleRun(agent.id)}
                >
                  <Play size={13} />
                </button>
              </div>

              <div style={{ borderTop: '1px solid rgba(255,184,48,0.12)', paddingTop: 8 }}>
                <div className="section-label" style={{ marginBottom: 5 }}>
                  Task History
                </div>
                {(!agent.tasks || agent.tasks.length === 0) ? (
                  <div style={{ fontSize: 11.5, color: '#787066' }}>No tasks executed in this session.</div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                    {agent.tasks.slice(0, 3).map((t) => (
                      <div
                        key={t.id}
                        style={{
                          fontSize: 11.5,
                          padding: '5px 8px',
                          borderRadius: 7,
                          background: 'rgba(6,7,10,0.8)',
                          color: '#EDE4D6',
                        }}
                      >
                        <div style={{ fontWeight: 600, color: '#FFB830' }}>{t.task}</div>
                        <div style={{ color: '#9F9588', marginTop: 2 }}>{t.summary}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}
