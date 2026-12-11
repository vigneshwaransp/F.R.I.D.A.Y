import React, { useState } from 'react';
import {
  Brain,
  CheckCircle2,
  Database,
  History,
  KeyRound,
  ListChecks,
  Plus,
  RefreshCw,
  Settings,
  Trash2,
  Volume2,
  XCircle,
} from 'lucide-react';
import type { ActionLogItem, ChatMessage, FridaySettings, MemoryItem } from '../types/friday';
import { fridayApi } from '../services/api';

interface LeftPanelProps {
  messages: ChatMessage[];
  memories: MemoryItem[];
  actions: ActionLogItem[];
  settings: FridaySettings | null;
  onClearConversation: () => void;
  onRefreshMemories: (query?: string) => void;
  onRefreshSettings: () => void;
}

type TabKey = 'history' | 'memory' | 'tasks' | 'settings';

export const LeftPanel: React.FC<LeftPanelProps> = ({
  messages,
  memories,
  actions,
  settings,
  onClearConversation,
  onRefreshMemories,
  onRefreshSettings,
}) => {
  const [tab, setTab] = useState<TabKey>('history');
  const [memQuery, setMemQuery] = useState('');
  const [newMemCat, setNewMemCat] = useState('preference');
  const [newMemKey, setNewMemKey] = useState('');
  const [newMemVal, setNewMemVal] = useState('');

  const [groqKeyInput, setGroqKeyInput] = useState('');
  const [fishKeyInput, setFishKeyInput] = useState('');
  const [groqModel, setGroqModel] = useState(settings?.groq_model || 'openai/gpt-oss-120b');
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testResult, setTestResult] = useState<{
    groq?: { connected: boolean; model: string; latency_ms?: number; error?: string };
    fish_audio?: { connected: boolean; model: string; voice_id: string; latency_ms?: number; error?: string };
  } | null>(null);
  const [saveNotice, setSaveNotice] = useState('');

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

  const handleDeleteMemory = async (id: number) => {
    await fridayApi.deleteMemory(id);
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
      setSaveNotice('Saved securely to backend/.env');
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

  const tabs: Array<{ key: TabKey; label: string; icon: React.ReactNode }> = [
    { key: 'history', label: 'Logs', icon: <History className="w-3.5 h-3.5 shrink-0" /> },
    { key: 'memory', label: 'Memory', icon: <Database className="w-3.5 h-3.5 shrink-0" /> },
    { key: 'tasks', label: 'Tasks', icon: <ListChecks className="w-3.5 h-3.5 shrink-0" /> },
    { key: 'settings', label: 'API', icon: <Settings className="w-3.5 h-3.5 shrink-0" /> },
  ];

  return (
    <aside className="stark-panel rounded-2xl flex flex-col h-full overflow-hidden">
      {/* Clean non-clipping tab bar */}
      <div className="p-1.5 border-b border-cyan-500/15 bg-slate-950/60 grid grid-cols-4 gap-1 shrink-0">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`flex items-center justify-center gap-1 py-2 px-1 rounded-xl text-[11px] font-medium whitespace-nowrap transition-all cursor-pointer ${
              tab === t.key
                ? 'text-cyan-200 bg-cyan-500/15 border border-cyan-400/35 shadow-[0_0_16px_rgba(34,211,238,0.14)]'
                : 'text-slate-400 hover:text-slate-200 border border-transparent'
            }`}
          >
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
        {tab === 'history' && (
          <>
            <div className="flex items-center justify-between px-0.5">
              <span className="text-[10px] font-mono-tech uppercase tracking-[0.16em] text-cyan-300/80">
                Session Archive ({messages.length})
              </span>
              <button
                type="button"
                onClick={onClearConversation}
                className="text-[11px] text-rose-400 hover:text-rose-300 flex items-center gap-1 cursor-pointer"
              >
                <Trash2 className="w-3 h-3" /> Clear
              </button>
            </div>
            {messages.length === 0 ? (
              <div className="text-xs text-slate-500 text-center py-10">
                Session log is clear.
              </div>
            ) : (
              <div className="space-y-2">
                {messages.slice(-24).map((m) => (
                  <div
                    key={m.id}
                    className={`p-2.5 rounded-xl text-xs border transition-colors ${
                      m.role === 'user'
                        ? 'bg-slate-900/65 border-slate-700/50 text-slate-200'
                        : 'bg-cyan-950/25 border-cyan-500/20 border-l-2 border-l-cyan-400 text-cyan-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-[10px] font-mono-tech text-slate-400 mb-1">
                      <span className="uppercase font-semibold text-slate-300">
                        {m.role === 'user' ? 'User' : 'F.R.I.D.A.Y.'}
                      </span>
                      {m.intent && (
                        <span className="text-cyan-400/80 truncate max-w-[110px]">{m.intent}</span>
                      )}
                    </div>
                    <p className="line-clamp-3 leading-relaxed text-[11.5px]">{m.content}</p>
                  </div>
                ))}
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
              placeholder="Search persistent memory..."
              className="w-full bg-slate-950/80 border border-cyan-500/20 rounded-xl px-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-400"
            />

            <form onSubmit={handleAddMemory} className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800 space-y-2">
              <div className="text-[10px] font-mono-tech uppercase tracking-wider text-cyan-300 flex items-center gap-1">
                <Plus className="w-3 h-3" /> Store Approved Memory
              </div>
              <div className="flex gap-1.5">
                <select
                  value={newMemCat}
                  onChange={(e) => setNewMemCat(e.target.value)}
                  className="bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 text-[11px] text-slate-200"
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
                  className="flex-1 min-w-0 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 text-[11px] text-slate-100"
                />
              </div>
              <div className="flex gap-1.5">
                <input
                  value={newMemVal}
                  onChange={(e) => setNewMemVal(e.target.value)}
                  placeholder="Value"
                  className="flex-1 min-w-0 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 text-[11px] text-slate-100"
                />
                <button
                  type="submit"
                  className="px-2.5 py-1 rounded-lg bg-cyan-500/20 border border-cyan-400/40 text-cyan-200 text-[11px] hover:bg-cyan-500/30 cursor-pointer shrink-0"
                >
                  Save
                </button>
              </div>
            </form>

            <div className="space-y-2">
              {memories.length === 0 ? (
                <div className="text-xs text-slate-500 text-center py-6">No saved memories.</div>
              ) : (
                memories.map((mem) => (
                  <div
                    key={mem.id}
                    className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800/90 text-xs flex items-start justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 font-mono-tech text-[10px]">
                          {mem.category}
                        </span>
                        <span className="font-medium text-slate-200 truncate">{mem.key}</span>
                      </div>
                      <p className="text-slate-400 mt-1 break-words text-[11px]">{mem.value}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDeleteMemory(mem.id)}
                      className="text-slate-500 hover:text-rose-400 p-1 cursor-pointer shrink-0"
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

        {tab === 'tasks' && (
          <div className="space-y-2">
            <div className="text-[10px] font-mono-tech uppercase tracking-[0.16em] text-cyan-300/80">
              Automation Audit Log
            </div>
            {actions.length === 0 ? (
              <div className="text-xs text-slate-500 text-center py-8">No desktop tasks executed yet.</div>
            ) : (
              actions.map((act) => (
                <div key={act.id} className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-tech text-cyan-300 truncate">{act.tool_name}</span>
                    <span className={`font-mono-tech text-[10px] shrink-0 ${act.success ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {act.success ? 'OK' : 'ERR'} · {act.duration_ms}ms
                    </span>
                  </div>
                  <p className="text-slate-400 text-[11px] mt-1 line-clamp-2">{act.outcome}</p>
                </div>
              ))
            )}
          </div>
        )}

        {tab === 'settings' && (
          <div className="space-y-3.5">
            <div className="p-3 rounded-xl bg-slate-900/70 border border-cyan-500/20 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold text-cyan-300 flex items-center gap-1.5">
                  <KeyRound className="w-3.5 h-3.5 shrink-0" /> Credentials
                </span>
                <button
                  type="button"
                  onClick={handleTestApis}
                  disabled={testing}
                  className="px-2.5 py-1 rounded-lg bg-cyan-500/20 border border-cyan-400/40 text-cyan-200 text-[11px] flex items-center gap-1 hover:bg-cyan-500/30 disabled:opacity-50 cursor-pointer shrink-0"
                >
                  <RefreshCw className={`w-3 h-3 ${testing ? 'animate-spin' : ''}`} />
                  Test APIs
                </button>
              </div>

              <div className="text-[10.5px] space-y-1 font-mono-tech">
                <div className="flex justify-between gap-2 text-slate-300">
                  <span>GROQ:</span>
                  <span className={`truncate ${settings?.groq_configured ? 'text-emerald-400' : 'text-amber-400'}`}>
                    {settings?.groq_key_preview || 'Not configured'}
                  </span>
                </div>
                <div className="flex justify-between gap-2 text-slate-300">
                  <span>FISH:</span>
                  <span className={`truncate ${settings?.fish_audio_configured ? 'text-emerald-400' : 'text-amber-400'}`}>
                    {settings?.fish_audio_key_preview || 'Not configured'}
                  </span>
                </div>
              </div>

              {testResult && (
                <div className="mt-2 pt-2 border-t border-slate-800 space-y-1.5 text-[11px]">
                  <div className="flex items-center gap-1.5">
                    {testResult.groq?.connected ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                    )}
                    <span className="text-slate-200 truncate">
                      Groq: {testResult.groq?.connected ? `${testResult.groq.latency_ms}ms` : testResult.groq?.error}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {testResult.fish_audio?.connected ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                    )}
                    <span className="text-slate-200 truncate">
                      Fish: {testResult.fish_audio?.connected ? `${testResult.fish_audio.latency_ms}ms` : testResult.fish_audio?.error}
                    </span>
                  </div>
                </div>
              )}
            </div>

            <form onSubmit={handleSaveSettings} className="space-y-2 text-xs">
              <input
                type="password"
                value={groqKeyInput}
                onChange={(e) => setGroqKeyInput(e.target.value)}
                placeholder="New GROQ_API_KEY (optional)"
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-100"
              />
              <input
                type="password"
                value={fishKeyInput}
                onChange={(e) => setFishKeyInput(e.target.value)}
                placeholder="New FISH_AUDIO_API_KEY (optional)"
                className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-100"
              />
              <div>
                <label className="block text-slate-400 text-[10.5px] mb-1 flex items-center gap-1">
                  <Brain className="w-3 h-3 text-cyan-400" /> Groq Reasoning Model
                </label>
                <select
                  value={groqModel}
                  onChange={(e) => setGroqModel(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-100"
                >
                  <option value="openai/gpt-oss-120b">openai/gpt-oss-120b</option>
                  <option value="openai/gpt-oss-20b">openai/gpt-oss-20b</option>
                  <option value="qwen/qwen3.8-27b">qwen/qwen3.8-27b</option>
                </select>
              </div>
              <button
                type="submit"
                disabled={saving}
                className="w-full py-2 rounded-lg bg-cyan-500/20 border border-cyan-400/40 text-cyan-200 font-medium hover:bg-cyan-500/30 cursor-pointer"
              >
                {saving ? 'Saving...' : 'Save Configuration'}
              </button>
              {saveNotice && <p className="text-[11px] text-cyan-300">{saveNotice}</p>}
            </form>

            {settings && (
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 space-y-2.5 text-xs">
                <div className="font-semibold text-slate-200 flex items-center gap-1.5 text-[11px]">
                  <Volume2 className="w-3.5 h-3.5 text-cyan-400" /> Voice &amp; Privacy
                </div>
                <label className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-300">Speak Responses</span>
                  <input
                    type="checkbox"
                    checked={settings.tts_enabled}
                    onChange={async (e) => {
                      await fridayApi.updateSettings({ tts_enabled: e.target.checked });
                      onRefreshSettings();
                    }}
                  />
                </label>
                <label className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-300">Screen Awareness</span>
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
                  <div className="flex justify-between text-[10.5px] text-slate-400">
                    <span>Speed</span>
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
                    className="w-full accent-cyan-400"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-[10.5px] text-slate-400">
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
                    className="w-full accent-cyan-400"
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
