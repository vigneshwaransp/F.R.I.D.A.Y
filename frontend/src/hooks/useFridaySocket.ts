import { useEffect, useRef, useState } from 'react';
import type {
  AssistantState,
  ChatMessage,
  PendingApproval,
  PlanStep,
  SystemTelemetry,
  VoiceStatus,
} from '../types/friday';

export function useFridaySocket(onActionDone?: () => void) {
  const [wsConnected, setWsConnected] = useState(false);
  const [assistantState, setAssistantState] = useState<AssistantState>('idle');
  const [audioLevel, setAudioLevel] = useState(0);
  const [streamingText, setStreamingText] = useState('');
  const [telemetry, setTelemetry] = useState<SystemTelemetry | null>(null);
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatus | null>(null);
  const [agentActivity, setAgentActivity] = useState({
    agent: 'Main Orchestrator Agent',
    status: 'idle',
    detail: 'Standing by',
  });
  const [taskPlan, setTaskPlan] = useState<PlanStep[]>([]);
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);
  const [liveMessages, setLiveMessages] = useState<ChatMessage[]>([]);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let closedByUser = false;
    let reconnectTimer: number | undefined;

    const connect = () => {
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${proto}//${window.location.host}/ws`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (!closedByUser) {
          reconnectTimer = window.setTimeout(connect, 2000);
        }
      };

      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          switch (data.type) {
            case 'connected':
              if (data.voice) setVoiceStatus(data.voice);
              break;
            case 'system_telemetry':
              setTelemetry(data.data);
              break;
            case 'mic_status':
              setVoiceStatus(data);
              break;
            case 'audio_level':
              setAudioLevel(data.level || 0);
              if (data.listening) setAssistantState('listening');
              break;
            case 'voice_state':
              setAssistantState(data.speaking ? 'speaking' : 'idle');
              break;
            case 'wake_triggered':
              setAssistantState('listening');
              setLiveMessages((prev) => [
                ...prev,
                {
                  id: `wake-${Date.now()}`,
                  role: 'assistant',
                  content: data.reply || "Yes, I'm listening.",
                  intent: 'wake_word',
                  timestamp: new Date().toISOString(),
                },
              ]);
              break;
            case 'user_voice_transcript':
              setLiveMessages((prev) => [
                ...prev,
                {
                  id: `uvoice-${Date.now()}`,
                  role: 'user',
                  content: data.text,
                  timestamp: new Date().toISOString(),
                },
              ]);
              break;
            case 'agent_activity':
              setAgentActivity({
                agent: data.agent,
                status: data.status,
                detail: data.detail,
              });
              if (data.status === 'thinking') setAssistantState('thinking');
              else if (data.status === 'idle') setAssistantState((cur) => (cur === 'speaking' ? 'speaking' : 'idle'));
              break;
            case 'task_plan':
              setTaskPlan(data.steps || []);
              break;
            case 'assistant_token':
              setStreamingText((prev) => prev + (data.token || ''));
              break;
            case 'assistant_message': {
              setStreamingText('');
              let screenshotUrl: string | undefined;
              const tools = data.tools || [];
              for (const t of tools) {
                if (t?.result?.screenshot_url) screenshotUrl = t.result.screenshot_url;
              }
              setLiveMessages((prev) => [
                ...prev,
                {
                  id: `ast-${Date.now()}-${Math.random()}`,
                  role: 'assistant',
                  content: data.content,
                  intent: data.intent,
                  tools,
                  screenshotUrl,
                  offlineFallback: data.offline_fallback,
                  timestamp: new Date().toISOString(),
                },
              ]);
              onActionDone?.();
              break;
            }
            case 'approval_required':
              setPendingApproval(data.approval);
              break;
            case 'approval_resolved':
              setPendingApproval(null);
              break;
            case 'emergency_stop':
              setAssistantState('stopped');
              setStreamingText('');
              setPendingApproval(null);
              window.setTimeout(() => setAssistantState('idle'), 2000);
              break;
            case 'error':
              setStreamingText('');
              setAssistantState('idle');
              break;
          }
        } catch {
          // ignore malformed event
        }
      };
    };

    connect();
    return () => {
      closedByUser = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, [onActionDone]);

  return {
    wsConnected,
    assistantState,
    setAssistantState,
    audioLevel,
    streamingText,
    telemetry,
    voiceStatus,
    agentActivity,
    taskPlan,
    pendingApproval,
    setPendingApproval,
    liveMessages,
    setLiveMessages,
  };
}
