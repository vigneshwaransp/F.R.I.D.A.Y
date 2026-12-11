import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  Mic,
  MicOff,
  OctagonAlert,
  Radio,
  RefreshCw,
  Send,
  Settings,
  Volume2,
  VolumeX,
  X,
  XCircle,
} from 'lucide-react';
import { ApprovalModal } from '@/components/ApprovalModal';
import { FormattedText } from '@/components/FormattedText';
import { SiriWave, type SiriWaveVariant } from '@/components/ui/siri-wave';
import { useFridaySocket } from '@/hooks/useFridaySocket';
import { fridayApi } from '@/services/api';
import type { ChatMessage, FridaySettings, VoiceMode } from '@/types/friday';

export const Dashboard: React.FC = () => {
  const [settings, setSettings] = useState<FridaySettings | null>(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [pttActive, setPttActive] = useState(false);
  const [shaderOverride, setShaderOverride] = useState<'auto' | SiriWaveVariant>('auto');
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{
    nvidia?: { connected: boolean; model: string; latency_ms?: number; error?: string };
    groq?: { connected: boolean; model: string; latency_ms?: number; error?: string };
    fish_audio?: { connected: boolean; model: string; voice_id: string; latency_ms?: number; error?: string };
  } | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const responseEndRef = useRef<HTMLDivElement | null>(null);

  const {
    wsConnected,
    assistantState,
    setAssistantState,
    streamingText,
    voiceStatus,
    pendingApproval,
    setPendingApproval,
    liveMessages,
    setLiveMessages,
  } = useFridaySocket();

  const loadInitial = useCallback(async () => {
    try {
      const [conv, cfg] = await Promise.all([
        fridayApi.getConversation(),
        fridayApi.getSettings(),
      ]);
      setLiveMessages(
        (conv.messages || []).map((m) => ({
          id: String(m.id),
          role: m.role as 'user' | 'assistant' | 'system',
          content: m.content,
          intent: m.intent,
          timestamp: m.created_at,
        }))
      );
      setSettings(cfg);
    } catch {
      // backend still connecting
    }
  }, [setLiveMessages]);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  useEffect(() => {
    responseEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [liveMessages, streamingText]);

  const handleSendCommand = async (textToSend?: string) => {
    const cmd = (textToSend ?? input).trim();
    if (!cmd || sending) return;

    if (!textToSend) setInput('');
    const userMsg: ChatMessage = {
      id: `usr-${Date.now()}`,
      role: 'user',
      content: cmd,
      timestamp: new Date().toISOString(),
    };
    setLiveMessages((prev) => [...prev, userMsg]);
    setSending(true);
    setAssistantState('thinking');

    try {
      await fridayApi.sendCommand(cmd, settings?.tts_enabled ?? true);
    } catch (err) {
      setLiveMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: 'assistant',
          content: `Connection error: ${err instanceof Error ? err.message : 'Backend unavailable'}`,
          timestamp: new Date().toISOString(),
        },
      ]);
      setAssistantState('idle');
    } finally {
      setSending(false);
    }
  };

  const handleEmergencyStop = async () => {
    await fridayApi.emergencyStop();
    setSending(false);
    setPttActive(false);
    setAssistantState('stopped');
  };

  const handleVoiceModeChange = async (mode: VoiceMode) => {
    await fridayApi.setVoiceMode(mode);
    const cfg = await fridayApi.getSettings();
    setSettings(cfg);
  };

  const handlePrivacyToggle = async () => {
    const nextMuted = !(voiceStatus?.privacy_muted ?? false);
    await fridayApi.setPrivacyMute(nextMuted);
  };

  const handlePttToggle = async () => {
    if (!pttActive) {
      if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
        try {
          const stream = await navigator.mediaDevices.getUserMedia({
            audio: {
              echoCancellation: true,
              noiseSuppression: true,
              autoGainControl: true,
              channelCount: 1,
            },
          });
          const recorder = new MediaRecorder(stream);
          audioChunksRef.current = [];
          recorder.ondataavailable = (e) => {
            if (e.data.size > 0) audioChunksRef.current.push(e.data);
          };
          recorder.onstop = async () => {
            stream.getTracks().forEach((t) => t.stop());
            const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || 'audio/webm' });
            setAssistantState('thinking');
            const res = await fridayApi.uploadVoiceAudio(blob);
            if (!res?.text) setAssistantState('idle');
          };
          mediaRecorderRef.current = recorder;
          recorder.start();
          setPttActive(true);
          setAssistantState('listening');
          return;
        } catch {
          // fallback to backend sounddevice mic
        }
      }

      const res = await fridayApi.startPtt();
      if (res.recording) {
        setPttActive(true);
        setAssistantState('listening');
      }
    } else {
      setPttActive(false);
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
        mediaRecorderRef.current = null;
        return;
      }
      setAssistantState('thinking');
      const res = await fridayApi.stopPtt();
      if (res.text) {
        setLiveMessages((prev) => [
          ...prev,
          { id: `ptt-${Date.now()}`, role: 'user', content: res.text, timestamp: new Date().toISOString() },
        ]);
      } else {
        setAssistantState('idle');
      }
    }
  };

  const currentVoiceMode: VoiceMode = voiceStatus?.mode || settings?.voice_mode || 'wake_word';
  const micMuted = voiceStatus?.privacy_muted ?? false;

  const activeShader: SiriWaveVariant =
    shaderOverride !== 'auto'
      ? shaderOverride
      : assistantState === 'listening' || assistantState === 'speaking'
      ? 'wave'
      : 'fluid-dots';

  const statusLabel: Record<string, string> = {
    idle: currentVoiceMode === 'wake_word' ? 'SAY "HEY FRIDAY"' : 'READY',
    listening: 'LISTENING',
    thinking: 'THINKING',
    speaking: 'SPEAKING',
    stopped: 'STOPPED',
  };

  return (
    <div className="h-screen w-screen bg-black text-white flex flex-col overflow-hidden select-none">
      {/* Ultra-Minimal Floating Top Bar */}
      <header className="px-7 pt-5 pb-3 flex items-center justify-between shrink-0 z-10">
        <div className="flex items-center gap-3">
          <span
            className={`w-2 h-2 rounded-full ${
              wsConnected ? 'bg-white' : 'bg-zinc-600 animate-pulse'
            }`}
          />
          <span className="font-display text-xs tracking-[0.28em] font-semibold text-white uppercase">
            F.R.I.D.A.Y.
          </span>
          <span className="font-mono-tech text-[10px] tracking-[0.2em] text-zinc-500 uppercase">
            {statusLabel[assistantState] || 'READY'}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <div className="hidden sm:flex items-center border border-white/10 rounded-full p-0.5 text-[10px] font-mono-tech uppercase">
            {(['auto', 'wave', 'fluid-dots'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setShaderOverride(m)}
                className={`px-2.5 py-1 rounded-full transition-colors cursor-pointer ${
                  shaderOverride === m ? 'bg-white text-black font-semibold' : 'text-zinc-500 hover:text-white'
                }`}
              >
                {m === 'fluid-dots' ? 'Dots' : m}
              </button>
            ))}
          </div>

          <select
            value={currentVoiceMode}
            onChange={(e) => handleVoiceModeChange(e.target.value as VoiceMode)}
            aria-label="Voice mode"
            className="bg-black border border-white/15 rounded-full px-3 py-1 text-[11px] text-zinc-300 focus:outline-none cursor-pointer"
          >
            <option value="wake_word">Wake: &ldquo;Hey Friday&rdquo;</option>
            <option value="continuous">Continuous</option>
            <option value="push_to_talk">Push-to-Talk</option>
            <option value="text_only">Text Only</option>
          </select>

          <button
            type="button"
            onClick={handlePrivacyToggle}
            title={micMuted ? 'Microphone Muted' : 'Microphone Active'}
            className={`p-2 rounded-full border transition-colors cursor-pointer ${
              micMuted
                ? 'border-white/40 bg-white text-black'
                : 'border-white/15 text-zinc-300 hover:border-white/40 hover:text-white'
            }`}
          >
            {micMuted ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
          </button>

          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            title="Voice & API Settings"
            className="p-2 rounded-full border border-white/15 text-zinc-300 hover:border-white/40 hover:text-white transition-colors cursor-pointer"
          >
            <Settings className="w-3.5 h-3.5" />
          </button>
        </div>
      </header>

      {/* Split Studio Stage: SiriWave Left · Stylish Black & White Response Right */}
      <main className="flex-1 min-h-0 grid grid-cols-1 md:grid-cols-12 gap-6 px-7 pb-6 pt-2">
        {/* LEFT: Pure SiriWave Stage */}
        <section className="md:col-span-5 flex flex-col items-center justify-center min-h-0">
          <button
            type="button"
            onClick={() => {
              if (assistantState === 'speaking') {
                fridayApi.interruptSpeech();
              } else {
                handlePttToggle();
              }
            }}
            title="Click to speak or interrupt"
            className="cursor-pointer focus:outline-none transition-transform active:scale-[0.98]"
          >
            <SiriWave
              variant={activeShader}
              size={340}
              renderScale={1}
              className="bg-black rounded-full"
            />
          </button>
          <span className="mt-4 font-mono-tech text-[10px] tracking-[0.28em] text-zinc-500 uppercase">
            {pttActive
              ? 'RECORDING · CLICK TO SEND'
              : assistantState === 'speaking'
              ? 'SPEAKING · CLICK TO INTERRUPT'
              : statusLabel[assistantState] || 'READY'}
          </span>
        </section>

        {/* RIGHT: Stylish Black & White Response Stream + Command Pill */}
        <section className="md:col-span-7 flex flex-col min-h-0 justify-between">
          <div className="flex-1 min-h-0 overflow-y-auto pr-2 space-y-6 select-text flex flex-col justify-end">
            {liveMessages.length === 0 && !streamingText ? (
              <div className="my-auto text-left space-y-2 max-w-xl">
                <p className="font-display text-3xl sm:text-4xl font-light tracking-tight text-white">
                  Good evening.
                </p>
                <p className="text-base font-light text-zinc-400">
                  Say <span className="text-white font-normal">&ldquo;Hey Friday&rdquo;</span> or command anything on your system.
                </p>
              </div>
            ) : (
              <div className="space-y-6 py-2">
                {liveMessages.slice(-10).map((msg) => (
                  <div
                    key={msg.id}
                    className={`border-l pl-4 transition-opacity ${
                      msg.role === 'user' ? 'border-zinc-700' : 'border-white/60'
                    }`}
                  >
                    <div className="font-mono-tech text-[10px] uppercase tracking-[0.2em] text-zinc-500 mb-1.5">
                      {msg.role === 'user' ? 'You' : 'F.R.I.D.A.Y.'}
                    </div>

                    {msg.role === 'user' ? (
                      <p className="text-sm font-light text-zinc-400">{msg.content}</p>
                    ) : (
                      <div className="space-y-2.5">
                        <div className="text-lg sm:text-xl font-light text-white tracking-tight leading-relaxed">
                          <FormattedText text={msg.content} />
                        </div>

                        {msg.tools && msg.tools.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-0.5">
                            {msg.tools.map((t, idx) => (
                              <span
                                key={idx}
                                className="px-2.5 py-0.5 rounded-full border border-white/15 font-mono-tech text-[10px] uppercase tracking-wider text-zinc-400"
                              >
                                {t.tool}
                              </span>
                            ))}
                          </div>
                        )}

                        {msg.screenshotUrl && (
                          <img
                            src={msg.screenshotUrl}
                            alt="Captured screen"
                            className="mt-2 rounded-xl border border-white/15 max-h-48 object-contain grayscale contrast-125"
                          />
                        )}
                      </div>
                    )}
                  </div>
                ))}

                {streamingText && (
                  <div className="border-l border-white pl-4">
                    <div className="font-mono-tech text-[10px] uppercase tracking-[0.2em] text-zinc-400 mb-1.5">
                      F.R.I.D.A.Y. · STREAMING
                    </div>
                    <div className="text-lg sm:text-xl font-light text-white tracking-tight leading-relaxed">
                      <FormattedText text={streamingText} />
                    </div>
                  </div>
                )}
              </div>
            )}
            <div ref={responseEndRef} />
          </div>

          {/* Minimal Monochrome Command Pill */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSendCommand();
            }}
            className="mt-4 flex items-center gap-2 rounded-full border border-white/15 bg-zinc-950/90 px-3 py-1.5 focus-within:border-white/45 transition-colors shrink-0"
          >
            <button
              type="button"
              onClick={handlePttToggle}
              className={`px-3 py-1.5 rounded-full text-xs font-medium flex items-center gap-1.5 transition-all cursor-pointer shrink-0 ${
                pttActive
                  ? 'bg-white text-black animate-pulse'
                  : 'text-zinc-300 hover:text-white border border-white/10'
              }`}
            >
              <Radio className="w-3.5 h-3.5" />
              <span>{pttActive ? 'Listening' : 'Speak'}</span>
            </button>

            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Command F.R.I.D.A.Y. (apps, files, web, audio, system)..."
              className="flex-1 min-w-0 bg-transparent px-2 py-1.5 text-sm text-white placeholder:text-zinc-600 focus:outline-none"
            />

            {assistantState === 'speaking' && (
              <button
                type="button"
                onClick={() => fridayApi.interruptSpeech()}
                title="Interrupt speech"
                className="p-2 rounded-full border border-white/15 text-zinc-300 hover:text-white cursor-pointer shrink-0"
              >
                <VolumeX className="w-3.5 h-3.5" />
              </button>
            )}

            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="px-4 py-1.5 rounded-full bg-white text-black hover:bg-zinc-200 font-medium text-xs flex items-center gap-1.5 disabled:opacity-30 cursor-pointer shrink-0 transition-colors"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{sending ? '...' : 'Send'}</span>
            </button>

            <button
              type="button"
              onClick={handleEmergencyStop}
              title="Emergency Stop"
              className="p-2 rounded-full border border-white/15 text-zinc-400 hover:bg-white hover:text-black transition-colors cursor-pointer shrink-0"
            >
              <OctagonAlert className="w-3.5 h-3.5" />
            </button>
          </form>
        </section>
      </main>

      {/* Minimal Monochrome Settings Overlay (Hidden unless opened) */}
      {settingsOpen && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-zinc-950 border border-white/15 p-5 space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm tracking-widest uppercase text-white">
                System &amp; Voice Settings
              </span>
              <button
                type="button"
                onClick={() => setSettingsOpen(false)}
                className="text-zinc-400 hover:text-white cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-3 rounded-xl bg-black border border-white/10 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-zinc-400">API Status</span>
                <button
                  type="button"
                  onClick={async () => {
                    setTesting(true);
                    try {
                      setTestResult(await fridayApi.testConnections());
                    } finally {
                      setTesting(false);
                    }
                  }}
                  className="px-2.5 py-1 rounded-full border border-white/20 text-white hover:bg-white hover:text-black flex items-center gap-1 cursor-pointer"
                >
                  <RefreshCw className={`w-3 h-3 ${testing ? 'animate-spin' : ''}`} />
                  Test APIs
                </button>
              </div>
              <div className="font-mono-tech text-[11px] space-y-1 text-zinc-300">
                <div className="flex justify-between">
                  <span>NVIDIA NIM:</span>
                  <span>{settings?.nvidia_key_preview || 'Not configured'}</span>
                </div>
                <div className="flex justify-between">
                  <span>GROQ (STT):</span>
                  <span>{settings?.groq_stt_model || 'whisper-large-v3'}</span>
                </div>
                <div className="flex justify-between">
                  <span>FISH AUDIO:</span>
                  <span>{settings?.fish_audio_key_preview || 'Not configured'}</span>
                </div>
              </div>
              {testResult && (
                <div className="pt-2 border-t border-white/10 space-y-1">
                  {testResult.nvidia && (
                    <div className="flex items-center gap-1.5">
                      {testResult.nvidia.connected ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-white shrink-0" />
                      ) : (
                        <XCircle className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
                      )}
                      <span>
                        NVIDIA: {testResult.nvidia.connected ? `${testResult.nvidia.latency_ms}ms (${testResult.nvidia.model})` : testResult.nvidia.error}
                      </span>
                    </div>
                  )}
                  <div className="flex items-center gap-1.5">
                    {testResult.groq?.connected ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-white shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
                    )}
                    <span>Groq: {testResult.groq?.connected ? `${testResult.groq.latency_ms}ms` : testResult.groq?.error}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {testResult.fish_audio?.connected ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-white shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
                    )}
                    <span>
                      Fish: {testResult.fish_audio?.connected ? `${testResult.fish_audio.latency_ms}ms` : testResult.fish_audio?.error}
                    </span>
                  </div>
                </div>
              )}
            </div>

            {settings && (
              <div className="space-y-3">
                <label className="flex items-center justify-between text-zinc-300">
                  <span className="flex items-center gap-1.5">
                    <Volume2 className="w-3.5 h-3.5" /> Spoken Replies (Fish Audio)
                  </span>
                  <input
                    type="checkbox"
                    checked={settings.tts_enabled}
                    onChange={async (e) => {
                      await fridayApi.updateSettings({ tts_enabled: e.target.checked });
                      setSettings(await fridayApi.getSettings());
                    }}
                  />
                </label>
                <div>
                  <div className="flex justify-between text-zinc-400 mb-1">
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
                      setSettings(await fridayApi.getSettings());
                    }}
                    className="w-full accent-white"
                  />
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={async () => {
                await fridayApi.clearConversation();
                setLiveMessages([]);
                setSettingsOpen(false);
              }}
              className="w-full py-2 rounded-full border border-white/15 text-zinc-400 hover:text-white hover:border-white/40 cursor-pointer"
            >
              Clear Conversation History
            </button>
          </div>
        </div>
      )}

      <ApprovalModal
        approval={pendingApproval}
        onDecision={async (id, approved) => {
          await fridayApi.resolveApproval(id, approved);
          setPendingApproval(null);
        }}
      />
    </div>
  );
};
