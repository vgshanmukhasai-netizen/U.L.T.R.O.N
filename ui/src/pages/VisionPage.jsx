import React, { useRef, useState } from 'react';
import { Eye, Camera, Sparkles, Upload } from 'lucide-react';
import { apiPost } from '../api/client.js';

export default function VisionPage({ onExecuteAutomation }) {
  const [screenshotTick, setScreenshotTick] = useState(0);
  const [uploadedPreview, setUploadedPreview] = useState('');
  const [uploadedMime, setUploadedMime] = useState('image/png');
  const [statusMsg, setStatusMsg] = useState('');
  const [question, setQuestion] = useState('');
  const [analysisText, setAnalysisText] = useState('');
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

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
        ) : (
          <div style={{ textAlign: 'center', color: '#988F82', fontSize: 13 }}>
            Click &quot;Capture Screen&quot; or &quot;Analyze Screen&quot; so ULTRON can see what is on your monitor.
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
