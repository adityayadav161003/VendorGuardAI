import React from 'react';
import { motion } from 'framer-motion';
import { ChevronRight, ShieldAlert, CheckCircle2, AlertCircle } from 'lucide-react';
import { RiskBreakdown } from '../types';

interface RiskRadarProps {
  breakdown: RiskBreakdown;
  onSelectVector?: (vectorKey: string) => void;
}

export const RiskRadar: React.FC<RiskRadarProps> = ({ breakdown, onSelectVector }) => {
  const vectors = [
    { key: 'identity', label: 'Identity', score: breakdown.identity },
    { key: 'documents', label: 'Documents', score: breakdown.documents },
    { key: 'financial', label: 'Financials', score: breakdown.financial },
    { key: 'operational', label: 'Operations', score: breakdown.operational },
    { key: 'network', label: 'Network', score: breakdown.network },
    { key: 'reputation', label: 'Reputation', score: breakdown.reputation },
  ];

  const barColor = (score: number | null) => {
    if (score === null) return 'bg-slate-600/40';
    return score >= 80
      ? 'bg-gradient-to-r from-emerald-500 to-emerald-400'
      : score >= 60
      ? 'bg-gradient-to-r from-amber-500 to-amber-400'
      : 'bg-gradient-to-r from-rose-500 to-rose-400';
  };

  const statusTag = (score: number | null) => {
    if (score === null) return { text: 'No Data', cls: 'text-slate-400' };
    if (score >= 80) return { text: 'Strong', cls: 'text-emerald-400' };
    if (score >= 60) return { text: 'Watch', cls: 'text-amber-400' };
    return { text: 'Risk', cls: 'text-rose-400' };
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, delay: 0.06, ease: 'easeOut' }}
      className="card-premium p-6 h-full flex flex-col justify-between space-y-5"
    >
      <div>
        <div className="flex items-center justify-between mb-1">
          <h3 className="font-display text-lg font-semibold text-espresso">Trust Pillars</h3>
          <span className="text-[11px] text-stonewarm">Click any pillar to audit</span>
        </div>
        <p className="text-xs text-stonewarm mb-5">
          6-dimension breakdown derived strictly from verified evidence.
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {vectors.map((vec, idx) => {
            const tag = statusTag(vec.score);
            return (
              <motion.button
                key={vec.key}
                type="button"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: idx * 0.04 }}
                onClick={() => onSelectVector?.(vec.key)}
                className="p-3.5 rounded-xl bg-[var(--surface-2)]/65 border border-[var(--border-subtle)] hover:border-olive-500/50 hover:bg-[var(--surface-2)] transition-all text-left cursor-pointer group"
              >
                <div className="flex items-center justify-between text-xs mb-2">
                  <div className="flex items-center gap-1.5">
                    {vec.score !== null ? (
                      vec.score >= 80 ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                      ) : vec.score >= 60 ? (
                        <AlertCircle className="w-3.5 h-3.5 text-amber-400" />
                      ) : (
                        <ShieldAlert className="w-3.5 h-3.5 text-rose-400" />
                      )
                    ) : (
                      <span className="w-3.5 h-3.5 rounded-full border border-slate-500 flex items-center justify-center text-[9px] text-slate-400">
                        ?
                      </span>
                    )}
                    <span className="font-semibold text-espresso">{vec.label}</span>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <span className={`text-[10px] font-semibold uppercase ${tag.cls}`}>{tag.text}</span>
                    <span className="font-mono font-bold text-espresso">
                      {vec.score !== null ? vec.score : '—'}
                    </span>
                    <ChevronRight className="w-3.5 h-3.5 text-stonewarm opacity-0 group-hover:opacity-100 transition-opacity" />
                  </div>
                </div>

                <div className="h-2 w-full bg-black/25 rounded-full overflow-hidden">
                  <motion.div
                    className={`h-full rounded-full ${barColor(vec.score)}`}
                    initial={{ width: 0 }}
                    animate={{ width: `${vec.score ?? 0}%` }}
                    transition={{ duration: 0.7, delay: 0.1 + idx * 0.05, ease: 'easeOut' }}
                  />
                </div>
              </motion.button>
            );
          })}
        </div>
      </div>
    </motion.div>
  );
};
