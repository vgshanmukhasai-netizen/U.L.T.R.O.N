import React from 'react';
import { Activity, Cpu, HardDrive, BatteryCharging, Wifi } from 'lucide-react';

function AreaChart({ data = [], stroke = '#FFB830', label }) {
  const pts = data.length > 1 ? data : [15, 22, 19, 28, 25, 31];
  const w = 360;
  const h = 95;
  const step = w / Math.max(1, pts.length - 1);
  const line = pts
    .map((v, i) => `${i === 0 ? 'M' : 'L'}${(i * step).toFixed(1)},${(h - (Math.max(0, Math.min(100, v)) / 100) * (h - 10) - 5).toFixed(1)}`)
    .join(' ');
  const area = `${line} L${w},${h} L0,${h} Z`;

  return (
    <div className="glass-card" style={{ padding: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
        <span className="section-label">{label}</span>
        <span className="mono" style={{ color: stroke, fontWeight: 700, fontSize: 13 }}>
          {pts[pts.length - 1]}%
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: 95 }}>
        <path d={area} fill={stroke} opacity="0.16" />
        <path d={line} fill="none" stroke={stroke} strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    </div>
  );
}

export default function SystemMonitorPage({ telemetry, cpuHistory, ramHistory, backendLive }) {
  const sys = telemetry?.system || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', minHeight: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Activity size={18} color="#FFB830" /> System Monitor
          </h2>
          <div style={{ fontSize: 12, color: '#9F9588', marginTop: 3 }}>
            {sys.hostname} · {sys.os_name} {sys.os_release} · Uptime {sys.uptime_human || '-'}
          </div>
        </div>
        <span className={`pill-badge ${backendLive ? 'gold' : 'warn'}`}>
          {backendLive ? 'LIVE TELEMETRY' : 'SIMULATED PREVIEW'}
        </span>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
        <AreaChart data={cpuHistory} stroke="#FFB830" label={`CPU (${sys.cpu_cores || 0} cores)`} />
        <AreaChart data={ramHistory} stroke="#E82A38" label={`RAM (${sys.ram_used_gb || 0}/${sys.ram_total_gb || 0} GB)`} />
      </div>

      <div className="scrollable" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(210px, 1fr))', gap: 12 }}>
        <div className="glass-card" style={{ padding: 14 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <HardDrive size={13} color="#FFB830" /> Storage
          </div>
          <div className="mono" style={{ fontSize: 20, fontWeight: 700, marginTop: 8 }}>
            {sys.disk_free_gb ?? 0} GB free
          </div>
          <div style={{ fontSize: 12, color: '#9F9588', marginTop: 4 }}>
            {sys.disk_percent ?? 0}% used of {sys.disk_total_gb ?? 0} GB
          </div>
        </div>

        <div className="glass-card" style={{ padding: 14 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <BatteryCharging size={13} color="#FF7A18" /> Power
          </div>
          <div className="mono" style={{ fontSize: 20, fontWeight: 700, marginTop: 8 }}>
            {sys.battery_percent != null ? `${sys.battery_percent}%` : 'AC Power'}
          </div>
          <div style={{ fontSize: 12, color: '#9F9588', marginTop: 4 }}>
            {sys.battery_plugged ? 'Charging / AC Connected' : 'Running on Battery'}
          </div>
        </div>

        <div className="glass-card" style={{ padding: 14 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Wifi size={13} color="#FFB830" /> Network I/O
          </div>
          <div className="mono" style={{ fontSize: 20, fontWeight: 700, marginTop: 8 }}>
            {sys.net_recv_mb ?? 0} MB rx
          </div>
          <div style={{ fontSize: 12, color: '#9F9588', marginTop: 4 }}>
            {sys.net_sent_mb ?? 0} MB tx · {sys.internet_connected ? 'Internet OK' : 'Offline'}
          </div>
        </div>

        <div className="glass-card" style={{ padding: 14 }}>
          <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Cpu size={13} color="#E82A38" /> GPU Telemetry
          </div>
          <div className="mono" style={{ fontSize: 20, fontWeight: 700, marginTop: 8 }}>
            {sys.gpu_percent != null ? `${sys.gpu_percent}%` : 'N/A'}
          </div>
          <div style={{ fontSize: 12, color: '#9F9588', marginTop: 4 }}>
            {sys.gpu_name || 'No dedicated NVIDIA GPU detected'}
          </div>
        </div>
      </div>
    </div>
  );
}
