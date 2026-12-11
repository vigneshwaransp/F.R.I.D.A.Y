import type {
  ActionLogItem,
  FridaySettings,
  MemoryItem,
  PendingApproval,
  SystemTelemetry,
  VoiceMode,
  VoiceStatus,
} from '../types/friday';

const API_BASE = '';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(body || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const fridayApi = {
  health: () => request<{ status: string; groq_configured: boolean; fish_audio_configured: boolean }>('/api/health'),

  sendCommand: (text: string, speakResponse = true) =>
    request<{
      success: boolean;
      reply: string;
      intent: string;
      tools: Array<{ tool: string; arguments?: Record<string, unknown>; result?: Record<string, unknown> }>;
      offline_fallback?: boolean;
    }>('/api/command', {
      method: 'POST',
      body: JSON.stringify({ text, speak_response: speakResponse }),
    }),

  emergencyStop: () => request<{ stopped: boolean; cancelled_tasks: number }>('/api/emergency-stop', { method: 'POST' }),

  getConversation: () =>
    request<{ messages: Array<{ id: number; role: string; content: string; intent: string; created_at: string }> }>(
      '/api/conversation'
    ),

  clearConversation: () => request<{ deleted: number }>('/api/conversation', { method: 'DELETE' }),

  getMemories: (query = '') =>
    request<{ memories: MemoryItem[] }>(`/api/memories${query ? `?query=${encodeURIComponent(query)}` : ''}`),

  createMemory: (payload: { category: string; key: string; value: string }) =>
    request<{ success: boolean }>('/api/memories', { method: 'POST', body: JSON.stringify(payload) }),

  updateMemory: (id: number, payload: { key?: string; value: string }) =>
    request<{ success: boolean }>(`/api/memories/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),

  deleteMemory: (id: number) => request<{ deleted: boolean }>(`/api/memories/${id}`, { method: 'DELETE' }),

  getActions: () => request<{ actions: ActionLogItem[] }>('/api/actions'),

  getApprovals: () => request<{ approvals: PendingApproval[] }>('/api/approvals'),

  resolveApproval: (id: string, approved: boolean) =>
    request<{ resolved: boolean }>(`/api/approvals/${id}`, {
      method: 'POST',
      body: JSON.stringify({ approved }),
    }),

  getSystemMetrics: () => request<SystemTelemetry>('/api/system/metrics'),

  getSettings: () => request<FridaySettings>('/api/settings'),

  updateSettings: (payload: Record<string, unknown>) =>
    request<FridaySettings>('/api/settings', { method: 'PUT', body: JSON.stringify(payload) }),

  testConnections: () =>
    request<{
      nvidia?: { connected: boolean; configured: boolean; model: string; latency_ms?: number; error?: string };
      groq: { connected: boolean; configured: boolean; model: string; latency_ms?: number; error?: string };
      fish_audio: { connected: boolean; configured: boolean; model: string; voice_id: string; latency_ms?: number; error?: string };
    }>('/api/settings/test-connections', { method: 'POST' }),

  getVoiceStatus: () => request<VoiceStatus>('/api/voice/status'),

  setVoiceMode: (mode: VoiceMode) =>
    request<VoiceStatus>('/api/voice/mode', { method: 'POST', body: JSON.stringify({ mode }) }),

  setPrivacyMute: (muted: boolean) =>
    request<VoiceStatus>('/api/voice/privacy', { method: 'POST', body: JSON.stringify({ muted }) }),

  startPtt: () => request<{ recording: boolean; error?: string }>('/api/voice/ptt/start', { method: 'POST' }),

  stopPtt: () =>
    request<{ text: string; engine?: string; submitted: boolean }>('/api/voice/ptt/stop', { method: 'POST' }),

  interruptSpeech: () => request<{ interrupted: boolean }>('/api/voice/interrupt', { method: 'POST' }),

  uploadVoiceAudio: async (blob: Blob) => {
    const form = new FormData();
    const ext = blob.type.includes('ogg') ? 'ogg' : blob.type.includes('mp4') ? 'mp4' : blob.type.includes('wav') ? 'wav' : 'webm';
    form.append('audio', blob, `mic_recording.${ext}`);
    const res = await fetch('/api/voice/upload', { method: 'POST', body: form });
    return res.json();
  },
};
