import React, { useEffect, useState, useCallback } from 'react';
import { ScoreCard } from '../components/ScoreCard';
import { RiskRadar } from '../components/RiskRadar';
import { FindingsList } from '../components/FindingsList';
import { AnalystSummary } from '../components/AnalystSummary';
import { DocumentManager } from '../components/DocumentManager';
import { GraphViewer } from '../components/GraphViewer';
import { GroundedChat } from '../components/GroundedChat';
import { SupplierCompare } from '../components/SupplierCompare';
import { MonitoringWatchlist } from '../components/MonitoringWatchlist';
import { CommandCenter } from '../components/CommandCenter';
import { SettingsPanel } from '../components/SettingsPanel';
import { GlobalStatusBar } from '../components/GlobalStatusBar';
import { SupplierActionBar } from '../components/SupplierActionBar';
import { VectorDetailDrawer } from '../components/VectorDetailDrawer';
import { PortalInviteModal } from '../components/PortalInviteModal';
import { KeyboardShortcutsModal } from '../components/KeyboardShortcutsModal';
import { api } from '../services/api';
import { Supplier, AnalysisReport, GraphPayload, SupplierAlert } from '../types';
import { Plus, X, Loader2, RefreshCw, FileText, CheckCircle2, Info } from 'lucide-react';

const TAB_GUIDE: Record<string, { title: string; simple: string }> = {
  dashboard: {
    title: 'Overview (Main Report Card)',
    simple: 'See right away if this company is safe to work with, their score out of 100, and any mistakes across their papers.',
  },
  conflicts_docs: {
    title: 'Documents & Pipeline (Upload Files)',
    simple: 'Upload PDFs or photos of certificates (GST, PAN, Bank Cheque, ISO) here so the system can read and check them automatically.',
  },
  graph: {
    title: 'Network Graph (Connection Map)',
    simple: 'A visual web showing how this company is connected to its owners, bank accounts, and sister companies.',
  },
  chat: {
    title: 'AI Analyst (Ask Questions)',
    simple: 'Ask any question about this supplier in plain English and get answers backed by exact lines from their documents.',
  },
  compare: {
    title: 'Tender Compare (Side-by-Side)',
    simple: 'Put multiple suppliers next to each other to compare scores and pick the safest one.',
  },
  monitoring: {
    title: 'Watchlist & Feed (Expiry Alarm)',
    simple: 'Keeps watch on certificate expiry dates and logs every check or update made to this supplier.',
  },
  portfolio: {
    title: 'Portfolio Intel (All Suppliers)',
    simple: 'A big-picture scoreboard showing how healthy all your suppliers are together.',
  },
  settings: {
    title: 'Settings (Admin Controls)',
    simple: 'Manage team members, run accuracy checks, and connect external apps.',
  },
};

interface DashboardProps {
  activeTab: string;
}

export const Dashboard: React.FC<DashboardProps> = ({ activeTab }) => {
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [selectedSupplierId, setSelectedSupplierIdState] = useState<string>(
    () => localStorage.getItem('vg_selected_supplier') || 'sup-abc-pkg-001'
  );
  const setSelectedSupplierId = useCallback((id: string) => {
    localStorage.setItem('vg_selected_supplier', id);
    setSelectedSupplierIdState(id);
  }, []);
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const [graphData, setGraphData] = useState<GraphPayload | null>(null);
  const [alerts, setAlerts] = useState<SupplierAlert[]>([]);
  const [loading, setLoading] = useState(true);

  // Modals & Drawers state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [showPortalModal, setShowPortalModal] = useState(false);
  const [showShortcutsModal, setShowShortcutsModal] = useState(false);

  // Vector Audit Drawer
  const [auditVectorKey, setAuditVectorKey] = useState<string | null>(null);

  // Onboard form
  const [newSupplierName, setNewSupplierName] = useState('');
  const [newSupplierIndustry, setNewSupplierIndustry] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const loadData = useCallback(async (supplierId: string) => {
    setLoading(true);
    try {
      const sups = await api.getSuppliers();
      setSuppliers(sups);
      if (sups.length === 0) {
        setReport(null);
        setGraphData(null);
        setAlerts([]);
        return;
      }
      const hasTarget = sups.some(s => s.supplier_id === supplierId);
      const targetId = hasTarget ? supplierId : sups[0].supplier_id;
      if (!hasTarget) {
        setSelectedSupplierId(targetId);
      }
      const [rep, graph] = await Promise.all([
        api.getAnalysisReport(targetId).catch(() => null),
        api.getRelationshipGraph(targetId).catch(() => null),
      ]);
      setReport(rep);
      setGraphData(graph);
      if (rep) {
        setAlerts(
          rep.key_findings
            .filter(f => f.severity === 'warning' || f.severity === 'danger')
            .map(f => ({
              severity: f.severity as SupplierAlert['severity'],
              category: f.category,
              message: f.message,
              source_reference: f.source_reference,
              generated_at: rep.generated_at,
            }))
        );
      } else {
        setAlerts([]);
      }
    } catch (err) {
      console.error('Failed to load dashboard data:', err);
    } finally {
      setLoading(false);
    }
  }, [setSelectedSupplierId]);

  useEffect(() => {
    loadData(selectedSupplierId);
  }, [selectedSupplierId, loadData]);

  // Global Keyboard Shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Don't trigger shortcuts if focus is in an input or textarea
      const target = e.target as HTMLElement;
      if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT') {
        return;
      }

      if (e.key === '/') {
        e.preventDefault();
        const switcherBtn = document.getElementById('supplier-switcher-btn');
        switcherBtn?.click();
      } else if (e.key === '?') {
        e.preventDefault();
        setShowShortcutsModal(prev => !prev);
      } else if (e.key === 'r') {
        e.preventDefault();
        loadData(selectedSupplierId);
      } else if (e.key === 'e') {
        e.preventDefault();
        api.exportReport(selectedSupplierId, 'pdf').catch(err => alert(err.message));
      } else if (e.key === 'j') {
        e.preventDefault();
        const idx = suppliers.findIndex(s => s.supplier_id === selectedSupplierId);
        if (idx !== -1 && idx < suppliers.length - 1) {
          setSelectedSupplierId(suppliers[idx + 1].supplier_id);
        }
      } else if (e.key === 'k') {
        e.preventDefault();
        const idx = suppliers.findIndex(s => s.supplier_id === selectedSupplierId);
        if (idx > 0) {
          setSelectedSupplierId(suppliers[idx - 1].supplier_id);
        }
      } else if (e.key === 'Escape') {
        setShowShortcutsModal(false);
        setShowPortalModal(false);
        setShowCreateForm(false);
        setAuditVectorKey(null);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [suppliers, selectedSupplierId, loadData]);

  // Get active vector detail for audit drawer
  const activeVectorDetail = report && auditVectorKey
    ? (report.risk_breakdown.vectors ? report.risk_breakdown.vectors[auditVectorKey] : null)
    : null;

  const activeVectorScore = report && auditVectorKey
    ? (report.risk_breakdown as any)[auditVectorKey] ?? report.risk_score
    : null;

  return (
    <div className="space-y-6">
      {/* ── Slim Global Status Bar (replacing repeated banners) ── */}
      <GlobalStatusBar
        alerts={alerts}
        dataSource={report?.data_source}
        isEvidenceGrounded={report?.is_evidence_grounded}
      />

      <main className="max-w-7xl mx-auto px-4 sm:px-6 space-y-6 pb-12">
        {/* ── Sticky Action Bar with Searchable Switcher ───── */}
        <SupplierActionBar
          suppliers={suppliers}
          selectedSupplierId={selectedSupplierId}
          onSelectSupplier={setSelectedSupplierId}
          report={report}
          loading={loading}
          onNewSupplierClick={() => { setShowCreateForm(prev => !prev); setCreateError(null); }}
          onReanalyzeClick={() => loadData(selectedSupplierId)}
          onExport={format => api.exportReport(selectedSupplierId, format).catch(err => alert(err.message))}
          onInvitePortalClick={() => setShowPortalModal(true)}
        />

        {/* ── New Supplier Modal/Form ──────────────────────── */}
        {showCreateForm && (
          <div className="card-premium p-5 space-y-4 animate-scale-in border-brass/50 shadow-card">
            <div className="flex items-center justify-between">
              <span className="section-label">Onboard New Supplier</span>
              <button
                onClick={() => setShowCreateForm(false)}
                className="p-1 text-stonewarm hover:text-espresso transition-colors rounded-lg"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <input
                value={newSupplierName}
                onChange={e => setNewSupplierName(e.target.value)}
                placeholder="Legal company name *"
                className="input-premium sm:col-span-2 text-xs"
              />
              <input
                value={newSupplierIndustry}
                onChange={e => setNewSupplierIndustry(e.target.value)}
                placeholder="Industry (e.g. Packaging, Steel)"
                className="input-premium text-xs"
              />
            </div>
            {createError && <p className="text-xs text-terracotta-deep font-semibold">{createError}</p>}
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowCreateForm(false)} className="btn-ghost !text-xs">
                Cancel
              </button>
              <button
                onClick={async () => {
                  if (!newSupplierName.trim()) { setCreateError('Supplier name is required'); return; }
                  setCreating(true);
                  setCreateError(null);
                  try {
                    const created = await api.createSupplier({
                      name: newSupplierName.trim(),
                      industry: newSupplierIndustry.trim() || undefined,
                    });
                    setNewSupplierName('');
                    setNewSupplierIndustry('');
                    setShowCreateForm(false);
                    await loadData(created.supplier_id);
                    setSelectedSupplierId(created.supplier_id);
                  } catch (err: any) {
                    setCreateError(err.message || 'Failed to create supplier profile');
                  } finally {
                    setCreating(false);
                  }
                }}
                disabled={creating}
                className="btn-primary !text-xs"
              >
                {creating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
                <span>{creating ? 'Creating Profile…' : 'Create Supplier Profile'}</span>
              </button>
            </div>
          </div>
        )}

        {/* ── Simple Plain-English Guide for Each Tab ────── */}
        {TAB_GUIDE[activeTab] && (
          <div className="px-4 py-2.5 rounded-xl bg-[var(--surface-2)]/70 border border-[var(--border-subtle)] flex items-center gap-2.5 text-xs">
            <Info className="w-4 h-4 text-olive-500 shrink-0" />
            <div className="text-stonewarm">
              <strong className="text-espresso">{TAB_GUIDE[activeTab].title}:</strong>{' '}
              {TAB_GUIDE[activeTab].simple}
            </div>
          </div>
        )}

        {/* ── Loading Skeleton (matching real card layout) ─── */}
        {loading && (
          <div className="space-y-6 animate-pulse">
            <div className="card-premium p-8 h-48 bg-cream-100/70 border border-cream-250 flex items-center justify-between">
              <div className="space-y-3 w-1/2">
                <div className="h-6 skeleton rounded-md w-3/4" />
                <div className="h-4 skeleton rounded-md w-1/2" />
                <div className="h-3 skeleton rounded-md w-1/3" />
              </div>
              <div className="w-24 h-24 rounded-full skeleton" />
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="card-premium p-6 h-64 bg-cream-100/70" />
              <div className="card-premium p-6 h-64 bg-cream-100/70" />
            </div>
          </div>
        )}

        {/* ── Empty State when no suppliers or report yet ──── */}
        {!loading && (!report || suppliers.length === 0) && (
          <div className="card-premium p-10 text-center space-y-4">
            <h3 className="font-display text-xl font-semibold text-espresso">
              {suppliers.length === 0 ? 'No suppliers in this workspace yet' : 'Select a supplier or run analysis'}
            </h3>
            <p className="text-xs text-stonewarm max-w-md mx-auto">
              Create your first supplier profile and upload statutory documents (GST, PAN, Bank Cheque, ISO) to generate an evidence-grounded trust report.
            </p>
            <div className="flex items-center justify-center gap-3">
              <button
                type="button"
                onClick={() => setShowCreateForm(true)}
                className="btn-primary !text-xs inline-flex items-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" /> New Supplier
              </button>
              <button
                type="button"
                onClick={() => loadData(selectedSupplierId)}
                className="btn-secondary !text-xs inline-flex items-center gap-1.5"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Retry
              </button>
            </div>
          </div>
        )}

        {/* ── Tab Content ──────────────────────────────────── */}
        {!loading && report && graphData && (
          <>
            {/* Tab 1: Overview & Audit */}
            {activeTab === 'dashboard' && (
              <div className="space-y-6 animate-fade">
                {/* Screen 3.1: Hero Verdict Banner & Score Ring */}
                <ScoreCard
                  report={report}
                  onOpenVectorAudit={key => setAuditVectorKey(key === 'composite' ? 'identity' : key)}
                />

                {/* Vector Breakdown & Dual-Source Conflicts — asymmetric bento */}
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
                  <div className="animate-rise lg:col-span-7" style={{ animationDelay: '0.05s' }}>
                    <RiskRadar
                      breakdown={report.risk_breakdown}
                      onSelectVector={key => setAuditVectorKey(key)}
                    />
                  </div>
                  <div className="animate-rise lg:col-span-5" style={{ animationDelay: '0.10s' }}>
                    <FindingsList findings={report.key_findings} />
                  </div>
                </div>

                {/* Screen 3.4: Grounded Summary & Claim NLI Deconstruction */}
                <div className="animate-rise" style={{ animationDelay: '0.15s' }}>
                  <AnalystSummary
                    report={report}
                    onReviewRecorded={() => loadData(selectedSupplierId)}
                  />
                </div>
              </div>
            )}

            {/* Tab 2: Documents & Pipeline Stepper */}
            {activeTab === 'conflicts_docs' && (
              <div className="space-y-6 animate-fade">
                <DocumentManager key={selectedSupplierId}
                  supplierId={selectedSupplierId}
                  onUploadSuccess={() => loadData(selectedSupplierId)}
                />
                <FindingsList findings={report.key_findings} />
              </div>
            )}

            {/* Tab 3: Interactive Relationship Graph */}
            {activeTab === 'graph' && (
              <div className="animate-fade">
                <GraphViewer graphData={graphData} />
              </div>
            )}

            {/* Tab 4: AI Grounded Analyst Chat */}
            {activeTab === 'chat' && (
              <div className="animate-fade">
                <GroundedChat
                  supplierId={selectedSupplierId}
                  supplierName={report.supplier_name}
                />
              </div>
            )}

            {/* Tab 5: Side-by-Side Tender Compare */}
            {activeTab === 'compare' && (
              <div className="animate-fade">
                <SupplierCompare
                  suppliers={suppliers}
                  onSelectSupplier={sid => setSelectedSupplierId(sid)}
                />
              </div>
            )}

            {/* Tab 6: Monitoring & Expiry Watchlist */}
            {activeTab === 'monitoring' && (
              <div className="animate-fade">
                <MonitoringWatchlist
                  supplierId={selectedSupplierId}
                  supplierName={report.supplier_name}
                />
              </div>
            )}

            {/* Tab 8: Settings (admin only) */}
            {activeTab === 'settings' && (
              <div className="animate-fade">
                <SettingsPanel />
              </div>
            )}

            {/* Tab 7: Portfolio Intel */}
            {activeTab === 'portfolio' && (
              <div className="animate-fade">
                <CommandCenter />
              </div>
            )}
          </>
        )}
      </main>

      {/* ── Vector Detail Audit Drawer ─────────────────────── */}
      <VectorDetailDrawer
        isOpen={!!auditVectorKey}
        onClose={() => setAuditVectorKey(null)}
        vectorName={auditVectorKey || ''}
        detail={activeVectorDetail}
        score={activeVectorScore}
      />

      {/* ── Portal Invite Modal ────────────────────────────── */}
      <PortalInviteModal
        isOpen={showPortalModal}
        onClose={() => setShowPortalModal(false)}
        supplierId={selectedSupplierId}
        supplierName={report?.supplier_name || 'Active Supplier'}
      />

      {/* ── Keyboard Shortcuts Modal ───────────────────────── */}
      <KeyboardShortcutsModal
        isOpen={showShortcutsModal}
        onClose={() => setShowShortcutsModal(false)}
      />
    </div>
  );
};
