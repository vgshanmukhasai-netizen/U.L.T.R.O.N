import React from 'react';
import { Cpu, HardDrive, Wifi, Globe, Bot, Sparkles, Clock } from 'lucide-react';

function Sparkline({ data = [], color = '#FFA62B' }) {
  const pts = data.length > 1 ? data : [18, 22, 20, 26, 24, 29];
  const width = 76;
  const height = 20;
  const step = width / Math.max(1, pts.length - 1);
  const path = pts
    .map((v, i) => {
      const x = i * step;
      const y = height - (Math.max(0, Math.min(100, v)) / 100) * (height - 4) - 2;
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
  return (
    <svg width={width} height={height} style={{ overflow: 'visible' }}>
      <path d={path} fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" opacity="0.85" />
    </svg>
  );
}

function MetricRow({ icon: Icon, label, valueText, percent, color, history }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11.5 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: '#988F82' }}>
          <Icon size={13} color={color} />
          <span>{label}</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          {history && <Sparkline data={history} color={color} />}
          <span className="mono" style={{ fontWeight: 600, color: '#F2ECE1' }}>
            {valueText}
          </span>
        </div>
      </div>
      <div className="progress-track">
        <div
          className="progress-fill"
          style={{
            width: `${Math.max(3, Math.min(100, percent))}%`,
            background: `linear-gradient(90deg, ${color}, #FFCA64)`,
          }}
        />
      </div>
    </div>
  );
}

export default function SystemPanel({ telemetry, cpuHistory, ramHistory, backendLive }) {
  const sys = telemetry?.system || {};
  const gpuPct = sys.gpu_percent;
  const gpuText = gpuPct !== null && gpuPct !== undefined ? `${gpuPct}%` : 'N/A';
  const activities = telemetry?.activities || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, flex: 1, minHeight: 0, overflowY: 'auto' }}>
      <div className="glass-card" style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 11 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span className="section-label">Host Telemetry</span>
          <span className={`pill-badge ${backendLive ? 'gold' : 'warn'}`} style={{ padding: '1px 7px', fontSize: 9.5 }}>
            {backendLive ? 'LIVE' : 'PREVIEW'}
          </span>
        </div>
        <MetricRow
          icon={Cpu}
          label="CPU"
          valueText={`${sys.cpu_percent ?? 0}%`}
          percent={sys.cpu_percent ?? 0}
          color="#FFA62B"
          history={cpuHistory}
        />
        <MetricRow
          icon={HardDrive}
          label="RAM"
          valueText={`${sys.ram_percent ?? 0}%`}
          percent={sys.ram_percent ?? 0}
          color="#D97E18"
          history={ramHistory}
        />
        <MetricRow
          icon={Sparkles}
          label="GPU"
          valueText={gpuText}
          percent={gpuPct ?? 10}
          color={gpuPct != null ? '#C82832' : '#988F82'}
        />
      </div>

      <div className="glass-card" style={{ padding: 12, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: '#988F82' }}>
            <Wifi size={12} color={sys.network_online ? '#FFA62B' : '#C82832'} />
            <span>Network</span>
          </div>
          <div style={{ marginTop: 4, fontSize: 12, fontWeight: 600 }}>
            {sys.network_online ? 'Online' : 'Offline'}
          </div>
        </div>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: '#988F82' }}>
            <Globe size={12} color={sys.internet_connected ? '#FFCA64' : '#C82832'} />
            <span>Internet</span>
          </div>
          <div style={{ marginTop: 4, fontSize: 12, fontWeight: 600 }}>
            {sys.internet_connected ? 'Connected' : 'Disconnected'}
          </div>
        </div>
      </div>

      <div className="glass-card" style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
          <span style={{ color: '#988F82', display: 'flex', alignItems: 'center', gap: 6 }}>
            <Bot size={13} color="#FFA62B" /> Active Agents
          </span>
          <span className="mono" style={{ color: '#FFCA64', fontWeight: 700 }}>
            {(telemetry?.active_agents || []).length}
          </span>
        </div>
        <div style={{ fontSize: 11, color: '#988F82' }}>
          Model: <span className="mono" style={{ color: '#F2ECE1' }}>{telemetry?.active_model || 'offline'}</span>
        </div>
      </div>

      <div className="glass-card" style={{ padding: 12, flex: 1, minHeight: 110, display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }} className="section-label">
          <Clock size={12} color="#FFA62B" />
          <span>Activity</span>
        </div>
        <div className="scrollable" style={{ display: 'flex', flexDirection: 'column', gap: 6, flex: 1 }}>
          {activities.slice(0, 8).map((act) => (
            <div
              key={act.id}
              style={{
                fontSize: 11,
                lineHeight: 1.35,
                padding: '6px 8px',
                borderRadius: 7,
                background: 'rgba(4, 4, 7, 0.55)',
                borderLeft: `2px solid ${act.category === 'voice' ? '#C82832' : 'rgba(255,166,43,0.55)'}`,
                color: '#DCD4C8',
              }}
            >
              {act.text}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
