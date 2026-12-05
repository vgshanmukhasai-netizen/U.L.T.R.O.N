import React, { useEffect, useState } from 'react';
import { CalendarClock, FileText, Plus, Trash2, Server, Activity } from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api/client.js';

export default function TasksPage() {
  const [tasks, setTasks] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [nodes, setNodes] = useState([]);
  const [report, setReport] = useState('');

  const [title, setTitle] = useState('');
  const [delay, setDelay] = useState('15');
  const [command, setCommand] = useState('');

  const [nodeName, setNodeName] = useState('');
  const [nodeHost, setNodeHost] = useState('');
  const [nodeCmd, setNodeCmd] = useState('');
  const [nodeStatus, setNodeStatus] = useState('');

  const refresh = async () => {
    try {
      const [tData, nData] = await Promise.all([apiGet('/api/tasks'), apiGet('/api/nodes')]);
      setTasks(tData.tasks || []);
      setJobs(tData.jobs || []);
      setAlerts(tData.alerts || []);
      setNodes(nData.nodes || []);
    } catch {
      // ignore in preview mode
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const handleAddTask = async (e) => {
    e.preventDefault();
    if (!title.trim()) return;
    await apiPost('/api/tasks', {
      title: title.trim(),
      delay_minutes: Number(delay) || 10,
      command: command.trim(),
    });
    setTitle('');
    setCommand('');
    await refresh();
  };

  const handleDeleteTask = async (id) => {
    await apiDelete(`/api/tasks/${id}`);
    await refresh();
  };

  const handleDailyReport = async () => {
    const res = await apiGet('/api/tasks/report');
    setReport(res.report || '');
  };

  const handleAddNode = async (e) => {
    e.preventDefault();
    if (!nodeName.trim() || !nodeHost.trim()) return;
    await apiPost('/api/nodes', { name: nodeName.trim(), host: nodeHost.trim(), port: 8765, protocol: 'ultron_http' });
    setNodeName('');
    setNodeHost('');
    await refresh();
  };

  const handlePingNode = async (name) => {
    const res = await apiPost(`/api/nodes/${encodeURIComponent(name)}/ping`);
    setNodeStatus(res.online ? `${name} is ONLINE` : `${name} offline: ${res.error || 'unreachable'}`);
  };

  const handleExecNode = async (name) => {
    if (!nodeCmd.trim()) return;
    const res = await apiPost(`/api/nodes/${encodeURIComponent(name)}/execute`, { command: nodeCmd.trim(), action: 'run_powershell' });
    setNodeStatus(`${name}: ${res.message}`);
  };

  return (
    <div className="scrollable" style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%', minHeight: 0, paddingRight: 4 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
            <CalendarClock size={18} color="#FFB830" /> Autonomous Tasks, Watchdog &amp; Remote Systems
          </h2>
          <div style={{ fontSize: 12, color: '#988F82', marginTop: 2 }}>
            Schedule reminders &amp; automated workflows, generate daily briefings, and control networked computers.
          </div>
        </div>
        <button className="btn btn-primary" onClick={handleDailyReport}>
          <FileText size={14} /> Generate Daily Report
        </button>
      </div>

      {report && (
        <div className="glass-card mono" style={{ padding: 12, fontSize: 11.5, lineHeight: 1.55, whiteSpace: 'pre-wrap', color: '#FFCA64' }}>
          {report}
        </div>
      )}

      {alerts.length > 0 && (
        <div className="glass-card" style={{ padding: 12, borderColor: 'rgba(200, 40, 50, 0.45)' }}>
          <div className="section-label" style={{ color: '#E82A38', display: 'flex', alignItems: 'center', gap: 6 }}>
            <Activity size={13} /> Watchdog Alerts
          </div>
          {alerts.map((a, i) => (
            <div key={i} style={{ fontSize: 12, marginTop: 5 }}>
              <strong>{a.summary}</strong> — {a.suggestion}
            </div>
          ))}
        </div>
      )}

      <form onSubmit={handleAddTask} className="glass-card" style={{ padding: 12, display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        <input className="ultron-input" style={{ flex: 2, minWidth: 160 }} placeholder="Reminder or scheduled task title..." value={title} onChange={(e) => setTitle(e.target.value)} />
        <input className="ultron-input" style={{ width: 95 }} type="number" min="0" placeholder="Mins" value={delay} onChange={(e) => setDelay(e.target.value)} />
        <input className="ultron-input" style={{ flex: 2, minWidth: 160 }} placeholder="Optional ULTRON command (e.g. open vscode)..." value={command} onChange={(e) => setCommand(e.target.value)} />
        <button type="submit" className="btn btn-primary"><Plus size={14} /> Schedule</button>
      </form>

      <div className="glass-card" style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 7 }}>
        <div className="section-label">Scheduled Tasks ({tasks.length}) · Background Jobs ({jobs.length})</div>
        {tasks.length === 0 ? (
          <div style={{ fontSize: 12, color: '#988F82' }}>No tasks scheduled yet.</div>
        ) : (
          tasks.map((t) => (
            <div key={t.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 10px', borderRadius: 8, background: 'rgba(6,6,10,0.55)' }}>
              <div>
                <div style={{ fontSize: 12.5, fontWeight: 600 }}>{t.title}</div>
                <div className="mono" style={{ fontSize: 10.5, color: '#988F82' }}>
                  {t.completed ? 'COMPLETED' : `DUE ${new Date(t.run_at).toLocaleTimeString()}`} {t.command ? `· ${t.command}` : ''}
                </div>
              </div>
              <button className="icon-btn" onClick={() => handleDeleteTask(t.id)} title="Remove"><Trash2 size={13} color="#C82832" /></button>
            </div>
          ))
        )}
      </div>

      <div className="glass-card" style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div className="section-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <Server size={13} color="#FFB830" /> Multi-System Remote Nodes ({nodes.length})
        </div>
        <form onSubmit={handleAddNode} style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <input className="ultron-input" style={{ flex: 1 }} placeholder="System Name (e.g. Lab-PC)" value={nodeName} onChange={(e) => setNodeName(e.target.value)} />
          <input className="ultron-input" style={{ flex: 1 }} placeholder="IP / Hostname (e.g. 192.168.1.40)" value={nodeHost} onChange={(e) => setNodeHost(e.target.value)} />
          <button type="submit" className="btn btn-primary">Register Node</button>
        </form>
        <input className="ultron-input" placeholder="Remote PowerShell command for selected node..." value={nodeCmd} onChange={(e) => setNodeCmd(e.target.value)} />
        {nodeStatus && <div className="pill-badge gold" style={{ alignSelf: 'flex-start' }}>{nodeStatus}</div>}
        {nodes.map((n) => (
          <div key={n.name} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 10px', borderRadius: 8, background: 'rgba(6,6,10,0.55)' }}>
            <div>
              <strong>{n.name}</strong> <span className="mono" style={{ fontSize: 11, color: '#988F82' }}>{n.host}:{n.port}</span>
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
              <button className="btn" style={{ fontSize: 11 }} onClick={() => handlePingNode(n.name)}>Ping</button>
              <button className="btn btn-primary" style={{ fontSize: 11 }} onClick={() => handleExecNode(n.name)}>Run</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
