import React, { useState } from 'react';
import {
  Activity,
  AppWindow,
  BatteryCharging,
  Brain,
  CheckCircle2,
  Cpu,
  Database,
  HardDrive,
  History,
  KeyRound,
  ListChecks,
  Monitor,
  Network,
  Plus,
  RefreshCw,
  Settings,
  Trash2,
  Volume2,
  XCircle,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { fridayApi } from '@/services/api';
import type {
  ActionLogItem,
  ChatMessage,
  FridaySettings,
  MemoryItem,
  PlanStep,
  SystemTelemetry,
} from '@/types/friday';

interface InspectorPanelProps {
  telemetry: SystemTelemetry | null;
  agentActivity: { agent: string; status: string; detail: string };
  taskPlan: PlanStep[];
  messages: ChatMessage[];
  memories: MemoryItem[];
  actions: ActionLogItem[];
  settings: FridaySettings | null;
  onClearConversation: () => void;
  onRefreshMemories: (query?: string) => void;
  onRefreshSettings: () => void;
}

type InspectorTab = 'telemetry' | 'memory' | 'history' | 'settings';

const BarRow: React.FC<{ label: string; valueText: string; percent: number; barColor: string }> = ({
  label,
  valueText,
  percent,
  barColor,
}) => (
  <div className="space-y-1.5">
    <div className="flex items-center justify-between text-xs">
      <span className="text-zinc-400">{label}</span>
      <span className="font-mono-tech text-zinc-200">{valueText}</span>
    </div>
    <div className="h-1.5 w-full rounded-full bg-white/[0.06] overflow-hidden">
      <div
        className={`h-full rounded-full transition-all duration-500 ${barColor}`}
        style={{ width: `${Math.max(2, Math.min(100, percent || 0))}%` }}
      />
    </div>
  </div>
);

export const InspectorPanel: React.FC<InspectorPanelProps> = ({
  telemetry,
  agentActivity,
  taskPlan,
  messages,
  memories,
  actions,
  settings,
  onClearConversation,
  onRefreshMemories,
  onRefreshSettings,
}) => {
  const [tab, setTab] = useState<InspectorTab>('telemetry');
  const [memQuery, setMemQuery] = useState('');
  const [newMemCat, setNewMemCat] = useState('preference');
  const [newMemKey, setNewMemKey] = useState('');
  const [newMemVal, setNewMemVal] = useState('');

  const [groqKeyInput, setGroqKeyInput] = useState('');
  const [fishKeyInput, setFishKeyInput] = useState('');
  const [groqModel, setGroqModel] = useState(settings?.groq_model || 'openai/gpt-oss-120b');
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveNotice, setSaveNotice] = useState('');
  const [testResult, setTestResult] = useState<{
    groq?: { connected: boolean; model: string; latency_ms?: number; error?: string };
    fish_audio?: { connected: boolean; model: string; voice_id: string; latency_ms?: number; error?: string };
  } | null>(null);

  const tabs: Array<{ key: InspectorTab; label: string; icon: React.ReactNode }> = [
    { key: 'telemetry', label: 'System', icon: <Activity className="w-3.5 h-3.5" /> },
    { key: 'memory', label: 'Memory', icon: <Database className="w-3.5 h-3.5" /> },
    { key: 'history', label: 'Logs', icon: <History className="w-3.5 h-3.5" /> },
    { key: 'settings', label: 'Settings', icon: <Settings className="w-3.5 h-3.5" /> },
  ];

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMemKey.trim() || !newMemVal.trim()) return;
    await fridayApi.createMemory({
      category: newMemCat,
      key: newMemKey.trim(),
      value: newMemVal.trim(),
    });
    setNewMemKey('');
    setNewMemVal('');
    onRefreshMemories(memQuery);
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaveNotice('');
    try {
      const payload: Record<string, unknown> = { groq_model: groqModel };
      if (groqKeyInput.trim()) payload.groq_api_key = groqKeyInput.trim();
      if (fishKeyInput.trim()) payload.fish_audio_api_key = fishKeyInput.trim();
      await fridayApi.updateSettings(payload);
      setGroqKeyInput('');
      setFishKeyInput('');
      setSaveNotice('Saved to backend/.env');
      onRefreshSettings();
    } catch (err) {
      setSaveNotice(`Error: ${err instanceof Error ? err.message : 'Save failed'}`);
    } finally {
      setSaving(false);
    }
  };

  const handleTestApis = async () => {
    setTesting(true);
    try {
      const res = await fridayApi.testConnections();
      setTestResult(res);
    } finally {
      setTesting(false);
    }
  };

  return (
    <aside className="surface-card rounded-2xl flex flex-col h-full overflow-hidden">
      {/* Segmented Inspector Header */}
      <div className="p-2 border-b border-white/[0.08] grid grid-cols-4 gap-1 shrink-0 bg-black/30">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl text-xs font-medium whitespace-nowrap transition-colors cursor-pointer ${
              tab === t.key
                ? 'bg-white/10 text-white'
                : 'text-zinc-400 hover:text-zinc-200 hover:bg-white/[0.04]'
            }`}
          >
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        {tab === 'telemetry' && (
          <>
            <div className="space-y-3.5">
              <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                <Cpu className="w-3.5 h-3.5 text-sky-400" /> Hardware Telemetry
              </div>
              {!telemetry ? (
                <p className="text-xs text-zinc-500">Reading laptop sensors...</p>
              ) : (
                <div className="space-y-3.5 p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <BarRow
                    label={`CPU (${telemetry.cpu.cores_logical} Threads)`}
                    valueText={`${telemetry.cpu.percent}%`}
                    percent={telemetry.cpu.percent}
                    barColor="bg-sky-400"
                  />
                  <BarRow
                    label="Memory (RAM)"
                    valueText={`${telemetry.ram.used_gb} / ${telemetry.ram.total_gb} GB`}
                    percent={telemetry.ram.percent}
                    barColor="bg-indigo-400"
                  />
                  <BarRow
                    label={telemetry.gpu.available ? telemetry.gpu.name : 'GPU'}
                    valueText={
                      telemetry.gpu.available
                        ? `${telemetry.gpu.utilization_percent}% · ${telemetry.gpu.temperature_c}°C`
                        : 'Unavailable'
                    }
                    percent={telemetry.gpu.available ? telemetry.gpu.utilization_percent || 0 : 0}
                    barColor={telemetry.gpu.overheating ? 'bg-rose-400' : 'bg-cyan-400'}
                  />
                  {telemetry.gpu.available && (
                    <div className="flex justify-between text-[11px] text-zinc-400 font-mono-tech pt-0.5">
                      <span>VRAM</span>
                      <span>
                        {telemetry.gpu.vram_used_mb} / {telemetry.gpu.vram_total_mb} MB
                      </span>
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-white/[0.06] text-xs">
                    <div className="flex items-center gap-1.5 text-zinc-300">
                      <BatteryCharging className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                      <span>
                        {telemetry.battery.present
                          ? `${telemetry.battery.percent}% ${telemetry.battery.plugged_in ? 'AC' : 'BAT'}`
                          : 'AC Power'}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5 text-zinc-300 justify-end">
                      <HardDrive className="w-3.5 h-3.5 text-sky-400 shrink-0" />
                      <span>{telemetry.disk.free_gb} GB free</span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-[11px] text-zinc-400 pt-1">
                    <span className="flex items-center gap-1">
                      <Network className="w-3 h-3 text-sky-400" /> Network
                    </span>
                    <span className="font-mono-tech">
                      ↑{telemetry.network.upload_kbps} · ↓{telemetry.network.download_kbps} KB/s
                    </span>
                  </div>
                </div>
              )}
            </div>

            <div className="space-y-2">
              <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                <AppWindow className="w-3.5 h-3.5 text-sky-400" /> Active Application
              </div>
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] text-xs text-zinc-200 truncate">
                {telemetry?.active_window?.title || 'Desktop Focus'}
              </div>
            </div>

            <div className="space-y-2">
              <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                Agent Status
              </div>
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-white truncate">{agentActivity.agent}</span>
                  <Badge tone="sky">{agentActivity.status}</Badge>
                </div>
                <p className="text-[11px] text-zinc-400">{agentActivity.detail}</p>
              </div>
            </div>

            {taskPlan.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                  Execution Plan
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  {taskPlan.map((step, i) => (
                    <div key={i} className="flex items-start gap-2 text-xs text-zinc-300">
                      {step.status === 'done' ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      ) : step.status === 'failed' ? (
                        <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />
                      ) : (
                        <span className="w-3.5 h-3.5 rounded-full border border-zinc-600 shrink-0 mt-0.5" />
                      )}
                      <span className={step.status === 'done' ? 'text-zinc-500 line-through' : ''}>{step.step}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}

        {tab === 'memory' && (
          <>
            <input
              value={memQuery}
              onChange={(e) => {
                setMemQuery(e.target.value);
                onRefreshMemories(e.target.value);
              }}
              placeholder="Search saved memories..."
              className="w-full bg-white/[0.04] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:outline-none focus:border-sky-400/60"
            />

            <form
              onSubmit={handleAddMemory}
              className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2.5"
            >
              <div className="text-xs font-medium text-zinc-200 flex items-center gap-1.5">
                <Plus className="w-3.5 h-3.5 text-sky-400" /> Save Persistent Memory
              </div>
              <div className="flex gap-2">
                <select
                  value={newMemCat}
                  onChange={(e) => setNewMemCat(e.target.value)}
                  className="bg-zinc-950 border border-white/10 rounded-lg px-2 py-1.5 text-xs text-zinc-200"
                >
                  <option value="preference">preference</option>
                  <option value="project">project</option>
                  <option value="app">app</option>
                  <option value="shortcut">shortcut</option>
                  <option value="fact">fact</option>
                </select>
                <input
                  value={newMemKey}
                  onChange={(e) => setNewMemKey(e.target.value)}
                  placeholder="Key"
                  className="flex-1 min-w-0 bg-zinc-950 border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-white"
                />
              </div>
              <div className="flex gap-2">
                <input
                  value={newMemVal}
                  onChange={(e) => setNewMemVal(e.target.value)}
                  placeholder="Value"
                  className="flex-1 min-w-0 bg-zinc-950 border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-white"
                />
                <Button type="submit" size="sm">
                  Save
                </Button>
              </div>
            </form>

            <div className="space-y-2">
              {memories.length === 0 ? (
                <p className="text-xs text-zinc-500 text-center py-6">No saved memories yet.</p>
              ) : (
                memories.map((mem) => (
                  <div
                    key={mem.id}
                    className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] flex items-start justify-between gap-2 text-xs"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex items-center gap-2">
                        <Badge tone="sky">{mem.category}</Badge>
                        <span className="font-medium text-zinc-100 truncate">{mem.key}</span>
                      </div>
                      <p className="text-zinc-400 break-words">{mem.value}</p>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await fridayApi.deleteMemory(mem.id);
                        onRefreshMemories(memQuery);
                      }}
                      className="text-zinc-500 hover:text-rose-400 p-1 cursor-pointer"
                      title="Delete memory"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </>
        )}

        {tab === 'history' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-medium uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                <ListChecks className="w-3.5 h-3.5 text-sky-400" /> Tool Execution Log ({actions.length})
              </span>
              <button
                type="button"
                onClick={onClearConversation}
                className="text-xs text-rose-400 hover:text-rose-300 flex items-center gap-1 cursor-pointer"
              >
                <Trash2 className="w-3 h-3" /> Clear Chat
              </button>
            </div>

            {actions.length === 0 ? (
              <p className="text-xs text-zinc-500 text-center py-6">No tools executed yet.</p>
            ) : (
              <div className="space-y-2">
                {actions.map((act) => (
                  <div key={act.id} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono-tech text-sky-300 truncate">{act.tool_name}</span>
                      <span className={act.success ? 'text-emerald-400' : 'text-rose-400'}>
                        {act.success ? 'OK' : 'ERR'} · {act.duration_ms}ms
                      </span>
                    </div>
                    <p className="text-zinc-400 text-[11px] line-clamp-2">{act.outcome}</p>
                  </div>
                ))}
              </div>
            )}

            <div className="pt-2 border-t border-white/[0.06] space-y-2">
              <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                Recent Messages ({messages.length})
              </div>
              {messages.slice(-8).map((m) => (
                <div key={m.id} className="p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.05] text-xs">
                  <div className="text-[10px] font-mono-tech text-zinc-500 uppercase mb-0.5">
                    {m.role} {m.intent ? `· ${m.intent}` : ''}
                  </div>
                  <p className="text-zinc-300 line-clamp-2">{m.content}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === 'settings' && (
          <div className="space-y-4">
            <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-white flex items-center gap-1.5">
                  <KeyRound className="w-3.5 h-3.5 text-sky-400" /> API Connections
                </span>
                <Button type="button" variant="outline" size="sm" onClick={handleTestApis} disabled={testing}>
                  <RefreshCw className={`w-3 h-3 ${testing ? 'animate-spin' : ''}`} />
                  Test APIs
                </Button>
              </div>
              <div className="space-y-1 text-[11px] font-mono-tech">
                <div className="flex justify-between text-zinc-400">
                  <span>GROQ:</span>
                  <span className={settings?.groq_configured ? 'text-emerald-400' : 'text-amber-400'}>
                    {settings?.groq_key_preview || 'Not configured'}
                  </span>
                </div>
                <div className="flex justify-between text-zinc-400">
                  <span>FISH AUDIO:</span>
                  <span className={settings?.fish_audio_configured ? 'text-emerald-400' : 'text-amber-400'}>
                    {settings?.fish_audio_key_preview || 'Not configured'}
                  </span>
                </div>
              </div>
              {testResult && (
                <div className="pt-2 border-t border-white/[0.06] space-y-1 text-xs">
                  <div className="flex items-center gap-1.5">
                    {testResult.groq?.connected ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                    )}
                    <span className="text-zinc-200 truncate">
                      Groq: {testResult.groq?.connected ? `OK (${testResult.groq.latency_ms}ms)` : testResult.groq?.error}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {testResult.fish_audio?.connected ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                    )}
                    <span className="text-zinc-200 truncate">
                      Fish: {testResult.fish_audio?.connected ? `OK (${testResult.fish_audio.latency_ms}ms)` : testResult.fish_audio?.error}
                    </span>
                  </div>
                </div>
              )}
            </div>

            <form onSubmit={handleSaveSettings} className="space-y-2.5 text-xs">
              <input
                type="password"
                value={groqKeyInput}
                onChange={(e) => setGroqKeyInput(e.target.value)}
                placeholder="Update GROQ_API_KEY (optional)"
                className="w-full bg-zinc-950 border border-white/10 rounded-xl px-3 py-2 text-xs text-white"
              />
              <input
                type="password"
                value={fishKeyInput}
                onChange={(e) => setFishKeyInput(e.target.value)}
                placeholder="Update FISH_AUDIO_API_KEY (optional)"
                className="w-full bg-zinc-950 border border-white/10 rounded-xl px-3 py-2 text-xs text-white"
              />
              <div>
                <label className="block text-zinc-400 text-[11px] mb-1 flex items-center gap-1">
                  <Brain className="w-3 h-3 text-sky-400" /> Groq Model
                </label>
                <select
                  value={groqModel}
                  onChange={(e) => setGroqModel(e.target.value)}
                  className="w-full bg-zinc-950 border border-white/10 rounded-xl px-3 py-2 text-xs text-white"
                >
                  <option value="openai/gpt-oss-120b">openai/gpt-oss-120b</option>
                  <option value="openai/gpt-oss-20b">openai/gpt-oss-20b</option>
                  <option value="qwen/qwen3.8-27b">qwen/qwen3.8-27b</option>
                </select>
              </div>
              <Button type="submit" className="w-full" disabled={saving}>
                {saving ? 'Saving...' : 'Save Settings'}
              </Button>
              {saveNotice && <p className="text-xs text-sky-300">{saveNotice}</p>}
            </form>

            {settings && (
              <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-3 text-xs">
                <div className="font-medium text-white flex items-center gap-1.5">
                  <Volume2 className="w-3.5 h-3.5 text-sky-400" /> Voice &amp; Privacy
                </div>
                <label className="flex items-center justify-between text-zinc-300">
                  <span>Speak Responses</span>
                  <input
                    type="checkbox"
                    checked={settings.tts_enabled}
                    onChange={async (e) => {
                      await fridayApi.updateSettings({ tts_enabled: e.target.checked });
                      onRefreshSettings();
                    }}
                  />
                </label>
                <label className="flex items-center justify-between text-zinc-300">
                  <span>Screen Awareness</span>
                  <input
                    type="checkbox"
                    checked={settings.screen_awareness_authorized}
                    onChange={async (e) => {
                      await fridayApi.updateSettings({ screen_awareness_authorized: e.target.checked });
                      onRefreshSettings();
                    }}
                  />
                </label>
                <div>
                  <div className="flex justify-between text-[11px] text-zinc-400">
                    <span>Speech Speed</span>
                    <span>{settings.tts_speed.toFixed(1)}x</span>
                  </div>
                  <input
                    type="range"
                    min="0.7"
                    max="1.5"
                    step="0.1"
                    value={settings.tts_speed}
                    onChange={async (e) => {
                      await fridayApi.updateSettings({ tts_speed: parseFloat(e.target.value) });
                      onRefreshSettings();
                    }}
                    className="w-full accent-sky-400"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-[11px] text-zinc-400">
                    <span>Volume</span>
                    <span>{Math.round(settings.tts_volume * 100)}%</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    value={settings.tts_volume}
                    onChange={async (e) => {
                      await fridayApi.updateSettings({ tts_volume: parseFloat(e.target.value) });
                      onRefreshSettings();
                    }}
                    className="w-full accent-sky-400"
                  />
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
};
