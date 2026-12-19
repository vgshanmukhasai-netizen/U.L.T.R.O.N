import { apiGet, apiPost } from './client.js';
import type {
  CppIkResponse,
  CppKalmanResponse,
  CsharpInspectResponse,
  GoProbeResponse,
  PolyglotBuildResponse,
  PolyglotStatusResponse,
  RustAuditResponse,
} from './polyglotTypes.ts';

export function fetchPolyglotStatus(): Promise<PolyglotStatusResponse> {
  return apiGet('/api/polyglot/status') as Promise<PolyglotStatusResponse>;
}

export function buildPolyglotService(langId: string): Promise<PolyglotBuildResponse> {
  return apiPost(`/api/polyglot/build/${encodeURIComponent(langId)}`, {}) as Promise<PolyglotBuildResponse>;
}

export function runRustAudit(command: string): Promise<RustAuditResponse> {
  return apiPost('/api/polyglot/rust/audit', { command }) as Promise<RustAuditResponse>;
}

export function runCppIk(x: number, y: number, l1: number, l2: number): Promise<CppIkResponse> {
  return apiPost('/api/polyglot/cpp/ik', { x, y, l1, l2 }) as Promise<CppIkResponse>;
}

export function runCppKalman(readings: number[]): Promise<CppKalmanResponse> {
  return apiPost('/api/polyglot/cpp/kalman', { readings }) as Promise<CppKalmanResponse>;
}

export function runGoProbe(targets: string[]): Promise<GoProbeResponse> {
  return apiPost('/api/polyglot/go/probe', { targets }) as Promise<GoProbeResponse>;
}

export function runCsharpInspect(
  action: 'health' | 'active-window' | 'list-windows' | 'processes',
): Promise<CsharpInspectResponse> {
  return apiPost('/api/polyglot/csharp/inspect', { action }) as Promise<CsharpInspectResponse>;
}
