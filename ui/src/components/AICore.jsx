import React, { useEffect, useRef } from 'react';

const PALETTES = {
  sovereign: { gold: [255, 166, 43], bright: [255, 238, 194], red: [208, 42, 52] },
  architect: { gold: [255, 198, 88], bright: [255, 246, 214], red: [217, 118, 28] },
  overdrive: { gold: [242, 146, 36], bright: [255, 224, 178], red: [224, 48, 58] },
  sentinel: { gold: [224, 159, 62], bright: [255, 236, 190], red: [184, 38, 48] },
};

const MOOD_PALETTES = {
  stressed: { gold: [255, 130, 68], bright: [255, 224, 198], red: [232, 62, 72] },
  tired: { gold: [184, 152, 112], bright: [232, 214, 186], red: [138, 92, 118] },
  late_night: { gold: [136, 168, 224], bright: [212, 228, 255], red: [92, 118, 188] },
  excited: { gold: [255, 206, 62], bright: [255, 250, 208], red: [255, 116, 48] },
  playful: { gold: [255, 178, 92], bright: [255, 240, 204], red: [238, 92, 132] },
  focused: { gold: [224, 188, 108], bright: [248, 236, 206], red: [180, 112, 64] },
};

export default function AICore({
  state = 'idle',
  level = 0,
  levelRef: externalLevelRef = null,
  audioSpectrumRef = null,
  mood = 'neutral',
  size = 265,
  personalityId = 'sovereign',
  transitionKey = 0,
  paused = false,
  onClick,
}) {
  const canvasRef = useRef(null);
  const stateRef = useRef(state);
  const internalLevelRef = useRef(level);
  const paletteRef = useRef(MOOD_PALETTES[mood] || PALETTES[personalityId] || PALETTES.sovereign);
  const cascadeRef = useRef(0);
  const pausedRef = useRef(paused);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    internalLevelRef.current = level;
  }, [level]);

  useEffect(() => {
    paletteRef.current = MOOD_PALETTES[mood] || PALETTES[personalityId] || PALETTES.sovereign;
  }, [personalityId, mood]);

  useEffect(() => {
    if (transitionKey > 0) {
      cascadeRef.current = 1.0;
    }
  }, [transitionKey]);

  useEffect(() => {
    pausedRef.current = paused;
  }, [paused]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Deterministic seeded PRNG for consistent organic neural architecture
    let seed = 4219;
    const rand = () => {
      seed = (seed * 16807) % 2147483647;
      return (seed - 1) / 2147483646;
    };

    // Build 3-shell 3D human-brain neural lattice (~180 neurons)
    const nodes = [];
    const shells = [
      { count: 22, rMin: 0.08, rMax: 0.14 },  // Inner nucleus
      { count: 58, rMin: 0.22, rMax: 0.30 },  // Mid cortical layer
      { count: 100, rMin: 0.36, rMax: 0.43 }, // Outer synaptic cortex
    ];

    shells.forEach((shell, shellIdx) => {
      for (let i = 0; i < shell.count; i += 1) {
        const u = rand();
        const v = rand();
        const theta = u * Math.PI * 2;
        const phi = Math.acos(2 * v - 1);
        const r = shell.rMin + rand() * (shell.rMax - shell.rMin);
        nodes.push({
          id: nodes.length,
          shell: shellIdx,
          x: r * Math.sin(phi) * Math.cos(theta),
          y: r * Math.cos(phi),
          z: r * Math.sin(phi) * Math.sin(theta),
          activation: rand() * 0.35,
          neighbors: [],
          hasDendrite: shellIdx === 2 && rand() > 0.42,
          dendriteLen: 1.06 + rand() * 0.09,
        });
      }
    });

    // Connect nearest-neighbor 3D synaptic axons within & across shells
    const edges = [];
    const seenEdge = new Set();
    nodes.forEach((node) => {
      const dists = nodes
        .filter((other) => other.id !== node.id)
        .map((other) => {
          const dx = node.x - other.x;
          const dy = node.y - other.y;
          const dz = node.z - other.z;
          return { id: other.id, d: dx * dx + dy * dy + dz * dz };
        })
        .sort((a, b) => a.d - b.d);

      const linkCount = node.shell === 0 ? 4 : 3;
      for (let k = 0; k < linkCount; k += 1) {
        const targetId = dists[k].id;
        const key = node.id < targetId ? `${node.id}:${targetId}` : `${targetId}:${node.id}`;
        if (!seenEdge.has(key)) {
          seenEdge.add(key);
          edges.push([node.id, targetId]);
        }
        if (!node.neighbors.includes(targetId)) node.neighbors.push(targetId);
        if (!nodes[targetId].neighbors.includes(node.id)) nodes[targetId].neighbors.push(node.id);
      }
    });

    // Live action-potential impulses shooting along axons
    const maxImpulses = 88;
    const impulses = [];
    const spawnImpulse = (fromIdx = null, forceRed = false) => {
      const src = fromIdx !== null ? nodes[fromIdx] : nodes[Math.floor(rand() * nodes.length)];
      if (!src || !src.neighbors.length) return;
      const dstId = src.neighbors[Math.floor(rand() * src.neighbors.length)];
      impulses.push({
        from: src.id,
        to: dstId,
        t: 0,
        speed: 0.022 + rand() * 0.032,
        isRed: forceRed || rand() < 0.12,
      });
    };

    for (let i = 0; i < 46; i += 1) {
      spawnImpulse();
    }

    // Subtle translucent rotating depth arc segments
    const arcs = Array.from({ length: 6 }, (_, i) => ({
      r: 0.24 + (i % 3) * 0.085,
      tiltX: (i - 2.5) * 0.38,
      tiltY: i % 2 === 0 ? 0.55 : -0.45,
      start: i * 1.1,
      span: 0.9 + (i % 3) * 0.5,
      speed: (i % 2 === 0 ? 1 : -1) * (0.008 + i * 0.002),
    }));

    const projected = nodes.map((n) => ({ node: n, x: 0, y: 0, z: 0, scale: 1 }));
    let rotY = 0;
    let tick = 0;
    let smoothLevel = 0;
    let smoothActivity = 1.0;
    let smoothBass = 0;
    let smoothMid = 0;
    let smoothTreble = 0;
    let beatCooldown = 0;
    const smoothBands = new Float32Array(12);
    let rafId;

    const projectInto = (nx, ny, nz, cx, cy, scaleRadius, cosY, sinY, cosX, sinX, out) => {
      const x1 = nx * cosY - nz * sinY;
      const z1 = nx * sinY + nz * cosY;
      const y2 = ny * cosX - z1 * sinX;
      const z2 = ny * sinX + z1 * cosX;

      const worldX = x1 * scaleRadius;
      const worldY = y2 * scaleRadius;
      const worldZ = z2 * scaleRadius;
      const fov = size * 1.55;
      const pScale = fov / (fov + worldZ);

      out.x = cx + worldX * pScale;
      out.y = cy + worldY * pScale;
      out.z = z2;
      out.scale = pScale;
    };

    const tempTip = { x: 0, y: 0, z: 0, scale: 1 };
    const tempArc = { x: 0, y: 0, z: 0, scale: 1 };

    const render = () => {
      if (pausedRef.current || document.hidden) {
        rafId = 0;
        return;
      }
      tick += 0.016;
      const st = stateRef.current;
      const spec = audioSpectrumRef ? audioSpectrumRef.current : null;
      const musicActive = Boolean(spec && spec.active);
      const voiceRawLvl = externalLevelRef ? externalLevelRef.current : internalLevelRef.current;
      const musicLvl = musicActive ? Number(spec.level || 0) : 0;
      const rawLvl = Math.max(voiceRawLvl, musicLvl);
      smoothLevel += (rawLvl - smoothLevel) * 0.16;

      if (musicActive) {
        smoothBass += (Number(spec.bass || 0) - smoothBass) * 0.24;
        smoothMid += (Number(spec.mid || 0) - smoothMid) * 0.22;
        smoothTreble += (Number(spec.treble || 0) - smoothTreble) * 0.22;
        const incomingBands = Array.isArray(spec.bands) ? spec.bands : [];
        for (let b = 0; b < 12; b += 1) {
          const target = Math.max(0, Math.min(1, Number(incomingBands[b] || 0)));
          smoothBands[b] += (target - smoothBands[b]) * 0.26;
        }
        if (beatCooldown > 0) beatCooldown -= 1;
        if (spec.beat && beatCooldown === 0) {
          beatCooldown = 8;
          cascadeRef.current = Math.max(cascadeRef.current, 0.58 + smoothBass * 0.35);
          for (let i = 0; i < 6; i += 1) {
            spawnImpulse(i % 22, i % 2 === 0);
          }
        }
      } else {
        smoothBass *= 0.88;
        smoothMid *= 0.88;
        smoothTreble *= 0.88;
        for (let b = 0; b < 12; b += 1) smoothBands[b] *= 0.86;
      }

      const targetActivity =
        (st === 'thinking' ? 1.95 : st === 'listening' ? 1.65 : st === 'speaking' ? 1.8 : 1.0)
        + (musicActive ? smoothMid * 0.85 + smoothBass * 0.65 : 0);
      smoothActivity += (targetActivity - smoothActivity) * 0.1;

      const prevCascade = cascadeRef.current;
      cascadeRef.current = Math.max(0, cascadeRef.current * 0.94 - 0.004);

      if (prevCascade > 0.92) {
        for (let i = 0; i < 20; i += 1) {
          spawnImpulse(i % 22, i % 5 === 0);
        }
      }

      rotY += (0.0038 + smoothTreble * 0.0035) * smoothActivity;
      const rotX = Math.sin(tick * 0.45) * 0.22;
      const cosY = Math.cos(rotY);
      const sinY = Math.sin(rotY);
      const cosX = Math.cos(rotX);
      const sinX = Math.sin(rotX);

      ctx.clearRect(0, 0, size, size);
      const cx = size / 2;
      const cy = size / 2;
      const scaleRadius = size * (0.98 + smoothLevel * 0.055 + smoothBass * 0.075 + cascadeRef.current * 0.08);

      for (let i = 0; i < nodes.length; i += 1) {
        const n = nodes[i];
        n.activation = Math.max(0.08, n.activation * 0.93);
        projectInto(n.x, n.y, n.z, cx, cy, scaleRadius, cosY, sinY, cosX, sinX, projected[i]);
      }

      ctx.save();
      ctx.globalCompositeOperation = 'lighter';

      // Core warm radial glow
      const coreGlowR = size * (0.42 + smoothLevel * 0.045);
      const bgGlow = ctx.createRadialGradient(cx, cy, 2, cx, cy, coreGlowR);
      bgGlow.addColorStop(0, `rgba(${palColor(paletteRef.current.bright)}, ${0.26 + smoothLevel * 0.18})`);
      bgGlow.addColorStop(0.32, `rgba(${palColor(paletteRef.current.gold)}, ${0.15 + smoothLevel * 0.1})`);
      bgGlow.addColorStop(0.7, `rgba(${palColor(paletteRef.current.red)}, 0.05)`);
      bgGlow.addColorStop(1, 'rgba(0, 0, 0, 0)');
      ctx.fillStyle = bgGlow;
      ctx.beginPath();
      ctx.arc(cx, cy, coreGlowR, 0, Math.PI * 2);
      ctx.fill();

      const pal = paletteRef.current;

      // Subtle translucent concentric micro-arcs
      ctx.lineWidth = 1.1;
      for (let i = 0; i < arcs.length; i += 1) {
        const arc = arcs[i];
        arc.start += arc.speed * smoothActivity;
        ctx.beginPath();
        const steps = 24;
        for (let s = 0; s <= steps; s += 1) {
          const a = arc.start + (s / steps) * arc.span;
          const lx = Math.cos(a) * arc.r;
          const ly = Math.sin(a) * arc.r;
          const ay = ly * Math.cos(arc.tiltX);
          const az = ly * Math.sin(arc.tiltX);
          const ax = lx * Math.cos(arc.tiltY) + az * Math.sin(arc.tiltY);
          const az2 = -lx * Math.sin(arc.tiltY) + az * Math.cos(arc.tiltY);
          projectInto(ax, ay, az2, cx, cy, scaleRadius, cosY, sinY, cosX, sinX, tempArc);
          if (s === 0) ctx.moveTo(tempArc.x, tempArc.y);
          else ctx.lineTo(tempArc.x, tempArc.y);
        }
        const rgb = i === 2 ? pal.red : pal.gold;
        ctx.strokeStyle = `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${0.16 + smoothLevel * 0.12})`;
        ctx.stroke();
      }

      // Batched synaptic axon edges (3 draw calls instead of ~320)
      ctx.lineWidth = 0.8;
      const edgeBuckets = [[], [], []];
      for (let i = 0; i < edges.length; i += 1) {
        const a = projected[edges[i][0]];
        const b = projected[edges[i][1]];
        const energy = Math.max(a.node.activation, b.node.activation);
        const depthAlpha = (0.14 + energy * 0.25) * ((a.scale + b.scale) * 0.5);
        const bucket = depthAlpha < 0.14 ? 0 : depthAlpha < 0.23 ? 1 : 2;
        edgeBuckets[bucket].push(a, b);
      }
      const bucketAlphas = [0.09, 0.18, 0.29];
      for (let b = 0; b < 3; b += 1) {
        const pts = edgeBuckets[b];
        if (!pts.length) continue;
        ctx.strokeStyle = `rgba(${pal.gold[0]}, ${pal.gold[1]}, ${pal.gold[2]}, ${bucketAlphas[b]})`;
        ctx.beginPath();
        for (let k = 0; k < pts.length; k += 2) {
          ctx.moveTo(pts[k].x, pts[k].y);
          ctx.lineTo(pts[k + 1].x, pts[k + 1].y);
        }
        ctx.stroke();
      }

      // Batched outer radial dendrite filaments (2 opacity buckets)
      ctx.lineWidth = 0.9;
      const dendCool = [];
      const dendHot = [];
      for (let i = 0; i < projected.length; i += 1) {
        const p = projected[i];
        const n = p.node;
        if (!n.hasDendrite) continue;
        projectInto(
          n.x * n.dendriteLen,
          n.y * n.dendriteLen,
          n.z * n.dendriteLen,
          cx,
          cy,
          scaleRadius,
          cosY,
          sinY,
          cosX,
          sinX,
          tempTip
        );
        if (n.activation > 0.35) {
          dendHot.push(p.x, p.y, tempTip.x, tempTip.y);
        } else {
          dendCool.push(p.x, p.y, tempTip.x, tempTip.y);
        }
      }
      if (dendCool.length) {
        ctx.strokeStyle = `rgba(${pal.gold[0]}, ${pal.gold[1]}, ${pal.gold[2]}, 0.16)`;
        ctx.beginPath();
        for (let i = 0; i < dendCool.length; i += 4) {
          ctx.moveTo(dendCool[i], dendCool[i + 1]);
          ctx.lineTo(dendCool[i + 2], dendCool[i + 3]);
        }
        ctx.stroke();
      }
      if (dendHot.length) {
        ctx.strokeStyle = `rgba(${pal.gold[0]}, ${pal.gold[1]}, ${pal.gold[2]}, 0.44)`;
        ctx.beginPath();
        for (let i = 0; i < dendHot.length; i += 4) {
          ctx.moveTo(dendHot[i], dendHot[i + 1]);
          ctx.lineTo(dendHot[i + 2], dendHot[i + 3]);
        }
        ctx.stroke();
      }

      // Target impulse count scales smoothly with speech/activity
      const desiredImpulses = Math.min(
        maxImpulses,
        Math.round(44 * smoothActivity + smoothLevel * 32 + cascadeRef.current * 24)
      );
      while (impulses.length < desiredImpulses) {
        spawnImpulse();
      }

      // Advance & draw shooting synaptic impulses without per-frame gradient allocations
      const impWidth = 1.7 + smoothLevel * 0.9;
      ctx.lineWidth = impWidth;
      for (let i = impulses.length - 1; i >= 0; i -= 1) {
        const imp = impulses[i];
        imp.t += imp.speed * (smoothActivity + smoothLevel * 0.85);
        if (imp.t >= 1) {
          const destNode = nodes[imp.to];
          destNode.activation = 1.0;
          impulses.splice(i, 1);
          if (impulses.length < desiredImpulses) {
            spawnImpulse(destNode.id, imp.isRed && rand() < 0.35);
          }
          continue;
        }

        const a = projected[imp.from];
        const b = projected[imp.to];
        const tTail = Math.max(0, imp.t - 0.28);
        const tMid = Math.max(0, imp.t - 0.1);
        const hx = a.x + (b.x - a.x) * imp.t;
        const hy = a.y + (b.y - a.y) * imp.t;
        const mx = a.x + (b.x - a.x) * tMid;
        const my = a.y + (b.y - a.y) * tMid;
        const tx = a.x + (b.x - a.x) * tTail;
        const ty = a.y + (b.y - a.y) * tTail;

        const rgb = imp.isRed ? pal.red : pal.gold;
        ctx.strokeStyle = `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.45)`;
        ctx.beginPath();
        ctx.moveTo(tx, ty);
        ctx.lineTo(mx, my);
        ctx.stroke();

        ctx.strokeStyle = `rgba(${pal.bright[0]}, ${pal.bright[1]}, ${pal.bright[2]}, 0.9)`;
        ctx.beginPath();
        ctx.moveTo(mx, my);
        ctx.lineTo(hx, hy);
        ctx.stroke();

        ctx.fillStyle = `rgba(${pal.bright[0]}, ${pal.bright[1]}, ${pal.bright[2]}, 0.95)`;
        ctx.beginPath();
        ctx.arc(hx, hy, 1.45 + smoothLevel * 0.7, 0, Math.PI * 2);
        ctx.fill();
      }

      // Draw glowing neuron soma nodes
      for (let i = 0; i < projected.length; i += 1) {
        const p = projected[i];
        const act = p.node.activation;
        const nodeR = (1.15 + act * 1.9 + (p.node.shell === 0 ? 0.6 : 0)) * p.scale;
        const isHot = act > 0.55;
        const rgb = isHot ? pal.bright : pal.gold;
        const alpha = Math.min(0.98, (0.28 + act * 0.72) * p.scale);

        ctx.fillStyle = `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha})`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, nodeR, 0, Math.PI * 2);
        ctx.fill();
      }

      // 12-band circular harmonic visualizer ring (mirrored into 24 radial bars)
      let ringEnergy = 0;
      for (let b = 0; b < 12; b += 1) ringEnergy += smoothBands[b];
      if (musicActive || ringEnergy > 0.04) {
        const baseRingR = size * 0.445;
        const maxBarLen = size * 0.075;
        const barCount = 24;
        ctx.lineCap = 'round';
        ctx.lineWidth = Math.max(2, size * 0.008);
        for (let i = 0; i < barCount; i += 1) {
          const bandIdx = i < 12 ? i : 23 - i;
          const amp = smoothBands[bandIdx];
          const angle = (i / barCount) * Math.PI * 2 - Math.PI / 2 + tick * 0.14;
          const len = 3 + amp * maxBarLen;
          const cosA = Math.cos(angle);
          const sinA = Math.sin(angle);
          const x1 = cx + cosA * baseRingR;
          const y1 = cy + sinA * baseRingR;
          const x2 = cx + cosA * (baseRingR + len);
          const y2 = cy + sinA * (baseRingR + len);
          const rgb = bandIdx < 4 ? pal.red : bandIdx < 8 ? pal.gold : pal.bright;
          ctx.strokeStyle = `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${0.24 + amp * 0.7})`;
          ctx.beginPath();
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.stroke();
        }
        ctx.strokeStyle = `rgba(${pal.gold[0]}, ${pal.gold[1]}, ${pal.gold[2]}, ${0.14 + smoothBass * 0.25})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(cx, cy, baseRingR - 4, 0, Math.PI * 2);
        ctx.stroke();
      }

      ctx.restore();
      rafId = requestAnimationFrame(render);
    };

    const resumeIfActive = () => {
      if (!pausedRef.current && !document.hidden && !rafId) {
        rafId = requestAnimationFrame(render);
      }
    };

    document.addEventListener('visibilitychange', resumeIfActive);
    rafId = requestAnimationFrame(render);
    return () => {
      document.removeEventListener('visibilitychange', resumeIfActive);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [size, externalLevelRef, audioSpectrumRef, paused]);

  return (
    <div
      onClick={onClick}
      style={{
        position: 'relative',
        width: size,
        height: size,
        display: 'grid',
        placeItems: 'center',
        cursor: onClick ? 'pointer' : 'default',
        userSelect: 'none',
        transform: 'translateZ(0)',
      }}
    >
      <canvas
        ref={canvasRef}
        style={{
          width: size,
          height: size,
          display: 'block',
        }}
      />
    </div>
  );
}

function palColor(arr) {
  return `${arr[0]}, ${arr[1]}, ${arr[2]}`;
}
