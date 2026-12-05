import React, { useState } from 'react';
import { FlaskConical, Cpu, LineChart, Search, Globe } from 'lucide-react';
import { apiPost } from '../api/client.js';

const CALC_PRESETS = [
  { label: 'RC Cutoff (1kΩ, 1µF)', domain: 'circuit', formula: 'rc_filter', params: { resistance: 1000, capacitance: 1e-6 } },
  { label: 'RLC Resonance (10mH, 10µF)', domain: 'circuit', formula: 'rlc_resonance', params: { resistance: 8, inductance: 0.01, capacitance: 1e-5 } },
  { label: 'LED Resistor (12V -> 2V)', domain: 'circuit', formula: 'led_resistor', params: { v_supply: 12, v_led: 2, current_ma: 20 } },
  { label: 'Cantilever Beam (500N Al)', domain: 'mechanics', formula: 'cantilever_beam', params: { force_n: 500, length_m: 0.5, width_m: 0.04, height_m: 0.02 } },
  { label: 'Motor Power (12Nm @ 1800RPM)', domain: 'mechanics', formula: 'torque_power', params: { torque_nm: 12, rpm: 1800 } },
  { label: 'LEO Orbit Velocity (400km)', domain: 'mechanics', formula: 'orbital_velocity', params: { altitude_km: 400 } },
];

const SIM_KINDS = [
  { id: 'damped_oscillator', label: 'Damped Harmonic Oscillator' },
  { id: 'rlc_step', label: 'RLC Step Transient' },
  { id: 'thermal_cooling', label: 'Thermal Heatsink Cooling' },
  { id: 'projectile', label: 'Projectile Trajectory' },
];

function SimPlot({ sim }) {
  if (!sim || !sim.points || sim.points.length < 2) return null;
  const pts = sim.points;
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const w = 520;
  const h = 150;
  const path = pts
    .map((p, idx) => {
      const px = ((p.x - minX) / Math.max(1e-9, maxX - minX)) * (w - 20) + 10;
      const py = h - 12 - ((p.y - minY) / Math.max(1e-9, maxY - minY)) * (h - 24);
      return `${idx === 0 ? 'M' : 'L'}${px.toFixed(1)},${py.toFixed(1)}`;
    })
    .join(' ');

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <div style={{ fontSize: 12, color: '#FFCA64' }}>{sim.summary}</div>
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: 155, background: 'rgba(5,5,8,0.55)', borderRadius: 10 }}>
        <path d={path} fill="none" stroke="#FFB830" strokeWidth="2.2" />
      </svg>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10.5, color: '#988F82' }}>
        <span>X: {sim.x_label}</span>
        <span>Y: {sim.y_label}</span>
      </div>
    </div>
  );
}

export default function RnDPage() {
  const [calcOutput, setCalcOutput] = useState(null);
  const [simOutput, setSimOutput] = useState(null);
  const [query, setQuery] = useState('');
  const [papers, setPapers] = useState([]);
  const [webSummary, setWebSummary] = useState('');
  const [busy, setBusy] = useState(false);

  const runCalc = async (preset) => {
    try {
      const res = await apiPost('/api/rnd/calculate', {
        domain: preset.domain,
        formula: preset.formula,
        params: preset.params,
      });
      setCalcOutput(res);
    } catch (err) {
      setCalcOutput({ summary: err.message });
    }
  };

  const runSim = async (kind) => {
    try {
      const res = await apiPost('/api/rnd/simulate', { kind, params: {} });
      setSimOutput(res);
    } catch (err) {
      setSimOutput({ summary: err.message });
    }
  };

  const searchTech = async (mode) => {
    if (!query.trim()) return;
    setBusy(true);
    try {
      if (mode === 'arxiv') {
        const res = await apiPost('/api/rnd/arxiv', { query: query.trim(), max_results: 4 });
        setPapers(res.papers || []);
        setWebSummary('');
      } else {
        const res = await apiPost('/api/research', { query: query.trim(), max_results: 4 });
        setWebSummary(res.summary || '');
        setPapers([]);
      }
    } catch (err) {
      setWebSummary(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scrollable" style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%', minHeight: 0, paddingRight: 4 }}>
      <div>
        <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
          <FlaskConical size={18} color="#FFB830" /> R&amp;D Engineering, Simulations &amp; Tech Search
        </h2>
        <div style={{ fontSize: 12, color: '#988F82', marginTop: 3 }}>
          Circuit &amp; mechanical calculators, NumPy physics/RLC transient simulations, arXiv papers &amp; live web research.
        </div>
      </div>

      <div className="glass-card" style={{ padding: 13, display: 'flex', flexDirection: 'column', gap: 9 }}>
        <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <Cpu size={13} color="#FFB830" /> Circuit &amp; Mechanical Calculators
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {CALC_PRESETS.map((p) => (
            <button key={p.label} className="btn" style={{ fontSize: 11.5 }} onClick={() => runCalc(p)}>
              {p.label}
            </button>
          ))}
        </div>
        {calcOutput && (
          <div className="pill-badge gold" style={{ alignSelf: 'flex-start', padding: '5px 11px', whiteSpace: 'pre-wrap' }}>
            {calcOutput.summary}
          </div>
        )}
      </div>

      <div className="glass-card" style={{ padding: 13, display: 'flex', flexDirection: 'column', gap: 9 }}>
        <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <LineChart size={13} color="#E82A38" /> NumPy Engineering Simulations
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {SIM_KINDS.map((s) => (
            <button key={s.id} className="btn btn-primary" style={{ fontSize: 11.5 }} onClick={() => runSim(s.id)}>
              {s.label}
            </button>
          ))}
        </div>
        <SimPlot sim={simOutput} />
      </div>

      <div className="glass-card" style={{ padding: 13, display: 'flex', flexDirection: 'column', gap: 9 }}>
        <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <Globe size={13} color="#FFB830" /> Technical Databases (arXiv) &amp; Internet Research
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            className="ultron-input"
            placeholder="Search robotics, transformers, solid-state batteries, GaN inverters..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="btn btn-primary" disabled={busy} onClick={() => searchTech('arxiv')}>
            <Search size={13} /> arXiv
          </button>
          <button className="btn" disabled={busy} onClick={() => searchTech('web')}>
            <Globe size={13} /> Web
          </button>
        </div>

        {webSummary && (
          <div style={{ fontSize: 12.5, lineHeight: 1.5, color: '#EDE7DC', padding: 10, background: 'rgba(5,5,8,0.55)', borderRadius: 9 }}>
            {webSummary}
          </div>
        )}

        {papers.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {papers.map((p) => (
              <div key={p.url} style={{ padding: 10, background: 'rgba(5,5,8,0.55)', borderRadius: 9, border: '1px solid rgba(255,184,48,0.14)' }}>
                <div style={{ fontWeight: 600, color: '#FFCA64', fontSize: 13 }}>{p.title}</div>
                <div style={{ fontSize: 11.5, color: '#988F82', marginTop: 4 }}>{p.summary}...</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
