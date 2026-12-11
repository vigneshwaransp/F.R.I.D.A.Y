export type AssistantState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'stopped';

export type VoiceMode = 'wake_word' | 'continuous' | 'push_to_talk' | 'text_only';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  intent?: string;
  tools?: Array<{ tool: string; arguments?: Record<string, unknown>; result?: Record<string, unknown> }>;
  screenshotUrl?: string;
  offlineFallback?: boolean;
  timestamp: string;
}

export interface MemoryItem {
  id: number;
  category: string;
  key: string;
  value: string;
  approved: boolean;
  usage_count: number;
  updated_at?: string;
}

export interface ActionLogItem {
  id: number;
  action_type: string;
  tool_name: string;
  permission_status: string;
  outcome: string;
  success: boolean;
  duration_ms: number;
  created_at?: string;
}

export interface PlanStep {
  step: string;
  status: 'pending' | 'done' | 'failed';
}

export interface PendingApproval {
  id: string;
  approval_type: string;
  title: string;
  summary: string;
  details: Record<string, unknown>;
  status: string;
}

export interface SystemTelemetry {
  cpu: { percent: number; freq_mhz: number; cores_logical: number };
  ram: { percent: number; used_gb: number; total_gb: number };
  gpu: {
    available: boolean;
    name: string;
    utilization_percent?: number;
    temperature_c?: number;
    vram_used_mb?: number;
    vram_total_mb?: number;
    vram_percent?: number;
    overheating?: boolean;
  };
  battery: { present: boolean; percent: number | null; plugged_in: boolean | null };
  disk: { percent: number; used_gb: number; total_gb: number; free_gb: number };
  network: { upload_kbps: number; download_kbps: number; sent_mb: number; recv_mb: number };
  active_window?: { found: boolean; title: string };
  open_windows?: Array<{ title: string; is_active: boolean }>;
  top_processes?: Array<{ pid: number; name: string; cpu_percent: number; memory_mb: number }>;
  thermal_warning?: boolean;
}

export interface FridaySettings {
  llm_provider?: string;
  nvidia_configured?: boolean;
  nvidia_key_preview?: string;
  nvidia_model?: string;
  nvidia_vision_model?: string;
  groq_configured: boolean;
  groq_key_preview: string;
  groq_model: string;
  groq_vision_model: string;
  groq_stt_model: string;
  fish_audio_configured: boolean;
  fish_audio_key_preview: string;
  fish_audio_voice_id: string;
  fish_audio_model: string;
  tts_speed: number;
  tts_volume: number;
  tts_enabled: boolean;
  voice_mode: VoiceMode;
  screen_awareness_authorized: boolean;
  admin_pin_enabled: boolean;
}

export interface VoiceStatus {
  mode: VoiceMode;
  running: boolean;
  privacy_muted: boolean;
  mic_available: boolean;
  microphones: Array<{ index: number; name: string }>;
  awake_active: boolean;
  ptt_recording: boolean;
  audio_level: number;
}
