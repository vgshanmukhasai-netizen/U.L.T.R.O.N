import React, { useState } from 'react';
import {
  Workflow,
  Terminal,
  Globe,
  Code2,
  FolderOpen,
  Volume2,
  VolumeX,
  Play,
  Camera,
  Lock,
  Power,
  RotateCcw,
  Minimize2,
  Sun,
  Wifi,
  Bluetooth,
  Monitor,
  Clipboard,
  AppWindow,
  Moon,
  RefreshCw,
} from 'lucide-react';

const QUICK_ACTIONS = [
  { label: 'Open VS Code', action: 'open_app', target: 'vscode', icon: Code2, risk: 'LOW' },
  { label: 'Open Chrome', action: 'open_app', target: 'chrome', icon: Globe, risk: 'LOW' },
  { label: 'Open Terminal', action: 'open_app', target: 'terminal', icon: Terminal, risk: 'LOW' },
  { label: 'Open Downloads', action: 'open_folder', target: 'downloads', icon: FolderOpen, risk: 'LOW' },
  { label: 'Running Apps', action: 'list_running_apps', target: '', icon: AppWindow, risk: 'LOW' },
  { label: 'Read Clipboard', action: 'read_clipboard', target: '', icon: Clipboard, risk: 'LOW' },
  { label: 'Brightness 50%', action: 'set_brightness', target: '50', icon: Sun, risk: 'LOW' },
  { label: 'Brightness 100%', action: 'set_brightness', target: '100', icon: Sun, risk: 'LOW' },
  { label: 'Wi-Fi Settings', action: 'open_setting', target: 'wifi', icon: Wifi, risk: 'LOW' },
  { label: 'Bluetooth Settings', action: 'open_setting', target: 'bluetooth', icon: Bluetooth, risk: 'LOW' },
  { label: 'Display Settings', action: 'open_setting', target: 'display', icon: Monitor, risk: 'LOW' },
  { label: 'Sound Settings', action: 'open_setting', target: 'sound', icon: Volume2, risk: 'LOW' },
  { label: 'Windows Update', action: 'open_setting', target: 'updates', icon: RefreshCw, risk: 'LOW' },
  { label: 'Volume Up', action: 'volume_up', target: '', icon: Volume2, risk: 'LOW' },
  { label: 'Mute / Unmute', action: 'volume_mute', target: '', icon: VolumeX, risk: 'LOW' },
  { label: 'Play / Pause Media', action: 'media_play_pause', target: '', icon: Play, risk: 'LOW' },
  { label: 'Take Screenshot', action: 'screenshot', target: '', icon: Camera, risk: 'LOW' },
  { label: 'Show Desktop', action: 'minimize_all', target: '', icon: Minimize2, risk: 'LOW' },
  { label: 'Lock Screen', action: 'lock_screen', target: '', icon: Lock, risk: 'MEDIUM' },
  { label: 'Sleep PC', action: 'sleep_pc', target: '', icon: Moon, risk: 'HIGH' },
  { label: 'Restart PC', action: 'restart_pc', target: '', icon: RotateCcw, risk: 'HIGH' },
  { label: 'Shutdown PC', action: 'shutdown_pc', target: '', icon: Power, risk: 'HIGH' },
];

export default function AutomationPage({ onExecuteAutomation }) {
  const [lastResult, setLastResult] = useState(null);
  const [busyKey, setBusyKey] = useState('');
  const [appQuery, setAppQuery] = useState('');
  const [psCommand, setPsCommand] = useState('');

  const runAction = async (item) => {
    const key = `${item.action}:${item.target}`;
    setBusyKey(key);
    try {
      const res = await onExecuteAutomation(item.action, item.target);
      setLastResult(res);
    } catch (err) {
      setLastResult({ success: false, message: err.message });
    } finally {
      setBusyKey('');
    }
  };

  const handleLaunchAnyApp = async (e) => {
    e.preventDefault();
    if (!appQuery.trim()) return;
    await runAction({ action: 'open_app', target: appQuery.trim() });
    setAppQuery('');
  };

  const handleRunPs = async (e) => {
    e.preventDefault();
    if (!psCommand.trim()) return;
    await runAction({ action: 'run_powershell', target: psCommand.trim() });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', minHeight: 0 }}>
      <div>
        <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
          <Workflow size={18} color="#FFB830" /> Windows Automation &amp; Full OS Control
        </h2>
        <div style={{ fontSize: 12, color: '#9F9588', marginTop: 3 }}>
          Launch any Windows app, inspect processes, toggle hardware settings, or run PowerShell under SecurityGate audit.
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
        <form onSubmit={handleLaunchAnyApp} className="glass-card" style={{ padding: 10, display: 'flex', gap: 8 }}>
          <input
            className="ultron-input"
            placeholder="Launch any Windows app (e.g. Spotify, OBS, Word)..."
            value={appQuery}
            onChange={(e) => setAppQuery(e.target.value)}
            style={{ flex: 1 }}
          />
          <button type="submit" className="btn btn-primary">Launch</button>
        </form>

        <form onSubmit={handleRunPs} className="glass-card" style={{ padding: 10, display: 'flex', gap: 8 }}>
          <input
            className="ultron-input"
            placeholder="Run PowerShell (e.g. ipconfig, Get-Process)..."
            value={psCommand}
            onChange={(e) => setPsCommand(e.target.value)}
            style={{ flex: 1 }}
          />
          <button type="submit" className="btn btn-primary">Run</button>
        </form>
      </div>

      {lastResult && (
        <div
          className={`pill-badge ${lastResult.success ? 'gold' : 'warn'}`}
          style={{ alignSelf: 'flex-start', padding: '6px 12px', whiteSpace: 'pre-wrap', maxWidth: '100%' }}
        >
          {lastResult.message}
        </div>
      )}

      <div
        className="scrollable"
        style={{
          flex: 1,
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(195px, 1fr))',
          gap: 12,
          alignContent: 'start',
        }}
      >
        {QUICK_ACTIONS.map((item) => {
          const Icon = item.icon;
          const isHigh = item.risk === 'HIGH';
          const key = `${item.action}:${item.target}`;
          return (
            <button
              key={key}
              onClick={() => runAction(item)}
              disabled={busyKey === key}
              className="glass-card-interactive"
              style={{
                padding: 15,
                textAlign: 'left',
                cursor: 'pointer',
                color: '#EDE7DC',
                display: 'flex',
                flexDirection: 'column',
                gap: 10,
                borderColor: isHigh ? 'rgba(200, 40, 50, 0.35)' : undefined,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <Icon size={18} color={isHigh ? '#E82A38' : '#FFB830'} />
                <span className={`pill-badge ${isHigh ? 'warn' : 'amber'}`} style={{ padding: '1px 7px', fontSize: 10 }}>
                  {item.risk}
                </span>
              </div>
              <div style={{ fontWeight: 600, fontSize: 13.5 }}>{item.label}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
