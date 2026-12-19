export type PolyglotLanguageId =
  | 'rust'
  | 'cpp'
  | 'typescript'
  | 'go'
  | 'swift'
  | 'csharp'
  | 'python';

export interface PolyglotLanguageNode {
  id: PolyglotLanguageId;
  name: string;
  strength: string;
  application: string;
  source_path: string;
  toolchain_installed: boolean;
  binary_compiled: boolean;
  binary_path: string;
  status: 'native_binary' | 'live_runtime' | 'ios_ci_ready' | 'source_bridge' | 'source_ready';
  files_count: number;
  can_build: boolean;
}

export interface PolyglotStatusResponse {
  languages: PolyglotLanguageNode[];
  summary: {
    total: number;
    native_ready: number;
    bridge_ready: number;
    compiled_binaries: number;
  };
}

export interface PolyglotBuildResponse {
  ok: boolean;
  language: string;
  binary_path: string;
  stdout?: string;
  stderr?: string;
  error?: string;
  status?: PolyglotStatusResponse;
}

export interface RustAuditResponse {
  language: string;
  execution_mode: 'native_binary' | 'python_bridge';
  command: string;
  risk_score: number;
  verdict: 'ALLOW' | 'REQUIRE_APPROVAL' | 'BLOCK';
  findings: string[];
}

export interface CppIkResponse {
  language: string;
  execution_mode: 'native_binary' | 'python_bridge';
  reachable: boolean;
  target_x: number;
  target_y: number;
  l1: number;
  l2: number;
  theta1_deg?: number;
  theta2_deg?: number;
  end_x?: number;
  end_y?: number;
  error?: number;
  distance?: number;
  max_reach?: number;
  compute_us: number;
}

export interface CppKalmanResponse {
  ok: boolean;
  language?: string;
  execution_mode?: 'native_binary' | 'python_bridge';
  raw_count?: number;
  final_estimate?: number;
  variance?: number;
  filtered?: number[];
  error?: string;
}

export interface GoProbeResult {
  target: string;
  reachable: boolean;
  rtt_ms: number;
  error?: string;
}

export interface GoProbeResponse {
  language: string;
  execution_mode: 'native_binary' | 'python_bridge';
  results: GoProbeResult[];
}

export interface CsharpInspectResponse {
  language: string;
  service?: string;
  execution_mode: 'native_binary' | 'python_bridge';
  native_win32: boolean;
  machine_name?: string;
  os_version?: string;
  processor_count?: number;
  hwnd?: number;
  title?: string;
  count?: number;
  windows?: Array<{ hwnd: number; pid?: number; title: string }>;
  processes?: Array<{ pid: number; name: string; memory_mb: number }>;
  error?: string;
}
