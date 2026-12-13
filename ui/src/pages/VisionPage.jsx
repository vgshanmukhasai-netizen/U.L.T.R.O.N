import React, { useEffect, useRef, useState } from 'react';
import { Eye, EyeOff, Camera, Sparkles, Upload, RefreshCw, Zap, Play, X } from 'lucide-react';
import { apiPost } from '../api/client.js';

export default function VisionPage({
  onExecuteAutomation,
  visionStatus,
  onUpdateWatcher,
  predictor,
  onExecutePrediction,
  onPredictionFeedback,
  onToggleFullControl,
}) {
  const [screenshotTick, setScreenshotTick] = useState(0);
  const [liveTick, setLiveTick] = useState(() => Date.now());
  const [uploadedPreview, setUploadedPreview] = useState('');
  const [uploadedMime, setUploadedMime] = useState('image/png');
  const [statusMsg, setStatusMsg] = useState('');
  const [question, setQuestion] = useState('');
  const [analysisText, setAnalysisText] = useState('');
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const watchEnabled = Boolean(visionStatus?.enabled);
  const pauseThreshold = Number(visionStatus?.pause_threshold_seconds || 8);

  useEffect(() => {
    if (!watchEnabled) return undefined;
    const timer = setInterval(() => setLiveTick(Date.now()), 3000);
    return () => clearInterval(timer);
  }, [watchEnabled]);

  const handleCapture = async () => {
    setStatusMsg('Capturing live Windows desktop...');
    try {
      const res = await onExecuteAutomation('screenshot', '');
      setUploadedPreview('');
      setStatusMsg(res.message || 'Screenshot captured.');
      setScreenshotTick(Date.now());
    } catch (err) {
      setStatusMsg(err.message);
    }
  };

  const handleUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadedMime(file.type || 'image/png');
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setUploadedPreview(reader.result);
        setStatusMsg(`Loaded image: ${file.name}`);
      }
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const handleAnalyze = async (e) => {
    e.preventDefault();
    setBusy(true);
    setStatusMsg('Analyzing visual frame via Gemini / Ollama Vision...');
    try {
      const res = await apiPost('/api/vision/analyze', {
        prompt: question.trim() || 'Describe everything displayed on screen and highlight key details for Shannu.',
        image_base64: uploadedPreview || null,
        mime_type: uploadedMime,
      });
      setAnalysisText(res.text || 'No response.');
      setStatusMsg(`Vision complete via ${(res.provider || 'vision').toUpperCase()} (${res.latency_ms || 0}ms)`);
      if (!uploadedPreview) setScreenshotTick(Date.now());
    } catch (err) {
      setStatusMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%', minHeight: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Eye size={18} color="#FFB830" /> Multimodal Screen Vision &amp; Image AI
          </h2>
          <div style={{ fontSize: 12, color: '#988F82', marginTop: 3 }}>
            Captures live Windows screens or uploaded images and analyzes what is on screen via Gemini / Ollama Vision.
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <input ref={fileRef} type="file" accept="image/*" style={{ display: 'none' }} onChange={handleUpload} />
          <button className="btn" onClick={() => fileRef.current?.click()}>
            <Upload size={14} /> Upload Image
          </button>
          <button className="btn btn-primary" onClick={handleCapture}>
            <Camera size={14} /> Capture Screen
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="pill-badge gold" style={{ alignSelf: 'flex-start' }}>
          {statusMsg}
        </div>
      )}

      {onUpdateWatcher && (
        <div
          className="glass-card"
          style={{
            padding: '10px 12px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 10,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <button
              type="button"
              className={`btn ${watchEnabled ? 'btn-primary' : ''}`}
              onClick={() => onUpdateWatcher({ enabled: !watchEnabled })}
            >
              {watchEnabled ? <Eye size={14} /> : <EyeOff size={14} />}
              {watchEnabled ? 'Live Watch: ON' : 'Live Watch: OFF'}
            </button>
            <label className="mono" style={{ fontSize: 11, color: '#B4AA9D', display: 'flex', alignItems: 'center', gap: 6 }}>
              PAUSE TRIGGER:
              <select
                className="ultron-input"
                style={{ width: 'auto', padding: '4px 8px', fontSize: 11 }}
                value={pauseThreshold}
                onChange={(e) => onUpdateWatcher({ pause_threshold_seconds: Number(e.target.value) })}
              >
                <option value={5}>5s</option>
                <option value={8}>8s</option>
                <option value={15}>15s</option>
                <option value={30}>30s</option>
              </select>
            </label>
            <button
              type="button"
              className="btn"
              onClick={async () => {
                setStatusMsg('Inspecting live screen for paused tasks...');
                try {
                  const res = await onUpdateWatcher({ check_now: true });
                  setLiveTick(Date.now());
                  setStatusMsg(
                    res?.proposal
                      ? `Proposal ready: ${res.proposal.suggestion_title}`
                      : 'Live screen checked — no paused task detected right now.'
                  );
                } catch (err) {
                  setStatusMsg(err.message);
                }
              }}
            >
              <RefreshCw size={13} /> Check Screen Now
            </button>
          </div>
          <div className="mono" style={{ fontSize: 11, color: '#988F82' }}>
            {visionStatus?.active_window ? `WINDOW: ${visionStatus.active_window}` : 'WINDOW: --'}
            {' · '}
            {`IDLE: ${Math.round(visionStatus?.idle_seconds || 0)}s`}
          </div>
        </div>
      )}

      {predictor && onToggleFullControl && (
        <div
          className="glass-card"
          style={{
            padding: '10px 12px',
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
              <button
                type="button"
                className={`btn ${predictor.full_control_auto ? 'btn-danger' : ''}`}
                onClick={() => onToggleFullControl(!predictor.full_control_auto)}
              >
                <Zap size={14} />
                {predictor.full_control_auto ? 'Full Control: ON' : 'Full Control: OFF'}
              </button>
              <span className="pill-badge gold mono" style={{ fontSize: 10.5 }}>
                PRECISION: {predictor.metrics?.precision_pct ?? 100}%
              </span>
              <span className="pill-badge mono" style={{ fontSize: 10.5, color: '#B4AA9D' }}>
                LEARNED PATTERNS: {predictor.metrics?.learned_actions ?? 0}
              </span>
            </div>
            <span className="mono" style={{ fontSize: 10.5, color: '#988F82' }}>
              AUTO THRESHOLD: {Math.round((predictor.auto_execute_confidence || 0.88) * 100)}%
            </span>
          </div>

          {Array.isArray(predictor.predictions) && predictor.predictions.length > 0 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {predictor.predictions.slice(0, 3).map((pred) => (
                <div
                  key={pred.prediction_id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    padding: '6px 10px',
                    borderRadius: 8,
                    background: 'rgba(2,2,3,0.7)',
                    border: '1px solid rgba(255,168,56,0.12)',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: 12, fontWeight: 600, color: '#F2ECE1' }}>
                      {pred.title}{' '}
                      <span className="mono" style={{ fontSize: 10.5, color: '#FFCA64' }}>
                        ({Math.round((pred.confidence || 0) * 100)}%)
                      </span>
                    </div>
                    <div style={{ fontSize: 11, color: '#988F82' }}>{pred.reason}</div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                    {onExecutePrediction && (
                      <button
                        type="button"
                        className="btn btn-primary"
                        style={{ padding: '4px 9px', fontSize: 11 }}
                        onClick={() => onExecutePrediction(pred.prediction_id)}
                      >
                        <Play size={11} /> Run
                      </button>
                    )}
                    {onPredictionFeedback && (
                      <button
                        type="button"
                        className="icon-btn"
                        title="Dismiss prediction"
                        onClick={() => onPredictionFeedback(pred.action_key, false)}
                      >
                        <X size={12} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div
        className="glass-card"
        style={{
          flex: 1,
          minHeight: 190,
          display: 'grid',
          placeItems: 'center',
          overflow: 'hidden',
          padding: 10,
        }}
      >
        {uploadedPreview ? (
          <img src={uploadedPreview} alt="Uploaded visual target" style={{ maxWidth: '100%', maxHeight: '100%', borderRadius: 10 }} />
        ) : screenshotTick ? (
          <img
            src={`/api/screenshots/latest?t=${screenshotTick}`}
            alt="Latest ULTRON desktop capture"
            style={{ maxWidth: '100%', maxHeight: '100%', borderRadius: 10, border: '1px solid rgba(255,184,48,0.35)' }}
          />
        ) : watchEnabled && visionStatus?.has_live_frame ? (
          <img
            src={`/api/vision/live-frame?t=${liveTick}`}
            alt="ULTRON live screen stream"
            style={{ maxWidth: '100%', maxHeight: '100%', borderRadius: 10, border: '1px solid rgba(255,184,48,0.35)' }}
          />
        ) : (
          <div style={{ textAlign: 'center', color: '#988F82', fontSize: 13 }}>
            Click &quot;Capture Screen&quot; or enable Live Watch so ULTRON can observe your screen and offer permission-gated help whenever you pause.
          </div>
        )}
      </div>

      {analysisText && (
        <div className="glass-card scrollable" style={{ maxHeight: 130, padding: 12, fontSize: 12.5, lineHeight: 1.5, color: '#F2ECE1', whiteSpace: 'pre-wrap' }}>
          {analysisText}
        </div>
      )}

      <form onSubmit={handleAnalyze} className="glass-card" style={{ padding: 10, display: 'flex', gap: 8 }}>
        <input
          className="ultron-input"
          placeholder="Ask ULTRON about what's on screen or in the image..."
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <button type="submit" className="btn btn-primary" disabled={busy}>
          <Sparkles size={14} /> {busy ? 'Inspecting...' : 'Analyze Screen'}
        </button>
      </form>
    </div>
  );
}
