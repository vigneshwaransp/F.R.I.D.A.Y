import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { AlertTriangle, Check, ShieldAlert, X } from 'lucide-react';
import type { PendingApproval } from '../types/friday';

interface ApprovalModalProps {
  approval: PendingApproval | null;
  onDecision: (id: string, approved: boolean) => void;
}

export const ApprovalModal: React.FC<ApprovalModalProps> = ({ approval, onDecision }) => {
  return (
    <AnimatePresence>
      {approval && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4"
        >
          <motion.div
            initial={{ scale: 0.94, y: 16 }}
            animate={{ scale: 1, y: 0 }}
            exit={{ scale: 0.94, y: 16 }}
            className="glass-panel max-w-lg w-full rounded-2xl p-5 border border-amber-400/40 shadow-[0_0_50px_rgba(251,191,36,0.18)] space-y-4"
          >
            <div className="flex items-start gap-3">
              <div className="p-2.5 rounded-xl bg-amber-500/15 border border-amber-400/30 text-amber-300">
                <ShieldAlert className="w-5 h-5" />
              </div>
              <div>
                <div className="font-mono-tech text-[10px] uppercase tracking-widest text-amber-300">
                  Explicit Permission Required · {approval.approval_type}
                </div>
                <h3 className="font-display text-lg font-semibold text-white mt-0.5">{approval.title}</h3>
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 text-xs text-slate-200 whitespace-pre-wrap leading-relaxed">
              {approval.summary}
            </div>

            {approval.details && Object.keys(approval.details).length > 0 && (
              <div className="grid grid-cols-2 gap-2 text-[11px] bg-slate-900/50 p-3 rounded-xl border border-slate-800">
                {Object.entries(approval.details).map(([k, v]) =>
                  v !== null && v !== undefined && v !== '' ? (
                    <div key={k} className="truncate">
                      <span className="text-slate-400 font-mono-tech uppercase">{k}: </span>
                      <span className="text-cyan-200">{String(v)}</span>
                    </div>
                  ) : null
                )}
              </div>
            )}

            <div className="flex items-center justify-between pt-2">
              <span className="text-[11px] text-slate-400 flex items-center gap-1">
                <AlertTriangle className="w-3.5 h-3.5 text-amber-400" /> Nothing executes until approved.
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onDecision(approval.id, false)}
                  className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium flex items-center gap-1.5 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" /> Reject
                </button>
                <button
                  type="button"
                  onClick={() => onDecision(approval.id, true)}
                  className="px-4 py-2 rounded-xl bg-cyan-500/25 hover:bg-cyan-500/35 border border-cyan-400/50 text-cyan-100 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                >
                  <Check className="w-3.5 h-3.5" /> Approve &amp; Continue
                </button>
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
