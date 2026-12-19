import React, { useEffect, useState } from 'react';
import {
  Bot,
  Check,
  ChevronDown,
  Code2,
  Download,
  FileCode2,
  FolderOpen,
  FolderPlus,
  Play,
  Plus,
  RefreshCw,
  Rocket,
  Save,
  Sparkles,
  Square,
  Terminal,
  Trash2,
} from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api/client.js';

export default function CodingPage({ backendLive, devStudioEvent, messages, onSendCodingTask }) {
  const [studio, setStudio] = useState(null);
  const [activeWorkspace, setActiveWorkspace] = useState('');
  const [tree, setTree] = useState([]);
  const [centerTab, setCenterTab] = useState('builder'); // 'builder' | 'editor' | 'terminal'
  const [selectedFile, setSelectedFile] = useState('');
  const [fileContent, setFileContent] = useState('');
  const [fileDirty, setFileDirty] = useState(false);

  const [showNewProject, setShowNewProject] = useState(false);
  const [newProjectName, setNewProjectName] = useState('');
  const [newProjectTemplate, setNewProjectTemplate] = useState('python-fastapi');
  const [customPathInput, setCustomPathInput] = useState('');
  const [newFilePath, setNewFilePath] = useState('');

  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const [pullModelInput, setPullModelInput] = useState('qwen2.5-coder:7b');
  const [ollamaOverrideModel, setOllamaOverrideModel] = useState('');

  const [promptInput, setPromptInput] = useState('');
  const [activeTask, setActiveTask] = useState(null);
  const [qaHistory, setQaHistory] = useState([]);
  const [terminalCmd, setTerminalCmd] = useState('');
  const [terminalLogs, setTerminalLogs] = useState([]);
  const [notice, setNotice] = useState('');

  const loadState = async () => {
    if (!backendLive) return;
    try {
      const data = await apiGet('/api/devstudio/state');
      setStudio(data);
      setActiveWorkspace(data.active_workspace || '');
      setTree(data.tree || []);
      if (!activeTask && Array.isArray(data.tasks) && data.tasks.length > 0) {
        setActiveTask(data.tasks[0]);
      }
    } catch {
      // keep previous snapshot
    }
  };

  useEffect(() => {
    loadState();
  }, [backendLive]);

  useEffect(() => {
    if (!devStudioEvent) return;
    if (devStudioEvent.type === 'devstudio_file_change') {
      loadState();
      if (selectedFile && devStudioEvent.path === selectedFile && devStudioEvent.action === 'write') {
        openFile(selectedFile);
      }
    } else if (devStudioEvent.type === 'devstudio_launch') {
      loadState();
    } else if (devStudioEvent.type === 'devstudio_terminal') {
      setTerminalLogs((prev) => [devStudioEvent, ...prev].slice(0, 20));
    } else if (devStudioEvent.type === 'devstudio_event') {
      if (devStudioEvent.kind === 'build_step') {
        setActiveTask((prev) => {
          if (!prev || prev.id !== devStudioEvent.task_id) {
            return {
              id: devStudioEvent.task_id,
              goal: prev?.goal || 'Autonomous Build',
              status: devStudioEvent.status || 'running',
              steps: [devStudioEvent.step],
              summary: '',
            };
          }
          return {
            ...prev,
            status: devStudioEvent.status || prev.status,
            steps: [...(prev.steps || []), devStudioEvent.step],
          };
        });
      } else if (devStudioEvent.kind === 'build_done') {
        setActiveTask((prev) =>
          prev && prev.id === devStudioEvent.task_id
            ? {
                ...prev,
                status: devStudioEvent.status,
                summary: devStudioEvent.summary || '',
                error: devStudioEvent.error || '',
              }
            : prev
        );
        loadState();
      } else if (devStudioEvent.message) {
        setNotice(devStudioEvent.message);
        if (devStudioEvent.kind === 'ollama_pull_done' || devStudioEvent.kind === 'model_changed') {
          loadState();
        }
      }
    }
  }, [devStudioEvent]);

  const openFile = async (relPath) => {
    if (!relPath) return;
    try {
      const res = await apiGet(`/api/devstudio/file?path=${encodeURIComponent(relPath)}&workspace=${encodeURIComponent(activeWorkspace)}`);
      if (res?.ok) {
        setSelectedFile(res.path);
        setFileContent(res.content || '');
        setFileDirty(false);
        setCenterTab('editor');
      } else {
        setNotice(res?.error || 'Could not read file.');
      }
    } catch (err) {
      setNotice(`Read failed: ${err.message}`);
    }
  };

  const handleSaveFile = async () => {
    if (!selectedFile) return;
    try {
      const res = await apiPost('/api/devstudio/file', {
        path: selectedFile,
        content: fileContent,
        workspace: activeWorkspace,
      });
      if (res?.ok) {
        setFileDirty(false);
        setNotice(`Saved ${res.path} (${res.bytes} bytes).`);
      } else {
        setNotice(res?.error || 'Save failed.');
      }
    } catch (err) {
      setNotice(`Save failed: ${err.message}`);
    }
  };

  const handleCreateFile = async () => {
    const clean = newFilePath.trim();
    if (!clean) return;
    try {
      const res = await apiPost('/api/devstudio/file', {
        path: clean,
        content: '',
        workspace: activeWorkspace,
      });
      if (res?.ok) {
        setNewFilePath('');
        await loadState();
        await openFile(res.path);
      } else {
        setNotice(res?.error || 'Could not create file.');
      }
    } catch (err) {
      setNotice(`Create file failed: ${err.message}`);
    }
  };

  const handleDeleteFile = async () => {
    if (!selectedFile) return;
    try {
      const res = await apiDelete(`/api/devstudio/file?path=${encodeURIComponent(selectedFile)}&workspace=${encodeURIComponent(activeWorkspace)}`);
      if (res?.ok) {
        setNotice(`Deleted ${selectedFile}.`);
        setSelectedFile('');
        setFileContent('');
        setFileDirty(false);
        await loadState();
      }
    } catch (err) {
      setNotice(`Delete failed: ${err.message}`);
    }
  };

  const handleCreateWorkspace = async (e) => {
    e.preventDefault();
    if (!newProjectName.trim() && !customPathInput.trim()) return;
    try {
      const res = await apiPost('/api/devstudio/workspace/create', {
        name: newProjectName.trim() || 'new-project',
        template: newProjectTemplate,
        custom_path: customPathInput.trim(),
      });
      if (res?.ok) {
        setNewProjectName('');
        setCustomPathInput('');
        setShowNewProject(false);
        setNotice(`Opened new project folder: ${res.workspace}`);
        await loadState();
      } else {
        setNotice(res?.error || 'Could not create project.');
      }
    } catch (err) {
      setNotice(`Project creation failed: ${err.message}`);
    }
  };

  const handleSelectWorkspace = async (path) => {
    if (!path) return;
    try {
      const res = await apiPost('/api/devstudio/workspace/select', { path });
      if (res?.ok) {
        setSelectedFile('');
        setFileContent('');
        setNotice(`Switched workspace to ${res.workspace}`);
        await loadState();
      } else {
        setNotice(res?.error || 'Could not switch workspace.');
      }
    } catch (err) {
      setNotice(`Switch failed: ${err.message}`);
    }
  };

  const handleSelectModel = async (provider, modelId, effortVal) => {
    try {
      const res = await apiPost('/api/devstudio/model', {
        provider,
        model_id: modelId,
        effort: effortVal || studio?.models?.effort || 'high',
      });
      if (res?.ok) {
        setStudio((prev) => (prev ? { ...prev, models: res } : prev));
        setNotice(`Active AI model: ${modelId} (${(effortVal || res.effort || 'high').toUpperCase()})`);
        setModelMenuOpen(false);
      }
    } catch (err) {
      setNotice(`Model switch failed: ${err.message}`);
    }
  };

  const handleStartBuild = async () => {
    const goal = promptInput.trim();
    if (!goal) return;
    if (!backendLive) {
      onSendCodingTask?.(goal);
      setPromptInput('');
      return;
    }
    try {
      const res = await apiPost('/api/devstudio/build/start', {
        goal,
        workspace: activeWorkspace,
        effort: studio?.models?.effort || 'high',
        max_steps: 8,
      });
      if (res?.ok && res?.task) {
        setActiveTask(res.task);
        setPromptInput('');
        setCenterTab('builder');
        setNotice(`Autonomous builder started inside ${activeWorkspace}`);
      } else {
        setNotice(res?.error || 'Could not start autonomous build.');
      }
    } catch (err) {
      setNotice(`Build failed to start: ${err.message}`);
    }
  };

  const handleStopBuild = async () => {
    if (!activeTask?.id) return;
    await apiPost(`/api/devstudio/build/stop?task_id=${encodeURIComponent(activeTask.id)}`, {}).catch(() => null);
    setNotice('Stop requested for autonomous build.');
  };

  const handleAskAi = async () => {
    const q = promptInput.trim();
    if (!q) return;
    if (!backendLive) {
      onSendCodingTask?.(q);
      setPromptInput('');
      return;
    }
    setNotice('Thinking with workspace context...');
    try {
      const res = await apiPost('/api/devstudio/ask', {
        question: q,
        workspace: activeWorkspace,
        active_file: selectedFile || null,
        effort: studio?.models?.effort || 'high',
      });
      if (res?.ok) {
        setQaHistory((prev) => [{ id: Date.now(), question: q, ...res }, ...prev].slice(0, 12));
        setPromptInput('');
        setCenterTab('builder');
        setNotice(`Answered by ${res.model} (${res.provider}).`);
      } else {
        setNotice(res?.error || 'AI query failed.');
      }
    } catch (err) {
      setNotice(`Ask AI failed: ${err.message}`);
    }
  };

  const handleRunTerminal = async (e) => {
    e.preventDefault();
    const cmd = terminalCmd.trim();
    if (!cmd) return;
    try {
      const res = await apiPost('/api/devstudio/terminal', {
        command: cmd,
        workspace: activeWorkspace,
      });
      setTerminalLogs((prev) => [res, ...prev].slice(0, 20));
      setTerminalCmd('');
    } catch (err) {
      setNotice(`Terminal error: ${err.message}`);
    }
  };

  const handleLaunchTool = async (toolId, configOnly = false) => {
    try {
      const res = await apiPost('/api/devstudio/ollama/launch', {
        tool_id: toolId,
        workspace: activeWorkspace,
        model: ollamaOverrideModel.trim() || null,
        config_only: configOnly,
      });
      if (res?.ok) {
        setNotice(`Launched ${res.name} (${res.command}) in ${res.workspace}`);
        loadState();
      } else {
        setNotice(res?.error || `Failed to launch ${toolId}`);
      }
    } catch (err) {
      setNotice(`Launch error: ${err.message}`);
    }
  };

  const handleStartOllama = async () => {
    const res = await apiPost('/api/devstudio/ollama/start', {}).catch((e) => ({ ok: false, error: e.message }));
    setNotice(res?.ok ? 'Ollama daemon active.' : `Ollama start failed: ${res?.error}`);
    setTimeout(loadState, 800);
  };

  const handlePullModel = async () => {
    if (!pullModelInput.trim()) return;
    const res = await apiPost('/api/devstudio/ollama/pull', { model: pullModelInput.trim() }).catch((e) => ({ ok: false, error: e.message }));
    setNotice(res?.ok ? `Pulling ${pullModelInput.trim()} in background...` : `Pull error: ${res?.error}`);
  };

  const modelCatalog = studio?.models || { active_provider: 'orchestrator', active_model: 'orchestrator', effort: 'high', models: [], ollama: { running: false, models: [] } };
  const ollamaInfo = modelCatalog.ollama || { installed: false, running: false, models: [], recommended_pulls: [] };
  const tools = studio?.tools || [];
  const workspaces = studio?.workspaces || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, height: '100%', minHeight: 0 }}>
      {/* Top Studio Bar: Project Folder + Antigravity Model Selector */}
      <div
        className="glass-card"
        style={{
          padding: '10px 14px',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 10,
          position: 'relative',
          zIndex: 25,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <Code2 size={17} color="#FFCA64" />
            <span style={{ fontWeight: 700, fontSize: 15, letterSpacing: 0.4 }}>ULTRON DEV STUDIO</span>
          </div>

          <select
            className="ultron-input mono"
            style={{ width: 'auto', minWidth: 220, padding: '6px 10px', fontSize: 11.5 }}
            value={activeWorkspace}
            onChange={(e) => handleSelectWorkspace(e.target.value)}
          >
            {workspaces.map((ws) => (
              <option key={ws.path} value={ws.path}>
                {ws.name} ({ws.path})
              </option>
            ))}
          </select>

          <button type="button" className="btn btn-primary" onClick={() => setShowNewProject((v) => !v)} style={{ padding: '6px 10px', fontSize: 11.5 }}>
            <FolderPlus size={13} /> New Project
          </button>
          <button type="button" className="btn" onClick={loadState} style={{ padding: '6px 10px', fontSize: 11.5 }}>
            <RefreshCw size={12} /> Sync
          </button>
        </div>

        {/* Antigravity-Style Model Selector */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, position: 'relative' }}>
          <button
            type="button"
            className="btn"
            onClick={() => setModelMenuOpen((v) => !v)}
            style={{
              padding: '6px 11px',
              fontSize: 11.5,
              borderColor: 'rgba(255, 202, 100, 0.36)',
              color: '#FFCA64',
            }}
          >
            <Sparkles size={13} />
            <span className="mono">{modelCatalog.active_model || 'orchestrator'}</span>
            <span className="pill-badge mono" style={{ padding: '1px 6px', fontSize: 9.5 }}>
              {(modelCatalog.effort || 'high').toUpperCase()}
            </span>
            <ChevronDown size={13} />
          </button>

          {modelMenuOpen && (
            <div className="model-popover">
              <div className="section-label" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>Select AI Model</span>
                <span className="mono" style={{ color: '#FFCA64' }}>{modelCatalog.active_provider?.toUpperCase()}</span>
              </div>

              {(modelCatalog.models || []).map((m) => {
                const isSelected = m.id === modelCatalog.active_model;
                return (
                  <button
                    key={`${m.provider}:${m.id}`}
                    type="button"
                    className="btn"
                    onClick={() => handleSelectModel(m.provider, m.id)}
                    style={{
                      justifyContent: 'space-between',
                      padding: '7px 10px',
                      fontSize: 11.5,
                      borderColor: isSelected ? '#FFCA64' : 'rgba(255, 200, 110, 0.14)',
                      background: isSelected ? 'rgba(255, 166, 43, 0.14)' : 'rgba(14, 14, 20, 0.72)',
                    }}
                  >
                    <span style={{ display: 'flex', alignItems: 'center', gap: 6, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {isSelected && <Check size={12} color="#FFCA64" />}
                      {m.label}
                    </span>
                    <span className="pill-badge mono" style={{ fontSize: 9, padding: '1px 6px' }}>
                      {m.tier}
                    </span>
                  </button>
                );
              })}

              <div style={{ borderTop: '1px solid rgba(255, 200, 110, 0.12)', paddingTop: 8, marginTop: 2 }}>
                <div className="section-label" style={{ marginBottom: 6 }}>Reasoning Effort</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 6 }}>
                  {['fast', 'balanced', 'high'].map((eff) => (
                    <button
                      key={eff}
                      type="button"
                      className={`btn mono ${modelCatalog.effort === eff ? 'btn-primary' : ''}`}
                      style={{ padding: '4px 6px', fontSize: 10.5 }}
                      onClick={() => handleSelectModel(modelCatalog.active_provider, modelCatalog.active_model, eff)}
                    >
                      {eff.toUpperCase()}
                    </button>
                  ))}
                </div>
              </div>

              <div style={{ borderTop: '1px solid rgba(255, 200, 110, 0.12)', paddingTop: 8, marginTop: 2 }}>
                <div className="section-label" style={{ marginBottom: 5 }}>Quick Pull Local Ollama Model</div>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input
                    className="ultron-input mono"
                    style={{ padding: '5px 8px', fontSize: 11 }}
                    value={pullModelInput}
                    onChange={(e) => setPullModelInput(e.target.value)}
                    placeholder="qwen2.5-coder:7b"
                  />
                  <button type="button" className="btn btn-primary" onClick={handlePullModel} style={{ padding: '5px 9px', fontSize: 11 }}>
                    <Download size={12} /> Pull
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* New / Open Project Folder Drawer */}
      {showNewProject && (
        <form
          onSubmit={handleCreateWorkspace}
          className="glass-card"
          style={{ padding: 12, display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}
        >
          <input
            className="ultron-input"
            style={{ flex: '1 1 180px', padding: '7px 10px', fontSize: 12 }}
            placeholder="Project folder name (e.g., jarvis-api)"
            value={newProjectName}
            onChange={(e) => setNewProjectName(e.target.value)}
          />
          <select
            className="ultron-input mono"
            style={{ width: 170, padding: '7px 10px', fontSize: 12 }}
            value={newProjectTemplate}
            onChange={(e) => setNewProjectTemplate(e.target.value)}
          >
            {(studio?.templates || ['blank', 'python-fastapi', 'react-vite', 'html-js', 'node-express']).map((tpl) => (
              <option key={tpl} value={tpl}>
                Template: {tpl}
              </option>
            ))}
          </select>
          <input
            className="ultron-input mono"
            style={{ flex: '1 1 220px', padding: '7px 10px', fontSize: 11.5 }}
            placeholder="Or custom folder path (e.g., D:\my-app)"
            value={customPathInput}
            onChange={(e) => setCustomPathInput(e.target.value)}
          />
          <button type="submit" className="btn btn-primary">
            <FolderOpen size={13} /> Create / Open Folder
          </button>
        </form>
      )}

      {notice && (
        <div className="glass-card" style={{ padding: '7px 12px', borderColor: 'rgba(255, 202, 100, 0.35)', fontSize: 11.5, color: '#FFCA64' }}>
          {notice}
        </div>
      )}

      {/* 3-Column IDE + Autonomous Builder + Ollama Launch Workspace */}
      <div className="devstudio-grid">
        {/* LEFT PANE: Live Project Folder Explorer */}
        <div className="glass-card" style={{ padding: 10, display: 'flex', flexDirection: 'column', gap: 8, minHeight: 0 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="section-label">Project Files ({tree.length})</span>
          </div>

          <div style={{ display: 'flex', gap: 5 }}>
            <input
              className="ultron-input mono"
              style={{ padding: '5px 8px', fontSize: 11 }}
              placeholder="new_file.py"
              value={newFilePath}
              onChange={(e) => setNewFilePath(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleCreateFile()}
            />
            <button type="button" className="icon-btn" title="New File" onClick={handleCreateFile}>
              <Plus size={13} />
            </button>
          </div>

          <div className="scrollable" style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 3 }}>
            {tree.map((entry) => {
              const isFile = entry.type === 'file';
              const isSelected = isFile && entry.path === selectedFile;
              return (
                <button
                  key={entry.path}
                  type="button"
                  onClick={() => isFile && openFile(entry.path)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '5px 8px',
                    paddingLeft: 8 + (entry.depth || 0) * 10,
                    borderRadius: 7,
                    border: '1px solid transparent',
                    borderColor: isSelected ? 'rgba(255, 202, 100, 0.45)' : 'transparent',
                    background: isSelected ? 'rgba(255, 166, 43, 0.14)' : 'transparent',
                    color: isFile ? (isSelected ? '#FFCA64' : '#F2ECE1') : '#988F82',
                    cursor: isFile ? 'pointer' : 'default',
                    textAlign: 'left',
                    fontSize: 11.5,
                  }}
                >
                  {isFile ? <FileCode2 size={12} color={isSelected ? '#FFCA64' : '#FFA62B'} /> : <FolderOpen size={12} />}
                  <span className="mono" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {entry.name}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="mono" style={{ fontSize: 10, color: '#787066', wordBreak: 'break-all', borderTop: '1px solid rgba(255,200,110,0.1)', paddingTop: 6 }}>
            {activeWorkspace}
          </div>
        </div>

        {/* CENTER PANE: Autonomous Builder + Code Editor + Terminal */}
        <div className="glass-card" style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 10, minHeight: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderBottom: '1px solid rgba(255, 200, 110, 0.12)', paddingBottom: 8 }}>
            <div style={{ display: 'flex', gap: 6 }}>
              {[
                { id: 'builder', label: 'Autonomous Builder' },
                { id: 'editor', label: selectedFile ? `${selectedFile}${fileDirty ? ' *' : ''}` : 'Code Editor' },
                { id: 'terminal', label: 'Terminal' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  className={`side-tab-btn mono ${centerTab === tab.id ? 'active' : ''}`}
                  onClick={() => setCenterTab(tab.id)}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {centerTab === 'editor' && selectedFile && (
              <div style={{ display: 'flex', gap: 6 }}>
                <button type="button" className="btn btn-primary" onClick={handleSaveFile} style={{ padding: '4px 10px', fontSize: 11 }}>
                  <Save size={12} /> Save
                </button>
                <button type="button" className="btn btn-danger" onClick={handleDeleteFile} style={{ padding: '4px 8px', fontSize: 11 }}>
                  <Trash2 size={12} />
                </button>
              </div>
            )}
          </div>

          {centerTab === 'builder' && (
            <>
              <div style={{ display: 'flex', gap: 8 }}>
                <input
                  className="ultron-input"
                  placeholder="Tell ULTRON what to build inside this folder, or ask a verified technical question..."
                  value={promptInput}
                  onChange={(e) => setPromptInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleStartBuild()}
                />
                <button type="button" className="btn btn-primary" onClick={handleStartBuild} style={{ flexShrink: 0 }}>
                  <Rocket size={13} /> Build Project
                </button>
                <button type="button" className="btn" onClick={handleAskAi} style={{ flexShrink: 0 }}>
                  <Bot size={13} /> Ask AI
                </button>
                {activeTask?.status === 'running' && (
                  <button type="button" className="btn btn-danger" onClick={handleStopBuild} style={{ flexShrink: 0 }}>
                    <Square size={12} /> Stop
                  </button>
                )}
              </div>

              <div className="scrollable" style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 10 }}>
                {activeTask && (
                  <div className="glass-card" style={{ padding: 12, background: 'rgba(6, 6, 10, 0.72)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                      <span className="mono" style={{ fontSize: 11.5, fontWeight: 700, color: '#FFCA64' }}>
                        BUILD TASK · {activeTask.goal}
                      </span>
                      <span className={`pill-badge mono ${activeTask.status === 'completed' ? 'live' : activeTask.status === 'failed' ? 'warn' : 'gold'}`}>
                        {(activeTask.status || 'running').toUpperCase()}
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {(activeTask.steps || []).map((st, idx) => (
                        <div
                          key={`${activeTask.id}-${idx}`}
                          style={{
                            padding: '7px 10px',
                            borderRadius: 8,
                            background: 'rgba(14, 14, 20, 0.85)',
                            borderLeft: `3px solid ${st.ok === false ? '#E82A38' : '#FFA62B'}`,
                            fontSize: 11.5,
                          }}
                        >
                          <div className="mono" style={{ fontSize: 10.5, color: '#FFCA64' }}>
                            STEP {st.step} · {(st.action || '').toUpperCase()} {st.path || st.command || ''}
                          </div>
                          {st.thought && <div style={{ color: '#988F82', marginTop: 2 }}>{st.thought}</div>}
                          {st.detail && <div className="mono" style={{ color: '#F2ECE1', marginTop: 3 }}>{st.detail}</div>}
                        </div>
                      ))}
                    </div>

                    {activeTask.summary && (
                      <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px solid rgba(255,200,110,0.12)', fontSize: 12, color: '#4ADE80' }}>
                        {activeTask.summary}
                      </div>
                    )}
                  </div>
                )}

                {qaHistory.map((item) => (
                  <div key={item.id} className="glass-card" style={{ padding: 12, background: 'rgba(6, 7, 10, 0.80)' }}>
                    <div className="mono" style={{ fontSize: 10.5, color: '#FFCA64', marginBottom: 4 }}>
                      Q: {item.question} · [{item.model} · {item.effort}]
                    </div>
                    <div style={{ fontSize: 12.5, lineHeight: 1.55, whiteSpace: 'pre-wrap', color: '#F2ECE1' }}>
                      {item.answer}
                    </div>
                  </div>
                ))}

                {!activeTask && qaHistory.length === 0 && (
                  <div style={{ padding: 24, textAlign: 'center', color: '#988F82', fontSize: 12.5 }}>
                    Choose or create a project folder above, select your model (Orchestrator, Gemini 2.5 Pro, or local Ollama), and click <strong style={{ color: '#FFCA64' }}>Build Project</strong> to scaffold and test real files automatically — or launch any of your 12 Ollama tools on the right.
                  </div>
                )}
              </div>
            </>
          )}

          {centerTab === 'editor' && (
            selectedFile ? (
              <textarea
                className="ultron-input mono"
                value={fileContent}
                onChange={(e) => {
                  setFileContent(e.target.value);
                  setFileDirty(true);
                }}
                style={{
                  flex: 1,
                  minHeight: 280,
                  resize: 'none',
                  fontSize: 12.5,
                  lineHeight: 1.55,
                }}
              />
            ) : (
              <div style={{ padding: 28, textAlign: 'center', color: '#988F82', fontSize: 12.5 }}>
                Click any file in the Project Explorer on the left (or create one) to view and edit it directly on disk.
              </div>
            )
          )}

          {centerTab === 'terminal' && (
            <>
              <form onSubmit={handleRunTerminal} style={{ display: 'flex', gap: 8 }}>
                <input
                  className="ultron-input mono"
                  placeholder={`Run command in ${activeWorkspace} (e.g., pytest, dir, python app.py)...`}
                  value={terminalCmd}
                  onChange={(e) => setTerminalCmd(e.target.value)}
                />
                <button type="submit" className="btn btn-primary">
                  <Terminal size={13} /> Run
                </button>
              </form>
              <div className="scrollable" style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}>
                {terminalLogs.map((log, i) => (
                  <div key={i} className="glass-card" style={{ padding: 10, background: 'rgba(4, 4, 7, 0.88)' }}>
                    <div className="mono" style={{ fontSize: 11, color: log.ok ? '#4ADE80' : '#E82A38' }}>
                      $ {log.command} (exit {log.exit_code} · {log.duration_ms}ms)
                    </div>
                    {(log.stdout || log.stderr) && (
                      <pre className="mono" style={{ margin: '6px 0 0', fontSize: 11.5, color: '#F2ECE1', whiteSpace: 'pre-wrap' }}>
                        {log.stdout || log.stderr}
                      </pre>
                    )}
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        {/* RIGHT PANE: Ollama Agent Launcher Deck (All 12 Requested Tools) */}
        <div className="glass-card" style={{ padding: 10, display: 'flex', flexDirection: 'column', gap: 8, minHeight: 0 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="section-label">Ollama Launch Deck</span>
            <span className={`pill-badge mono ${ollamaInfo.running ? 'live' : 'warn'}`}>
              {ollamaInfo.running ? 'DAEMON LIVE' : ollamaInfo.installed ? 'STOPPED' : 'NOT FOUND'}
            </span>
          </div>

          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="btn btn-primary" onClick={handleStartOllama} style={{ flex: 1, padding: '6px 8px', fontSize: 11 }}>
              <Play size={12} /> Start Ollama
            </button>
            <select
              className="ultron-input mono"
              style={{ flex: 1.2, padding: '5px 7px', fontSize: 10.5 }}
              value={ollamaOverrideModel}
              onChange={(e) => setOllamaOverrideModel(e.target.value)}
            >
              <option value="">Auto model</option>
              {(ollamaInfo.models || []).map((om) => (
                <option key={om} value={om}>{om}</option>
              ))}
            </select>
          </div>

          <div className="scrollable" style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
            {tools.map((tool) => (
              <div
                key={tool.id}
                className="glass-card-interactive"
                style={{
                  padding: '8px 10px',
                  borderRadius: 10,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 6,
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 12, fontWeight: 700, color: '#F2ECE1' }}>{tool.name}</div>
                  <div className="mono" style={{ fontSize: 10, color: '#FFA62B', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {tool.cmd}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ padding: '4px 9px', fontSize: 10.5, flexShrink: 0 }}
                  onClick={() => handleLaunchTool(tool.id)}
                >
                  <Rocket size={11} /> Launch
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
