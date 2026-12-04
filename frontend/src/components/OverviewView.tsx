import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bell,
  Briefcase,
  Building2,
  Clock,
  Compass,
  Flame,
  Globe2,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { apiFetch, formatIstDateTime } from '../api';
import { Company, CompanyJobGroup, NavSection, NotificationItem, OverviewMetrics } from '../types';
import { CompanyJobGroupCard } from './CompanyJobGroupCard';

interface Props {
  onSelectJob: (jobId: number) => void;
  onNavigate: (sec: NavSection) => void;
  onRefreshPulse?: () => void;
  refreshTick?: number;
  isRefreshing?: boolean;
  onTriggerLiveRefresh?: () => void;
}

function getIstGreeting(): string {
  const hour = Number(
    new Date().toLocaleString('en-US', { timeZone: 'Asia/Kolkata', hour: 'numeric', hour12: false })
  );
  if (hour >= 5 && hour < 12) return 'GOOD MORNING';
  if (hour >= 12 && hour < 17) return 'GOOD AFTERNOON';
  return 'GOOD EVENING';
}

export const OverviewView: React.FC<Props> = ({
  onSelectJob,
  onNavigate,
  onRefreshPulse,
  refreshTick = 0,
  isRefreshing = false,
  onTriggerLiveRefresh,
}) => {
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [topGroups, setTopGroups] = useState<CompanyJobGroup[]>([]);
  const [expandedIds, setExpandedIds] = useState<Record<number, boolean>>({});
  const [surging, setSurging] = useState<Company[]>([]);
  const [alerts, setAlerts] = useState<NotificationItem[]>([]);
  const [indiaFirst, setIndiaFirst] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [scanMsg, setScanMsg] = useState('');

  const loadAll = async (useIndiaFirst = indiaFirst) => {
    const sortParam = useIndiaFirst ? 'india_first' : 'match_score';
    const [m, grpRes, compRes, notifRes] = await Promise.all([
      apiFetch<OverviewMetrics>('/api/analytics/overview'),
      apiFetch<{ items: CompanyJobGroup[] }>(`/api/jobs/grouped?min_score=65&sort_by=${sortParam}&page_size=12`),
      apiFetch<{ items: Company[] }>('/api/companies?live_ats_only=true&page_size=8'),
      apiFetch<{ items: NotificationItem[] }>('/api/notifications?limit=8'),
    ]);
    setMetrics(m);
    setTopGroups(grpRes.items);
    setSurging(compRes.items.filter((c) => c.jobs_count > 0).slice(0, 6));
    setAlerts(notifRes.items);
  };

  useEffect(() => {
    loadAll(indiaFirst);
  }, [indiaFirst, refreshTick]);

  const toggleSaveJob = async (e: React.MouseEvent, jobId: number) => {
    e.stopPropagation();
    const res = await apiFetch<{ is_saved: boolean }>(`/api/jobs/${jobId}/save`, { method: 'POST' });
    setTopGroups((prev) =>
      prev.map((g) => ({
        ...g,
        roles: g.roles.map((r) => (r.id === jobId ? { ...r, is_saved: res.is_saved } : r)),
      }))
    );
  };

  const triggerScan = async () => {
    if (onTriggerLiveRefresh) {
      onTriggerLiveRefresh();
      return;
    }
    setScanning(true);
    setScanMsg('');
    try {
      const res = await apiFetch<{ message: string }>('/api/system/refresh-latest?scope=latest&limit=40&force=true', {
        method: 'POST',
      });
      setScanMsg(res.message);
      setTimeout(() => {
        loadAll();
        onRefreshPulse?.();
      }, 4000);
    } catch (e: unknown) {
      setScanMsg(e instanceof Error ? e.message : 'Scan error');
    } finally {
      setScanning(false);
    }
  };

  const isBusy = scanning || isRefreshing;

  return (
    <div className="space-y-6">
      {/* Executive Header */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-mono text-emerald-400 uppercase tracking-widest mb-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            Monitoring Engine Online • {metrics?.active_monitors ?? 0} Active Live ATS Feeds
          </div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white">
            {getIstGreeting()}. YOUR CAREER RADAR IS ACTIVE.
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Last scan: <span className="font-mono text-slate-300">{formatIstDateTime(metrics?.last_scan_at)}</span>
            {scanMsg && <span className="ml-3 text-blue-400 font-mono text-xs">• {scanMsg}</span>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={triggerScan}
            disabled={isBusy}
            className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs font-semibold rounded-lg transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isBusy ? 'animate-spin' : ''}`} />
            {isBusy ? 'Fetching Latest Jobs...' : 'Fetch Latest Jobs Now'}
          </button>
          <button
            onClick={() => onNavigate('feed')}
            className="px-4 py-2 bg-[#161B26] hover:bg-[#1E2534] border border-[#273145] text-slate-200 text-xs font-medium rounded-lg transition"
          >
            Open Live Job Feed →
          </button>
        </div>
      </div>

      {/* 8 KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
        <KpiCard
          label="Companies Monitored"
          value={metrics?.companies_monitored ?? 0}
          sub={`${metrics?.live_ats_sources ?? 0} live ATS APIs`}
          icon={Building2}
          accent="text-blue-400"
          onClick={() => onNavigate('companies')}
        />
        <KpiCard
          label="Active Opportunities"
          value={metrics?.total_active_opportunities ?? 0}
          sub="Verified official sources"
          icon={Briefcase}
          accent="text-slate-200"
          onClick={() => onNavigate('feed')}
        />
        <KpiCard
          label="New Opportunities Today"
          value={metrics?.new_jobs_today ?? 0}
          sub="Deduplicated live detections"
          icon={Activity}
          accent="text-cyan-400"
          onClick={() => onNavigate('feed')}
        />
        <KpiCard
          label="High-Match Jobs (70+)"
          value={metrics?.high_relevance_jobs ?? 0}
          sub={`${metrics?.excellent_match_jobs ?? 0} Excellent (85+)`}
          icon={Sparkles}
          accent="text-emerald-400"
          onClick={() => onNavigate('feed')}
        />
        <KpiCard
          label="India Opportunities"
          value={metrics?.india_opportunities ?? 0}
          sub={`${metrics?.india_high_match ?? 0} High-Match (70+)`}
          icon={Globe2}
          accent="text-emerald-400"
          onClick={() => onNavigate('india')}
        />
        <KpiCard
          label="Verify Eligibility"
          value={metrics?.jobs_requiring_verification ?? 0}
          sub="Strong matches needing visa check"
          icon={ShieldAlert}
          accent="text-amber-400"
          onClick={() => onNavigate('international')}
        />
        <KpiCard
          label="Applications Submitted"
          value={metrics?.applications_submitted ?? 0}
          sub="Tracked in Kanban pipeline"
          icon={Flame}
          accent="text-purple-400"
          onClick={() => onNavigate('tracker')}
        />
        <KpiCard
          label="Upcoming Deadlines"
          value={metrics?.upcoming_deadlines ?? 0}
          sub={`${metrics?.unread_notifications ?? 0} unread alerts`}
          icon={Clock}
          accent="text-rose-400"
          onClick={() => onNavigate('notifications')}
        />
      </div>

      {/* Dubai Finance & Trading Hub Spotlight */}
      <button
        onClick={() => onNavigate('dubai_finance')}
        className="w-full text-left bg-gradient-to-r from-[#141822] via-[#151A26] to-[#11141C] hover:border-amber-500/50 border border-amber-500/30 rounded-xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 transition"
      >
        <div className="flex items-start gap-3.5">
          <div className="w-10 h-10 rounded-lg bg-amber-500/15 border border-amber-500/35 flex items-center justify-center text-amber-300 shrink-0">
            <Compass className="w-5 h-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-white">Dubai Finance, Trading &amp; Business Analyst Hub</span>
              <span className="px-2 py-0.5 text-[10px] font-mono font-bold rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                UAE • AUTO-FETCH 20m
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Newest DIFC / Dubai openings across Banking, Trading, Quant, Business Analyst &amp; FinTech —{' '}
              <strong className="text-amber-300 font-mono">
                {(metrics?.dubai_finance_opportunities ?? 0).toLocaleString()}
              </strong>{' '}
              active roles
              {(metrics?.dubai_finance_new_today ?? 0) > 0 && (
                <span className="text-emerald-400 font-mono"> (+{metrics?.dubai_finance_new_today} new today)</span>
              )}
              .
            </p>
          </div>
        </div>
        <span className="text-xs font-semibold text-amber-300 flex items-center gap-1 shrink-0">
          Open Dubai Finance Hub <ArrowUpRight className="w-4 h-4" />
        </span>
      </button>

      {/* Main Split: Top High-Match Live Feed + Right Velocity & Alerts Rail */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <div className="xl:col-span-2 bg-[#11141C] border border-[#1E2534] rounded-xl overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#1E2534] flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-white">High-Relevance Live Opportunities</h2>
              <p className="text-xs text-slate-400">Ranked by 6-dimension AI profile & resume fit for IITB &apos;27</p>
            </div>
            <div className="flex items-center gap-2">
              <div className="flex bg-[#090B10] border border-[#1E2534] rounded-lg p-0.5 text-[11px]">
                <button
                  onClick={() => setIndiaFirst(true)}
                  className={`px-2.5 py-1 rounded ${indiaFirst ? 'bg-emerald-600/25 text-emerald-300 font-semibold' : 'text-slate-400'}`}
                >
                  India First
                </button>
                <button
                  onClick={() => setIndiaFirst(false)}
                  className={`px-2.5 py-1 rounded ${!indiaFirst ? 'bg-blue-600/25 text-blue-300 font-semibold' : 'text-slate-400'}`}
                >
                  All Global
                </button>
              </div>
              <button onClick={() => onNavigate(indiaFirst ? 'india' : 'feed')} className="text-xs text-blue-400 hover:text-blue-300 font-medium">
                View All →
              </button>
            </div>
          </div>

          <div className="p-3 space-y-2.5">
            {topGroups.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-400">
                No jobs ingested yet. Click &ldquo;Scan High-Priority Now&rdquo; to populate live vacancies.
              </div>
            ) : (
              topGroups.map((grp) => (
                <CompanyJobGroupCard
                  key={grp.company_id}
                  group={grp}
                  expanded={Boolean(expandedIds[grp.company_id])}
                  onToggleExpand={() =>
                    setExpandedIds((prev) => ({ ...prev, [grp.company_id]: !prev[grp.company_id] }))
                  }
                  onSelectJob={onSelectJob}
                  onToggleSave={toggleSaveJob}
                />
              ))
            )}
          </div>
        </div>

        {/* Right Rail: Recruitment Velocity & Latest Alerts */}
        <div className="space-y-5">
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b border-[#1E2534] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Flame className="w-4 h-4 text-amber-400" />
                <h2 className="text-sm font-semibold text-white">Recruitment Velocity</h2>
              </div>
              <button onClick={() => onNavigate('companies')} className="text-xs text-blue-400 hover:underline">
                Watchlist
              </button>
            </div>
            <div className="divide-y divide-[#1E2534]">
              {surging.map((c) => (
                <div key={c.id} className="px-4 py-3 flex items-center justify-between">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-white truncate">{c.name}</div>
                    <div className="text-[11px] text-slate-400 truncate">
                      {c.fresher_jobs_count} matched / {c.jobs_count} active
                    </div>
                  </div>
                  <span
                    className={`px-2 py-0.5 text-[10px] font-mono uppercase rounded border ${
                      c.velocity_trend === 'surging'
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                        : 'bg-blue-500/15 text-blue-300 border-blue-500/30'
                    }`}
                  >
                    +{c.velocity_7d} / 7d
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b border-[#1E2534] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Bell className="w-4 h-4 text-blue-400" />
                <h2 className="text-sm font-semibold text-white">Latest Alerts</h2>
              </div>
              <button onClick={() => onNavigate('notifications')} className="text-xs text-blue-400 hover:underline">
                All Alerts
              </button>
            </div>
            <div className="divide-y divide-[#1E2534]">
              {alerts.length === 0 ? (
                <div className="p-4 text-xs text-slate-400">
                  No new alerts queued yet. New P0/P1 vacancies discovered in upcoming scans appear here &amp; on Telegram.
                </div>
              ) : (
                alerts.slice(0, 6).map((a) => (
                  <div
                    key={a.id}
                    onClick={() => (a.job_id ? onSelectJob(a.job_id) : onNavigate('notifications'))}
                    className="p-3.5 hover:bg-[#161B26] cursor-pointer transition"
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span
                        className={`px-1.5 py-0.5 text-[10px] font-mono font-bold rounded ${
                          a.priority === 'P0'
                            ? 'bg-rose-500/20 text-rose-300'
                            : a.priority === 'P1'
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-slate-700 text-slate-300'
                        }`}
                      >
                        {a.priority}
                      </span>
                      <span className="text-[10px] font-mono text-slate-500">{formatIstDateTime(a.created_at)}</span>
                    </div>
                    <div className="text-xs font-medium text-white line-clamp-1">{a.title}</div>
                    <div className="text-[11px] text-slate-400 line-clamp-2 mt-0.5">{a.message}</div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 flex items-start gap-3">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <div className="text-xs text-slate-400">
              <strong className="text-slate-200">Zero Fabricated Data Guarantee:</strong> Every job links directly to its
              official company career page / ATS. Missing salaries or deadlines are marked{' '}
              <span className="text-slate-300 font-mono">Not disclosed</span>.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const KpiCard: React.FC<{
  label: string;
  value: number;
  sub: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
  onClick?: () => void;
}> = ({ label, value, sub, icon: Icon, accent, onClick }) => (
  <button
    onClick={onClick}
    className="text-left bg-[#11141C] hover:bg-[#151A25] border border-[#1E2534] hover:border-[#2C374E] rounded-xl p-4 transition"
  >
    <div className="flex items-center justify-between mb-2">
      <span className="text-[11px] font-medium text-slate-400 uppercase tracking-wider">{label}</span>
      <Icon className={`w-4 h-4 ${accent}`} />
    </div>
    <div className={`text-2xl font-mono font-bold tabular-nums ${accent}`}>{value.toLocaleString()}</div>
    <div className="text-[11px] text-slate-500 mt-1 truncate">{sub}</div>
  </button>
);
