import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  apiDelete,
  apiGet,
  apiPost,
  buildWsUrl,
  DEFAULT_PERSONALITIES,
  SIMULATED_TELEMETRY_FALLBACK,
} from './api/client.js';
import TopBar from './components/TopBar.jsx';
import Sidebar from './components/Sidebar.jsx';
import ChatDock from './components/ChatDock.jsx';
import SystemPanel from './components/SystemPanel.jsx';
import VoiceOverlay from './components/VoiceOverlay.jsx';
import SecurityModal from './components/SecurityModal.jsx';
import PersonalityTransition from './components/PersonalityTransition.jsx';
import OverviewPage from './pages/OverviewPage.jsx';
import HistoryPage from './pages/HistoryPage.jsx';
import AgentsPage from './pages/AgentsPage.jsx';
import MemoryPage from './pages/MemoryPage.jsx';
import VisionPage from './pages/VisionPage.jsx';
import AutomationPage from './pages/AutomationPage.jsx';
import CodingPage from './pages/CodingPage.jsx';
import HoloLabPage from './pages/HoloLabPage.jsx';
import RnDPage from './pages/RnDPage.jsx';
import TasksPage from './pages/TasksPage.jsx';
import SystemMonitorPage from './pages/SystemMonitorPage.jsx';
import SettingsPage from './pages/SettingsPage.jsx';

export default function App() {
  const [activePage, setActivePage] = useState('overview');
  const [sidebarExpanded, setSidebarExpanded] = useState(false);
  const [rightTab, setRightTab] = useState('chat');
  const [backendLive, setBackendLive] = useState(false);
  const [telemetry, setTelemetry] = useState(SIMULATED_TELEMETRY_FALLBACK);
  const [cpuHistory, setCpuHistory] = useState([22, 24, 21, 26, 25]);
  const [ramHistory, setRamHistory] = useState([54, 56, 57, 58, 58]);
  const [memory, setMemory] = useState({
    profile: { operator_name: 'Shannu', role: 'System Administrator', facts: [] },
    status: { backend: 'local_json', connected: false },
  });
  const [agents, setAgents] = useState([]);
  const [history, setHistory] = useState([]);
  const [messages, setMessages] = useState([
    {
      id: 'boot-msg',
      role: 'assistant',
      content: 'Online, Shannu. All systems operational. How may I assist you?',
      badge: 'ULTRON PRIME',
    },
  ]);

  const [personalities, setPersonalities] = useState(DEFAULT_PERSONALITIES);
  const [personality, setPersonality] = useState(DEFAULT_PERSONALITIES[0]);
  const [transitionKey, setTransitionKey] = useState(1);
  const [morphVisible, setMorphVisible] = useState(true);

  const [voiceModeOpen, setVoiceModeOpen] = useState(false);
  const [voiceState, setVoiceState] = useState('idle');
  const voiceLevelRef = useRef(0);
  const [recognizedText, setRecognizedText] = useState('');
  const [micMuted, setMicMuted] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [securityRequest, setSecurityRequest] = useState(null);
  const [holoCommand, setHoloCommand] = useState(null);

  const wsRef = useRef(null);
  const morphTimerRef = useRef(null);

  const triggerPersonalityMorph = useCallback((nextPersonality) => {
    if (!nextPersonality) return;
    setPersonality(nextPersonality);
    setTransitionKey((k) => k + 1);
    setMorphVisible(true);
    if (morphTimerRef.current) clearTimeout(morphTimerRef.current);
    morphTimerRef.current = setTimeout(() => setMorphVisible(false), 1150);
  }, []);

  useEffect(() => {
    morphTimerRef.current = setTimeout(() => setMorphVisible(false), 1100);
    return () => {
      if (morphTimerRef.current) clearTimeout(morphTimerRef.current);
    };
  }, []);

  const pushTelemetrySample = useCallback((data) => {
    setTelemetry(data);
    if (data?.personality) {
      setPersonality((prev) => (prev?.id === data.personality.id ? prev : data.personality));
    }
    if (Array.isArray(data?.personalities) && data.personalities.length) {
      setPersonalities(data.personalities);
    }
    if (data?.system) {
      setCpuHistory((prev) => [...prev.slice(-19), Math.round(data.system.cpu_percent || 0)]);
      setRamHistory((prev) => [...prev.slice(-19), Math.round(data.system.ram_percent || 0)]);
    }
  }, []);

  const refreshInitial = useCallback(async () => {
    try {
      const [statusData, memData, agentsData, histData] = await Promise.all([
        apiGet('/api/status'),
        apiGet('/api/memory'),
        apiGet('/api/agents'),
        apiGet('/api/history?limit=40'),
      ]);
      setBackendLive(true);
      pushTelemetrySample(statusData);
      setMemory(memData);
      setAgents(agentsData.agents || []);
      setHistory(histData.messages || []);
      if (statusData.greeting) {
        setMessages([
          {
            id: 'greeting-live',
            role: 'assistant',
            content: statusData.greeting,
            badge: statusData.personality?.name || 'SYSTEM ONLINE',
          },
        ]);
      }
    } catch {
      setBackendLive(false);
    }
  }, [pushTelemetrySample]);

  useEffect(() => {
    refreshInitial();
  }, [refreshInitial]);

  useEffect(() => {
    let closed = false;
    let reconnectTimer = null;

    const connectWs = () => {
      try {
        const ws = new WebSocket(buildWsUrl());
        wsRef.current = ws;

        ws.onopen = () => setBackendLive(true);
        ws.onmessage = (ev) => {
          const payload = JSON.parse(ev.data);
          if (payload.type === 'telemetry' && payload.data) {
            pushTelemetrySample(payload.data);
          } else if (payload.type === 'personality_change' && payload.personality) {
            triggerPersonalityMorph(payload.personality);
          } else if (payload.type === 'voice_state') {
            setVoiceState(payload.state || 'idle');
          } else if (payload.type === 'voice_level') {
            const nextLvl = Number(payload.level || 0);
            voiceLevelRef.current = voiceLevelRef.current * 0.65 + nextLvl * 0.35;
          } else if (payload.type === 'transcript') {
            setRecognizedText(payload.text || '');
          } else if (payload.type === 'user_message' && payload.message) {
            setMessages((prev) => (prev.some((m) => m.id === payload.message.id) ? prev : [...prev, payload.message]));
          } else if (payload.type === 'assistant_message' && payload.message) {
            setMessages((prev) => (prev.some((m) => m.id === payload.message.id) ? prev : [...prev, payload.message]));
            apiGet('/api/history?limit=40').then((d) => setHistory(d.messages || [])).catch(() => {});
          } else if (payload.type === 'memory_update' && payload.memory) {
            setMemory(payload.memory);
          } else if (payload.type === 'security_request' && payload.data) {
            setSecurityRequest(payload.data);
          } else if (payload.type === 'holo_control' && payload.data) {
            setHoloCommand({ ...payload.data, ts: Date.now() });
            setActivePage('holo');
          } else if (payload.type === 'activity' && payload.activity) {
            setTelemetry((prev) => ({
              ...prev,
              activities: [payload.activity, ...(prev.activities || [])].slice(0, 12),
            }));
          }
        };
        ws.onclose = () => {
          if (!closed) {
            reconnectTimer = setTimeout(connectWs, 2500);
          }
        };
      } catch {
        if (!closed) {
          reconnectTimer = setTimeout(connectWs, 2500);
        }
      }
    };

    connectWs();
    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
  }, [pushTelemetrySample, triggerPersonalityMorph]);

  const handleSelectPersonality = async (personalityId) => {
    const localFound = personalities.find((p) => p.id === personalityId);
    if (!backendLive) {
      if (localFound) triggerPersonalityMorph(localFound);
      return;
    }
    const res = await apiPost('/api/personality', { personality_id: personalityId });
    if (res?.personality) {
      triggerPersonalityMorph(res.personality);
    }
  };

  const handleSelectNav = async (id) => {
    if (id === 'new_chat') {
      if (backendLive) {
        await apiPost('/api/history/clear').catch(() => {});
      }
      setMessages([
        {
          id: `fresh-${Date.now()}`,
          role: 'assistant',
          content: 'New conversation initialized, Shannu. Awaiting your instructions.',
          badge: personality?.short_label || 'READY',
        },
      ]);
      setActivePage('overview');
      setRightTab('chat');
      return;
    }
    setActivePage(id);
  };

  const handleSend = async (text, attachment = null, agentId = null) => {
    if (!backendLive) {
      const localUser = { id: `u-${Date.now()}`, role: 'user', content: text };
      const localBot = {
        id: `a-${Date.now() + 1}`,
        role: 'assistant',
        content: 'Preview Mode: FastAPI backend is not connected on this host. Run ULTRON via start_ultron.bat or launch_ultron.vbs for live AI, voice, MongoDB, and OS control.',
        badge: 'SIMULATED PREVIEW',
      };
      setMessages((prev) => [...prev, localUser, localBot]);
      return;
    }
    await apiPost('/api/chat', {
      message: text,
      attachment_name: attachment?.name || null,
      attachment_text: attachment?.text || null,
      agent: agentId,
      source: 'ui',
    });
  };

  const handleMicClick = async () => {
    if (micMuted) return;
    if (!backendLive) {
      setVoiceModeOpen(true);
      return;
    }
    await apiPost('/api/voice/listen');
  };

  const handleToggleWake = async (enabled) => {
    if (!backendLive) return;
    await apiPost('/api/voice/wake', { enabled });
    const data = await apiGet('/api/telemetry');
    pushTelemetrySample(data);
  };

  const handleToggleTts = async (enabled) => {
    if (!backendLive) return;
    await apiPost('/api/voice/tts', { enabled });
    const data = await apiGet('/api/telemetry');
    pushTelemetrySample(data);
  };

  const handleTogglePin = async () => {
    if (!backendLive) {
      setPinned((p) => !p);
      return;
    }
    const res = await apiPost('/api/window/pin');
    if (res?.result !== undefined) {
      setPinned(Boolean(res.result));
    } else {
      setPinned((p) => !p);
    }
  };

  const handleWindowAction = async (action) => {
    if (!backendLive) return;
    await apiPost(`/api/window/${action}`).catch(() => {});
  };

  const handleToggleAgent = async (agentId) => {
    if (!backendLive) return;
    await apiPost(`/api/agents/${agentId}/toggle`);
    const data = await apiGet('/api/agents');
    setAgents(data.agents || []);
  };

  const handleRunAgent = async (agentId, task) => {
    setRightTab('chat');
    await handleSend(task, null, agentId);
    if (backendLive) {
      const data = await apiGet('/api/agents');
      setAgents(data.agents || []);
    }
  };

  const handleSecurityDecision = async (requestId, approved) => {
    setSecurityRequest(null);
    await apiPost(`/api/security/${requestId}/decision`, { approved }).catch(() => {});
  };

  const lastAssistantMsg = [...messages].reverse().find((m) => m.role === 'assistant')?.content || '';
  const sys = telemetry?.system || {};

  return (
    <div className="ultron-shell" data-personality={personality?.id || 'sovereign'}>
      <TopBar
        backendLive={backendLive}
        activeModel={telemetry?.active_model}
        warmupState={telemetry?.warmup_state}
        personality={personality}
        voiceState={voiceState}
        wakeEnabled={Boolean(telemetry?.voice?.wake_enabled)}
        ttsEnabled={Boolean(telemetry?.voice?.tts_enabled)}
        pinned={pinned}
        onTogglePin={handleTogglePin}
        onToggleWake={handleToggleWake}
        onToggleTts={handleToggleTts}
        onWindowAction={handleWindowAction}
      />

      <main className={`main-layout ${sidebarExpanded ? 'sidebar-expanded' : ''} ${activePage === 'overview' ? 'overview-centered' : ''}`}>
        <Sidebar
          activePage={activePage}
          expanded={sidebarExpanded}
          onToggleExpand={() => setSidebarExpanded((v) => !v)}
          onSelect={handleSelectNav}
          memoryBackend={memory?.status?.backend}
        />

        <section className="center-stage">
          <AnimatePresence mode="wait">
            <motion.div
              key={activePage}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.18 }}
              style={{ height: '100%', minHeight: 0 }}
            >
              {activePage === 'overview' && (
                <OverviewPage
                  operatorName={memory?.profile?.operator_name || 'Shannu'}
                  personality={personality}
                  personalities={personalities}
                  transitionKey={transitionKey}
                  onSelectPersonality={handleSelectPersonality}
                  voiceState={voiceState}
                  voiceLevelRef={voiceLevelRef}
                  onMicClick={handleMicClick}
                  onOpenVoiceMode={() => setVoiceModeOpen(true)}
                />
              )}
              {activePage === 'history' && (
                <HistoryPage
                  history={history}
                  onNewConversation={() => handleSelectNav('new_chat')}
                  onResumeOverview={() => setActivePage('overview')}
                />
              )}
              {activePage === 'agents' && (
                <AgentsPage
                  agents={agents}
                  onToggleAgent={handleToggleAgent}
                  onRunAgent={handleRunAgent}
                />
              )}
              {activePage === 'holo' && <HoloLabPage holoCommand={holoCommand} />}
              {activePage === 'rnd' && <RnDPage />}
              {activePage === 'tasks' && <TasksPage />}
              {activePage === 'memory' && (
                <MemoryPage
                  memory={memory}
                  onSetName={async (name) => setMemory(await apiPost('/api/memory/name', { name }))}
                  onAddFact={async (fact) => setMemory(await apiPost('/api/memory/fact', { fact }))}
                  onDeleteFact={async (kw) => setMemory(await apiDelete(`/api/memory/fact?keyword=${encodeURIComponent(kw)}`))}
                />
              )}
              {activePage === 'vision' && (
                <VisionPage
                  onExecuteAutomation={(action, target) => apiPost('/api/automation/execute', { action, target })}
                  onSendChat={(text) => {
                    setRightTab('chat');
                    handleSend(text, null, 'vision');
                  }}
                />
              )}
              {activePage === 'automation' && (
                <AutomationPage
                  onExecuteAutomation={(action, target) => apiPost('/api/automation/execute', { action, target })}
                />
              )}
              {activePage === 'coding' && (
                <CodingPage
                  messages={messages}
                  onSendCodingTask={(task) => handleSend(task, null, 'coding')}
                />
              )}
              {activePage === 'monitor' && (
                <SystemMonitorPage
                  telemetry={telemetry}
                  cpuHistory={cpuHistory}
                  ramHistory={ramHistory}
                  backendLive={backendLive}
                />
              )}
              {activePage === 'settings' && (
                <SettingsPage
                  telemetry={telemetry}
                  onSaveSettings={async (payload) => pushTelemetrySample(await apiPost('/api/settings', payload))}
                />
              )}
            </motion.div>
          </AnimatePresence>
        </section>

        <aside className={`right-panel ${rightTab === 'chat' ? 'chat-compact' : ''}`}>
          <div className="side-tabs">
            <div style={{ display: 'flex', gap: 4 }}>
              <button
                className={`side-tab-btn ${rightTab === 'chat' ? 'active' : ''}`}
                onClick={() => setRightTab('chat')}
              >
                CHAT
              </button>
              <button
                className={`side-tab-btn ${rightTab === 'system' ? 'active' : ''}`}
                onClick={() => setRightTab('system')}
              >
                SYSTEM
              </button>
            </div>
            <span className="pill-badge mono" style={{ fontSize: 9.5, padding: '2px 6px', whiteSpace: 'nowrap' }}>
              CPU {Math.round(sys.cpu_percent || 0)}% · RAM {Math.round(sys.ram_percent || 0)}%
            </span>
          </div>

          {rightTab === 'chat' ? (
            <ChatDock
              messages={messages}
              operatorName={memory?.profile?.operator_name || 'Shannu'}
              voiceState={voiceState}
              onSend={handleSend}
              onMicClick={handleMicClick}
              onOpenVoiceMode={() => setVoiceModeOpen(true)}
            />
          ) : (
            <SystemPanel
              telemetry={telemetry}
              cpuHistory={cpuHistory}
              ramHistory={ramHistory}
              backendLive={backendLive}
            />
          )}
        </aside>
      </main>

      <PersonalityTransition personality={personality} visible={morphVisible} />

      <AnimatePresence>
        {voiceModeOpen && (
          <VoiceOverlay
            voiceState={voiceState}
            voiceLevelRef={voiceLevelRef}
            personality={personality}
            transitionKey={transitionKey}
            recognizedText={recognizedText}
            lastResponse={lastAssistantMsg}
            micMuted={micMuted}
            wakeEnabled={Boolean(telemetry?.voice?.wake_enabled)}
            onToggleMute={() => setMicMuted((m) => !m)}
            onListenNow={handleMicClick}
            onToggleWake={handleToggleWake}
            onClose={() => setVoiceModeOpen(false)}
          />
        )}
      </AnimatePresence>

      <SecurityModal request={securityRequest} onDecision={handleSecurityDecision} />
    </div>
  );
}
