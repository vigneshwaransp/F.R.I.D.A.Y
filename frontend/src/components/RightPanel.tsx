import React from 'react';
import {
  Activity,
  AppWindow,
  BatteryCharging,
  CheckCircle2,
  HardDrive,
  Monitor,
  Network,
  Thermometer,
  XCircle,
} from 'lucide-react';
import type { PlanStep, SystemTelemetry } from '../types/friday';

interface RightPanelProps {
  telemetry: SystemTelemetry | null;
  agentActivity: { agent: string; status: string; detail: string };
  taskPlan: PlanStep[];
}

const RadialGauge: React.FC<{
  label: string;
  percent: number;
  sublabel: string;
  color: string;
}> = ({ label, percent, sublabel, color }) => {
  const clamped = Math.max(0, Math.min(100, percent || 0));
  const r = 24;
  const circ = 2 * Math.PI * r;
  const offset = circ - (clamped / 100) * circ;

  return (
    <div className="flex flex-col items-center p-2 rounded-xl bg-slate-950/65 border border-cyan-500/15">
      <div className="relative w-14 h-14 flex items-center justify-center">
        <svg viewBox="0 0 60 60" className="w-full h-full -rotate-90">
          <circle cx="30" cy="30" r={r} fill="none" stroke="rgba(30,41,59,0.85)" strokeWidth="4.5" />
          <circle
            cx="30"
            cy="30"
            r={r}
            fill="none"
            stroke={color}
            strokeWidth="4.5"
            strokeLinecap="round"
            strokeDasharray={circ}
            strokeDashoffset={offset}
            style={{ transition: 'stroke-dashoffset 0.5s ease' }}
          />
        </svg>
        <span className="absolute font-mono-tech text-[11px] font-semibold text-slate-100">
          {Math.round(clamped)}%
        </span>
      </div>
      <span className="font-mono-tech text-[10px] tracking-wider text-cyan-300 uppercase mt-1">
        {label}
      </span>
      <span className="font-mono-tech text-[9.5px] text-slate-400 truncate max-w-full">
        {sublabel}
      </span>
    </div>
  );
};

export const RightPanel: React.FC<RightPanelProps> = ({ telemetry, agentActivity, taskPlan }) => {
  return (
    <aside className="stark-panel rounded-2xl flex flex-col h-full overflow-y-auto p-3 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-mono-tech uppercase tracking-[0.18em] text-cyan-300 flex items-center gap-1.5">
          <Activity className="w-3.5 h-3.5" /> System Telemetry
        </span>
        {telemetry?.thermal_warning && (
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-rose-500/20 border border-rose-500/40 text-rose-300 flex items-center gap-1">
            <Thermometer className="w-3 h-3" /> HOT
          </span>
        )}
      </div>

      {!telemetry ? (
        <div className="text-xs text-slate-500 py-8 text-center">Calibrating hardware sensors...</div>
      ) : (
        <div className="space-y-2.5 text-xs">
          {/* 3-Up Stark Radial Gauges */}
          <div className="grid grid-cols-3 gap-1.5">
            <RadialGauge
              label="CPU"
              percent={telemetry.cpu.percent}
              sublabel={`${telemetry.cpu.cores_logical}T`}
              color="#22d3ee"
            />
            <RadialGauge
              label="RAM"
              percent={telemetry.ram.percent}
              sublabel={`${telemetry.ram.used_gb}G`}
              color="#38bdf8"
            />
            <RadialGauge
              label="GPU"
              percent={telemetry.gpu.available ? telemetry.gpu.utilization_percent || 0 : 0}
              sublabel={telemetry.gpu.available ? `${telemetry.gpu.temperature_c}°C` : 'N/A'}
              color={telemetry.gpu.overheating ? '#f43f5e' : '#818cf8'}
            />
          </div>

          {/* Dedicated GPU & VRAM Card */}
          <div className="p-2.5 rounded-xl bg-slate-950/65 border border-slate-800/90 space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] text-slate-200 flex items-center gap-1.5 min-w-0">
                <Monitor className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
                <span className="truncate">{telemetry.gpu.name || 'GPU'}</span>
              </span>
              {telemetry.gpu.available && (
                <span className="font-mono-tech text-[10px] text-indigo-300 shrink-0">
                  {telemetry.gpu.temperature_c}°C
                </span>
              )}
            </div>
            {telemetry.gpu.available && (
              <div className="flex justify-between text-[10px] font-mono-tech text-slate-400">
                <span>VRAM Allocation</span>
                <span>
                  {telemetry.gpu.vram_used_mb} / {telemetry.gpu.vram_total_mb} MB
                </span>
              </div>
            )}
          </div>

          {/* Power & Storage Strip */}
          <div className="grid grid-cols-2 gap-1.5">
            <div className="p-2 rounded-xl bg-slate-950/65 border border-slate-800/90">
              <div className="flex items-center gap-1 text-[10px] text-slate-400">
                <BatteryCharging className="w-3 h-3 text-emerald-400 shrink-0" /> Power
              </div>
              <div className="font-mono-tech text-[11px] text-slate-200 mt-0.5 whitespace-nowrap">
                {telemetry.battery.present
                  ? `${telemetry.battery.percent}% · ${telemetry.battery.plugged_in ? 'AC' : 'BAT'}`
                  : 'AC Power'}
              </div>
            </div>
            <div className="p-2 rounded-xl bg-slate-950/65 border border-slate-800/90">
              <div className="flex items-center gap-1 text-[10px] text-slate-400">
                <HardDrive className="w-3 h-3 text-cyan-400 shrink-0" /> Disk C:
              </div>
              <div className="font-mono-tech text-[11px] text-slate-200 mt-0.5 whitespace-nowrap">
                {telemetry.disk.free_gb} GB free
              </div>
            </div>
          </div>

          {/* Clean Network Strip */}
          <div className="p-2 rounded-xl bg-slate-950/65 border border-slate-800/90 flex items-center justify-between gap-2 text-[10.5px]">
            <span className="text-slate-400 flex items-center gap-1 shrink-0">
              <Network className="w-3 h-3 text-cyan-400" /> Net
            </span>
            <span className="font-mono-tech text-slate-300 truncate">
              ↑{telemetry.network.upload_kbps} · ↓{telemetry.network.download_kbps} KB/s
            </span>
          </div>
        </div>
      )}

      {/* Active Foreground Window */}
      <div className="pt-2.5 border-t border-cyan-500/15">
        <div className="text-[10px] font-mono-tech uppercase tracking-[0.18em] text-cyan-300 flex items-center gap-1.5 mb-1.5">
          <AppWindow className="w-3.5 h-3.5" /> Active Window
        </div>
        <div className="p-2 rounded-xl bg-slate-950/65 border border-slate-800 text-[11px] text-slate-200 truncate">
          {telemetry?.active_window?.title || 'Desktop / Browser Focus'}
        </div>
      </div>

      {/* Agent Activity */}
      <div className="pt-2.5 border-t border-cyan-500/15">
        <div className="text-[10px] font-mono-tech uppercase tracking-[0.18em] text-cyan-300 mb-1.5">
          Agent Matrix
        </div>
        <div className="p-2.5 rounded-xl bg-cyan-950/25 border border-cyan-500/20 text-xs space-y-1">
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium text-cyan-200 text-[11px] truncate">{agentActivity.agent}</span>
            <span className="font-mono-tech text-[9.5px] uppercase px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 shrink-0">
              {agentActivity.status}
            </span>
          </div>
          <p className="text-slate-400 text-[10.5px] line-clamp-2">{agentActivity.detail}</p>
        </div>
      </div>

      {/* Execution Plan */}
      {taskPlan.length > 0 && (
        <div className="pt-2.5 border-t border-cyan-500/15">
          <div className="text-[10px] font-mono-tech uppercase tracking-[0.18em] text-cyan-300 mb-1.5">
            Execution Plan
          </div>
          <div className="space-y-1.5">
            {taskPlan.map((step, i) => (
              <div key={i} className="flex items-start gap-2 text-[11px] text-slate-300">
                {step.status === 'done' ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                ) : step.status === 'failed' ? (
                  <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />
                ) : (
                  <span className="w-3.5 h-3.5 rounded-full border border-cyan-400/50 shrink-0 mt-0.5" />
                )}
                <span className={step.status === 'done' ? 'text-slate-500 line-through' : ''}>{step.step}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </aside>
  );
};
