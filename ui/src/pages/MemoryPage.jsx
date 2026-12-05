import React, { useState } from 'react';
import { BrainCircuit, Plus, Trash2, UserCheck, Database } from 'lucide-react';

export default function MemoryPage({ memory, onSetName, onAddFact, onDeleteFact }) {
  const profile = memory?.profile || { operator_name: 'Shannu', role: 'System Administrator', facts: [], preferences: {} };
  const status = memory?.status || { backend: 'local_json', connected: false, database: 'ultron_os', messages_count: 0 };

  const [nameInput, setNameInput] = useState(profile.operator_name || 'Shannu');
  const [factInput, setFactInput] = useState('');

  const handleSaveName = (e) => {
    e.preventDefault();
    if (!nameInput.trim()) return;
    onSetName(nameInput.trim());
  };

  const handleAddFact = (e) => {
    e.preventDefault();
    if (!factInput.trim()) return;
    onAddFact(factInput.trim());
    setFactInput('');
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', minHeight: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
            <BrainCircuit size={18} color="#FFB830" /> OS Admin Long-Term Memory
          </h2>
          <div style={{ fontSize: 12, color: '#988F82', marginTop: 3 }}>
            Role: <span style={{ color: '#FFCA64' }}>{profile.role || 'System Administrator'}</span> · Persisted across restarts.
          </div>
        </div>
        <span className={`pill-badge ${status.connected ? 'gold' : 'warn'}`}>
          <Database size={12} />
          {status.connected ? `MONGODB CONNECTED (${status.database})` : `LOCAL JSON CACHE (${status.messages_count} msgs)`}
        </span>
      </div>

      <form onSubmit={handleSaveName} className="glass-card" style={{ padding: 14, display: 'flex', gap: 10, alignItems: 'center' }}>
        <UserCheck size={17} color="#FFB830" />
        <input
          className="ultron-input"
          placeholder="System Administrator name (e.g. Shannu)"
          value={nameInput}
          onChange={(e) => setNameInput(e.target.value)}
        />
        <button type="submit" className="btn btn-primary" style={{ whiteSpace: 'nowrap' }}>
          Save Admin
        </button>
      </form>

      <form onSubmit={handleAddFact} className="glass-card" style={{ padding: 14, display: 'flex', gap: 10 }}>
        <input
          className="ultron-input"
          placeholder="Teach ULTRON something to remember permanently..."
          value={factInput}
          onChange={(e) => setFactInput(e.target.value)}
        />
        <button type="submit" className="btn btn-primary" style={{ whiteSpace: 'nowrap' }}>
          <Plus size={14} /> Add Memory
        </button>
      </form>

      <div className="glass-card scrollable" style={{ flex: 1, padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div className="section-label">Remembered Facts ({(profile.facts || []).length})</div>
        {(!profile.facts || profile.facts.length === 0) ? (
          <div style={{ fontSize: 13, color: '#988F82', marginTop: 6 }}>
            No facts stored yet. Say &quot;Remember that I prefer gold and red&quot; or add one above.
          </div>
        ) : (
          profile.facts.map((fact) => (
            <div
              key={fact}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
                padding: '9px 12px',
                borderRadius: 10,
                background: 'rgba(6, 6, 9, 0.62)',
                border: '1px solid rgba(255,184,48,0.14)',
              }}
            >
              <span style={{ fontSize: 13 }}>{fact}</span>
              <button className="icon-btn" title="Forget fact" onClick={() => onDeleteFact(fact)}>
                <Trash2 size={14} color="#C82832" />
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
