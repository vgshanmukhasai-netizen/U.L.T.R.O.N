import React from 'react';
import {
  LayoutDashboard,
  MessageSquarePlus,
  History,
  Bot,
  BrainCircuit,
  Eye,
  Workflow,
  Code2,
  Activity,
  Settings,
  ShieldCheck,
  ChevronRight,
  ChevronLeft,
  Box,
  FlaskConical,
  CalendarClock,
  Network,
  GraduationCap,
  Radar,
  Radio,
  PhoneCall,
  Monitor,
  UserCheck,
  BookmarkCheck,
  Sparkles,
  Layers,
  Cloud,
  PhoneIncoming,
  Zap,
} from 'lucide-react';

export const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'mind', label: 'ULTRON Mind', icon: Sparkles },
  { id: 'polyglot', label: 'Polyglot Stack', icon: Layers },
  { id: 'shield', label: 'ULTRON SHIELD', icon: ShieldCheck },
  { id: 'cloud', label: 'Cloud Core', icon: Cloud },
  { id: 'guardian', label: 'Call Guardian', icon: PhoneIncoming },
  { id: 'selfheal', label: 'Reflex & Self-Heal', icon: Zap },
  { id: 'portfolio', label: 'Portfolio', icon: UserCheck },
  { id: 'neural', label: 'Neural Schema', icon: Network },
  { id: 'tutor', label: 'Tutor Studio', icon: GraduationCap },
  { id: 'notes', label: 'Notes & Clipper', icon: BookmarkCheck },
  { id: 'tracker', label: 'Device Tracker', icon: Radar },
  { id: 'comms', label: 'Calls & WhatsApp', icon: PhoneCall },
  { id: 'continuity', label: 'Continuity & Missions', icon: Radio },
  { id: 'remotedesk', label: 'AnyDesk Remote', icon: Monitor },
  { id: 'new_chat', label: 'New Conversation', icon: MessageSquarePlus },
  { id: 'history', label: 'History', icon: History },
  { id: 'agents', label: 'AI Agents', icon: Bot },
  { id: 'holo', label: 'Hologram Lab', icon: Box },
  { id: 'rnd', label: 'R&D Lab', icon: FlaskConical },
  { id: 'tasks', label: 'Tasks & Nodes', icon: CalendarClock },
  { id: 'memory', label: 'Memory', icon: BrainCircuit },
  { id: 'vision', label: 'Vision', icon: Eye },
  { id: 'automation', label: 'Automation', icon: Workflow },
  { id: 'coding', label: 'Dev Studio & Ollama', icon: Code2 },
  { id: 'monitor', label: 'Monitor', icon: Activity },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({
  activePage,
  expanded,
  onToggleExpand,
  onSelect,
  memoryBackend,
}) {
  return (
    <aside className={`sidebar ${expanded ? 'expanded' : ''}`}>
      <button
        className="icon-btn"
        style={{ width: expanded ? '100%' : 34, height: 30, marginBottom: 8, justifyContent: expanded ? 'space-between' : 'center', padding: expanded ? '0 10px' : 0 }}
        onClick={onToggleExpand}
        title={expanded ? 'Minimize Sidebar' : 'Expand Sidebar'}
      >
        {expanded && <span className="section-label">Navigation</span>}
        {expanded ? <ChevronLeft size={14} /> : <ChevronRight size={14} />}
      </button>

      <nav className="nav-scroll">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activePage === item.id;
          return (
            <button
              key={item.id}
              className={`nav-item ${isActive ? 'active' : ''}`}
              onClick={() => onSelect(item.id)}
              title={item.label}
            >
              <Icon size={16} strokeWidth={1.85} style={{ flexShrink: 0 }} />
              {expanded && <span>{item.label}</span>}
            </button>
          );
        })}
      </nav>

      {expanded ? (
        <div
          style={{
            marginTop: 8,
            padding: '8px 10px',
            borderRadius: 9,
            background: 'rgba(6, 6, 9, 0.55)',
            border: '1px solid rgba(255, 168, 56, 0.10)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, fontWeight: 600 }}>
            <ShieldCheck size={13} color="#C82832" />
            <span>SecurityGate</span>
          </div>
          <div style={{ fontSize: 10, color: '#988F82', marginTop: 3 }}>
            Store: <span className="mono" style={{ color: '#FFA62B' }}>{(memoryBackend || 'local').toUpperCase()}</span>
          </div>
        </div>
      ) : (
        <div
          title={`SecurityGate Active · Store: ${(memoryBackend || 'local').toUpperCase()}`}
          style={{ marginTop: 6, padding: 6 }}
        >
          <ShieldCheck size={14} color="#C82832" />
        </div>
      )}
    </aside>
  );
}
