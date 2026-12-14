import React from 'react';
import { motion } from 'framer-motion';
import {
  Building2,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  FileCheck2,
  GitCompare,
  Network,
  ArrowUpRight,
} from 'lucide-react';
import { AnalysisReport } from '../types';
import { CountUp } from './CountUp';

interface ScoreCardProps {
  report: AnalysisReport;
  onOpenVectorAudit?: (vectorKey: string) => void;
}

const LEVEL_STYLES = {
  LOW: {
    stroke: '#10b981',
    badge: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    verdict: 'Review before onboarding',
  },
  MEDIUM: {
    stroke: '#f59e0b',
    badge: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    verdict: 'Review Recommended',
  },
  HIGH: {
    stroke: '#f43f5e',
    badge: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    verdict: 'Hold — Action Required',
  },
} as const;

export const ScoreCard: React.FC<ScoreCardProps> = ({ report, onOpenVectorAudit }) => {
  const score = report.risk_score;
  const isAssessable = report.assessment_state !== 'NOT_ASSESSABLE' && score !== null;
  const level = (report.risk_level in LEVEL_STYLES ? report.risk_level : 'MEDIUM') as keyof typeof LEVEL_STYLES;
  const style = isAssessable ? LEVEL_STYLES[level] : {
    stroke: '#94a3b8',
    badge: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
    verdict: 'Review required',
  };

  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = isAssessable && score !== null
    ? circumference - (score / 100) * circumference
    : circumference;

  const conflictCount = report.key_findings.filter(
    f => f.conflict_type || f.source_b || f.source_a_details
  ).length;
  const signalCount = report.key_findings.filter(
    f => f.severity === 'danger' || f.severity === 'warning'
  ).length;

  let plainSummary = 'All submitted documents and checks look consistent.';
  if (report.assessment_state === 'NOT_ASSESSABLE') {
    plainSummary = report.provisional_reason || 'Review the evidence before scoring this supplier.';
  } else if (conflictCount > 0) {
    plainSummary = `${conflictCount} document mismatch${conflictCount > 1 ? 'es' : ''} detected. Review the flagged items below before approving.`;
  } else if (report.assessment_state === 'PROVISIONAL') {
    plainSummary = report.provisional_reason || 'Partial document coverage — upload remaining statutory files for full confidence.';
  } else if (signalCount > 0) {
    plainSummary = `${signalCount} risk signal${signalCount > 1 ? 's' : ''} flagged for reviewer sign-off.`;
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: 'easeOut' }}
      className="space-y-4"
    >
      {/* ── Main Verdict Banner ───────────────────────────────── */}
      <div className="card-premium p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
        <div className="flex items-start gap-4 max-w-2xl">
          <div className="w-12 h-12 rounded-2xl bg-olive-600/20 border border-olive-500/30 flex items-center justify-center shrink-0">
            <Building2 className="w-6 h-6 text-olive-300" />
          </div>

          <div className="space-y-2">
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="font-display text-2xl font-bold text-espresso tracking-tight">
                {report.supplier_name}
              </h2>
              <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${style.badge}`}>
                {level === 'LOW' && isAssessable ? <ShieldCheck className="w-3.5 h-3.5" /> :
                 level === 'HIGH' ? <ShieldAlert className="w-3.5 h-3.5" /> :
                 <AlertTriangle className="w-3.5 h-3.5" />}
                {style.verdict}
              </span>
            </div>

            <p className="text-sm text-stonewarm leading-relaxed">
              {plainSummary}
            </p>

            <div className="flex items-center gap-3 pt-1 flex-wrap text-xs text-stonewarm">
              <span className="px-2.5 py-1 rounded-lg bg-[var(--surface-2)] border border-[var(--border-subtle)]">
                Coverage: <strong className="text-espresso font-mono">{report.evidence_coverage}%</strong>
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-[var(--surface-2)] border border-[var(--border-subtle)]">
                Confidence: <strong className="text-espresso font-mono">{report.assessment_confidence}%</strong>
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-[var(--surface-2)] border border-[var(--border-subtle)]">
                Files: <strong className="text-espresso font-mono">{report.document_count}</strong>
              </span>
            </div>
          </div>
        </div>

        {/* ── Animated Trust Score Ring ───────────────────────── */}
        <button
          type="button"
          onClick={() => onOpenVectorAudit?.('identity')}
          className="flex items-center gap-5 px-5 py-4 rounded-2xl bg-[var(--surface-2)]/80 border border-[var(--border-subtle)] hover:border-olive-500/50 transition-all cursor-pointer shrink-0 text-left group"
        >
          <div className="relative w-[104px] h-[104px] flex items-center justify-center">
            <svg className="w-[104px] h-[104px] -rotate-90">
              <circle cx="52" cy="52" r={radius} stroke="rgba(255,255,255,0.08)" strokeWidth="8" fill="transparent" />
              <motion.circle
                cx="52"
                cy="52"
                r={radius}
                stroke={style.stroke}
                strokeWidth="8"
                strokeDasharray={circumference}
                initial={{ strokeDashoffset: circumference }}
                animate={{ strokeDashoffset }}
                transition={{ duration: 0.9, ease: 'easeOut' }}
                strokeLinecap="round"
                fill="transparent"
              />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <span className="font-display text-2xl font-bold text-espresso tabular-nums">
                {score !== null ? <CountUp value={score} /> : 'N/A'}
              </span>
              <span className="text-[10px] text-stonewarm uppercase tracking-wider">
                {score !== null ? '/ 100' : 'No Score'}
              </span>
            </div>
          </div>

          <div className="space-y-1">
            <span className="text-[11px] uppercase tracking-wider text-stonewarm font-semibold block">
              Trust Score
            </span>
            <div className="text-sm font-bold text-espresso flex items-center gap-1">
              {report.assessment_state === 'PROVISIONAL' && report.risk_level === 'UNASSESSED' ? 'PROVISIONAL' : isAssessable ? `${report.risk_level} RISK` : 'UNASSESSED'}
              <ArrowUpRight className="w-3.5 h-3.5 text-stonewarm group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform" />
            </div>
            <span className="text-[11px] text-stonewarm block">
              Click to inspect rules
            </span>
          </div>
        </button>
      </div>

      {/* ── 3-Card Client Snapshot Strip ──────────────────────── */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="card-premium p-4 flex items-center gap-3.5">
          <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-center shrink-0">
            <FileCheck2 className="w-5 h-5 text-emerald-400" />
          </div>
          <div>
            <div className="text-[11px] text-stonewarm uppercase tracking-wider font-semibold">Documents</div>
            <div className="text-base font-bold text-espresso">
              {report.evidence_coverage >= 70 ? 'Complete' : report.evidence_coverage >= 30 ? 'Partial' : 'Missing'} ({report.evidence_coverage}%)
            </div>
          </div>
        </div>

        <div className="card-premium p-4 flex items-center gap-3.5">
          <div className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${
            conflictCount > 0 ? 'bg-rose-500/10 border-rose-500/25' : 'bg-emerald-500/10 border-emerald-500/25'
          }`}>
            <GitCompare className={`w-5 h-5 ${conflictCount > 0 ? 'text-rose-400' : 'text-emerald-400'}`} />
          </div>
          <div>
            <div className="text-[11px] text-stonewarm uppercase tracking-wider font-semibold">Cross-Checks</div>
            <div className="text-base font-bold text-espresso">
              {conflictCount > 0 ? `${conflictCount} Mismatch${conflictCount > 1 ? 'es' : ''}` : 'All Matched'}
            </div>
          </div>
        </div>

        <div className="card-premium p-4 flex items-center gap-3.5">
          <div className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${
            signalCount > 0 ? 'bg-amber-500/10 border-amber-500/25' : 'bg-emerald-500/10 border-emerald-500/25'
          }`}>
            <Network className={`w-5 h-5 ${signalCount > 0 ? 'text-amber-400' : 'text-emerald-400'}`} />
          </div>
          <div>
            <div className="text-[11px] text-stonewarm uppercase tracking-wider font-semibold">Risk Signals</div>
            <div className="text-base font-bold text-espresso">
              {signalCount > 0 ? `${signalCount} Flagged` : 'No Flags'}
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
};
