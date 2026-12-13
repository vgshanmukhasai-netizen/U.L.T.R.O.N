import React, { useEffect, useRef, useState } from 'react';
import { Box, Camera, CameraOff, RotateCcw, ZoomIn, ZoomOut, Hand } from 'lucide-react';

const MODELS = [
  { id: 'reactor', label: 'Arc Reactor Core' },
  { id: 'helix', label: 'DNA Helix' },
  { id: 'lattice', label: 'Quantum Lattice' },
  { id: 'chassis', label: 'Exo Chassis' },
  { id: 'pcb', label: 'Circuit PCB Mesh' },
];

function buildModelGeometry(modelId) {
  const pts = [];
  const edges = [];

  if (modelId === 'helix') {
    const turns = 28;
    for (let i = 0; i < turns; i += 1) {
      const a = i * 0.42;
      const y = (i / (turns - 1) - 0.5) * 2.1;
      const r = 0.58;
      pts.push([Math.cos(a) * r, y, Math.sin(a) * r]);
      pts.push([Math.cos(a + Math.PI) * r, y, Math.sin(a + Math.PI) * r]);
      const base = i * 2;
      if (i % 2 === 0) edges.push([base, base + 1, 1]);
      if (i > 0) {
        edges.push([base - 2, base, 0]);
        edges.push([base - 1, base + 1, 0]);
      }
    }
  } else if (modelId === 'lattice') {
    const coords = [-0.65, 0, 0.65];
    const indexMap = new Map();
    coords.forEach((x, xi) => {
      coords.forEach((y, yi) => {
        coords.forEach((z, zi) => {
          indexMap.set(`${xi},${yi},${zi}`, pts.length);
          pts.push([x, y, z]);
        });
      });
    });
    for (let xi = 0; xi < 3; xi += 1) {
      for (let yi = 0; yi < 3; yi += 1) {
        for (let zi = 0; zi < 3; zi += 1) {
          const id = indexMap.get(`${xi},${yi},${zi}`);
          if (xi < 2) edges.push([id, indexMap.get(`${xi + 1},${yi},${zi}`), (xi + yi) % 2]);
          if (yi < 2) edges.push([id, indexMap.get(`${xi},${yi + 1},${zi}`), 0]);
          if (zi < 2) edges.push([id, indexMap.get(`${xi},${yi},${zi + 1}`), 0]);
        }
      }
    }
  } else if (modelId === 'chassis') {
    // Stylized geometric exo-torso wireframe
    const ringTop = [[-0.75, -0.7, -0.25], [0.75, -0.7, -0.25], [0.65, -0.7, 0.3], [-0.65, -0.7, 0.3]];
    const ringChest = [[-0.55, -0.15, -0.35], [0.55, -0.15, -0.35], [0.5, -0.15, 0.38], [-0.5, -0.15, 0.38]];
    const ringWaist = [[-0.38, 0.45, -0.22], [0.38, 0.45, -0.22], [0.35, 0.45, 0.25], [-0.35, 0.45, 0.25]];
    const head = [[-0.22, -1.05, -0.18], [0.22, -1.05, -0.18], [0.22, -1.05, 0.22], [-0.22, -1.05, 0.22]];
    const core = [[0, -0.2, 0.44], [0, -0.36, 0.44], [0.16, -0.28, 0.44], [-0.16, -0.28, 0.44]];
    [ringTop, ringChest, ringWaist, head].forEach((ring, rIdx) => {
      const base = pts.length;
      ring.forEach((p) => pts.push(p));
      for (let i = 0; i < 4; i += 1) {
        edges.push([base + i, base + ((i + 1) % 4), 0]);
        if (rIdx > 0 && rIdx < 3) edges.push([base - 4 + i, base + i, 0]);
      }
    });
    const hBase = 12;
    for (let i = 0; i < 4; i += 1) edges.push([i, hBase + i, 0]);
    const cBase = pts.length;
    core.forEach((p) => pts.push(p));
    edges.push([cBase, cBase + 2, 1], [cBase + 2, cBase + 1, 1], [cBase + 1, cBase + 3, 1], [cBase + 3, cBase, 1]);
  } else if (modelId === 'pcb') {
    for (let layer = -1; layer <= 1; layer += 1) {
      const y = layer * 0.45;
      const b = pts.length;
      pts.push([-0.9, y, -0.65], [0.9, y, -0.65], [0.9, y, 0.65], [-0.9, y, 0.65]);
      edges.push([b, b + 1, 0], [b + 1, b + 2, 0], [b + 2, b + 3, 0], [b + 3, b, 0]);
      for (let t = -0.6; t <= 0.61; t += 0.3) {
        const tb = pts.length;
        pts.push([t, y, -0.65], [t, y, 0.65]);
        edges.push([tb, tb + 1, layer === 0 ? 1 : 0]);
      }
    }
  } else {
    // Arc Reactor concentric segmented rings
    [0.95, 0.68, 0.38].forEach((rad, rIdx) => {
      const segs = 18;
      const base = pts.length;
      for (let i = 0; i < segs; i += 1) {
        const a = (i / segs) * Math.PI * 2;
        pts.push([Math.cos(a) * rad, (rIdx - 1) * 0.14, Math.sin(a) * rad]);
      }
      for (let i = 0; i < segs; i += 1) {
        edges.push([base + i, base + ((i + 1) % segs), rIdx === 2 ? 1 : 0]);
        if (rIdx > 0 && i % 3 === 0) edges.push([base - segs + i, base + i, 1]);
      }
    });
  }

  return { pts, edges };
}

export default function HoloLabPage({ holoCommand, paused = false }) {
  const canvasRef = useRef(null);
  const videoRef = useRef(null);
  const motionCanvasRef = useRef(null);

  const [modelId, setModelId] = useState('reactor');
  const [zoom, setZoom] = useState(1.0);
  const [autoSpin, setAutoSpin] = useState(true);
  const [cameraOn, setCameraOn] = useState(false);
  const [gestureLabel, setGestureLabel] = useState('Drag hologram with mouse or enable Hand Tracking');

  const rotRef = useRef({ x: 0.42, y: 0.35 });
  const zoomRef = useRef(zoom);
  const autoSpinRef = useRef(autoSpin);
  const dragRef = useRef({ active: false, lastX: 0, lastY: 0 });

  useEffect(() => {
    zoomRef.current = zoom;
  }, [zoom]);

  useEffect(() => {
    autoSpinRef.current = autoSpin;
  }, [autoSpin]);

  useEffect(() => {
    if (!holoCommand) return;
    if (holoCommand.model && MODELS.some((m) => m.id === holoCommand.model)) {
      setModelId(holoCommand.model);
    }
    const act = String(holoCommand.action || '').toLowerCase();
    if (act === 'zoom_in') setZoom((z) => Math.min(1.9, z + 0.2));
    if (act === 'zoom_out') setZoom((z) => Math.max(0.55, z - 0.2));
    if (act === 'rotate') rotRef.current.y += 0.9;
    if (act === 'reset') {
      rotRef.current = { x: 0.42, y: 0.35 };
      setZoom(1.0);
    }
  }, [holoCommand]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const geom = buildModelGeometry(modelId);
    let rafId;

    const render = () => {
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      if (autoSpinRef.current && !dragRef.current.active) {
        rotRef.current.y += 0.009;
      }

      const cosY = Math.cos(rotRef.current.y);
      const sinY = Math.sin(rotRef.current.y);
      const cosX = Math.cos(rotRef.current.x);
      const sinX = Math.sin(rotRef.current.x);
      const scale = Math.min(w, h) * 0.34 * zoomRef.current;
      const cx = w / 2;
      const cy = h / 2;

      const projected = geom.pts.map(([x, y, z]) => {
        const x1 = x * cosY - z * sinY;
        const z1 = x * sinY + z * cosY;
        const y2 = y * cosX - z1 * sinX;
        const z2 = y * sinX + z1 * cosX;
        const fov = 3.2;
        const p = fov / (fov + z2);
        return { x: cx + x1 * scale * p, y: cy + y2 * scale * p, z: z2 };
      });

      ctx.save();
      geom.edges.forEach(([aIdx, bIdx, isAccent]) => {
        const a = projected[aIdx];
        const b = projected[bIdx];
        if (!a || !b) return;
        ctx.strokeStyle = isAccent ? 'rgba(232, 42, 56, 0.85)' : 'rgba(255, 198, 88, 0.78)';
        ctx.lineWidth = isAccent ? 1.7 : 1.25;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      });

      projected.forEach((p) => {
        ctx.fillStyle = '#FFE8AC';
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.3, 0, Math.PI * 2);
        ctx.fill();
      });
      ctx.restore();

      if (paused || document.hidden) {
        rafId = 0;
        return;
      }
      rafId = requestAnimationFrame(render);
    };

    const resumeIfActive = () => {
      if (!paused && !document.hidden && !rafId) {
        rafId = requestAnimationFrame(render);
      }
    };

    if (!paused && !document.hidden) {
      rafId = requestAnimationFrame(render);
    }
    document.addEventListener('visibilitychange', resumeIfActive);
    return () => {
      document.removeEventListener('visibilitychange', resumeIfActive);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [modelId, paused]);

  // Optical hand-motion / swipe gesture tracking over WebRTC camera feed
  useEffect(() => {
    if (!cameraOn) return undefined;
    let stream = null;
    let timerId = null;
    let prevFrame = null;
    let cooldown = 0;

    const startCam = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: 160, height: 120 }, audio: false });
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        setGestureLabel('Camera active: wave Left/Right to rotate, Up/Down to zoom');
        timerId = setInterval(() => {
          const video = videoRef.current;
          const mCanvas = motionCanvasRef.current;
          if (!video || !mCanvas || video.readyState < 2) return;
          const mCtx = mCanvas.getContext('2d', { willReadFrequently: true });
          mCtx.drawImage(video, 0, 0, 64, 48);
          const curr = mCtx.getImageData(0, 0, 64, 48).data;
          if (prevFrame) {
            let leftMass = 0;
            let rightMass = 0;
            let topMass = 0;
            let bottomMass = 0;
            for (let y = 0; y < 48; y += 1) {
              for (let x = 0; x < 64; x += 1) {
                const idx = (y * 64 + x) * 4;
                const diff = Math.abs(curr[idx] - prevFrame[idx]) + Math.abs(curr[idx + 1] - prevFrame[idx + 1]);
                if (diff > 45) {
                  if (x < 32) leftMass += 1;
                  else rightMass += 1;
                  if (y < 24) topMass += 1;
                  else bottomMass += 1;
                }
              }
            }
            const total = leftMass + rightMass;
            if (cooldown > 0) cooldown -= 1;
            if (total > 110 && cooldown === 0) {
              if (leftMass > rightMass * 1.45) {
                rotRef.current.y -= 0.45;
                setGestureLabel('Gesture: Swipe Left -> Rotate CCW');
                cooldown = 3;
              } else if (rightMass > leftMass * 1.45) {
                rotRef.current.y += 0.45;
                setGestureLabel('Gesture: Swipe Right -> Rotate CW');
                cooldown = 3;
              } else if (topMass > bottomMass * 1.45) {
                setZoom((z) => Math.min(1.9, z + 0.12));
                setGestureLabel('Gesture: Hand Up -> Zoom In');
                cooldown = 4;
              }
            }
          }
          prevFrame = new Uint8ClampedArray(curr);
        }, 120);
      } catch (err) {
        setGestureLabel(`Camera unavailable (${err.message}). Mouse & Gesture Sim ready.`);
        setCameraOn(false);
      }
    };

    startCam();
    return () => {
      if (timerId) clearInterval(timerId);
      if (stream) stream.getTracks().forEach((t) => t.stop());
    };
  }, [cameraOn]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%', minHeight: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Box size={18} color="#FFB830" /> Holographic 3D Interface &amp; Gesture Lab
          </h2>
          <div style={{ fontSize: 12, color: '#988F82', marginTop: 2 }}>{gestureLabel}</div>
        </div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          <button className={`btn ${cameraOn ? 'btn-danger' : 'btn-primary'}`} onClick={() => setCameraOn((v) => !v)}>
            {cameraOn ? <CameraOff size={14} /> : <Camera size={14} />}
            <span>{cameraOn ? 'Stop Hand Cam' : 'Start Hand Tracking'}</span>
          </button>
          <button className="btn" onClick={() => { rotRef.current.y += 0.6; setGestureLabel('Simulated Gesture: Rotate'); }}>
            <Hand size={14} /> Gesture Rotate
          </button>
          <button className="btn" onClick={() => setZoom((z) => Math.min(1.9, z + 0.15))} title="Zoom In"><ZoomIn size={14} /></button>
          <button className="btn" onClick={() => setZoom((z) => Math.max(0.55, z - 0.15))} title="Zoom Out"><ZoomOut size={14} /></button>
          <button className="btn" onClick={() => { rotRef.current = { x: 0.42, y: 0.35 }; setZoom(1.0); }} title="Reset"><RotateCcw size={14} /></button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        {MODELS.map((m) => (
          <button
            key={m.id}
            className={`btn ${modelId === m.id ? 'btn-primary' : ''}`}
            style={{ fontSize: 11.5 }}
            onClick={() => setModelId(m.id)}
          >
            {m.label}
          </button>
        ))}
        <button className={`btn ${autoSpin ? 'btn-primary' : ''}`} style={{ fontSize: 11.5 }} onClick={() => setAutoSpin((s) => !s)}>
          {autoSpin ? 'Auto-Orbit: ON' : 'Auto-Orbit: OFF'}
        </button>
      </div>

      <div className="glass-card" style={{ flex: 1, minHeight: 260, position: 'relative', display: 'grid', placeItems: 'center', overflow: 'hidden' }}>
        <canvas
          ref={canvasRef}
          width={680}
          height={440}
          onMouseDown={(e) => {
            dragRef.current = { active: true, lastX: e.clientX, lastY: e.clientY };
          }}
          onMouseMove={(e) => {
            if (!dragRef.current.active) return;
            const dx = e.clientX - dragRef.current.lastX;
            const dy = e.clientY - dragRef.current.lastY;
            rotRef.current.y += dx * 0.012;
            rotRef.current.x += dy * 0.012;
            dragRef.current.lastX = e.clientX;
            dragRef.current.lastY = e.clientY;
          }}
          onMouseUp={() => { dragRef.current.active = false; }}
          onMouseLeave={() => { dragRef.current.active = false; }}
          onWheel={(e) => setZoom((z) => Math.max(0.55, Math.min(1.9, z - e.deltaY * 0.001)))}
          style={{ width: '100%', height: '100%', cursor: 'grab' }}
        />

        {cameraOn && (
          <video
            ref={videoRef}
            muted
            playsInline
            style={{
              position: 'absolute',
              right: 12,
              bottom: 12,
              width: 128,
              height: 96,
              borderRadius: 10,
              border: '1px solid rgba(255, 184, 48, 0.4)',
              objectFit: 'cover',
              transform: 'scaleX(-1)',
            }}
          />
        )}
        <canvas ref={motionCanvasRef} width={64} height={48} style={{ display: 'none' }} />
      </div>
    </div>
  );
}
