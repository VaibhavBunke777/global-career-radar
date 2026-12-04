import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  Building2,
  ChevronDown,
  ChevronUp,
  Clock,
  Compass,
  ExternalLink,
  Landmark,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { apiFetch, formatIstDateTime } from '../api';
import { CompanyJobGroup, DubaiFinanceSummary } from '../types';
import { CompanyJobGroupCard } from './CompanyJobGroupCard';

interface Props {
  onSelectJob: (jobId: number) => void;
  refreshTick?: number;
  isRefreshing?: boolean;
  onTriggerLiveRefresh?: () => void;
  onTriggerStaleRefresh?: () => void;
}

const CATEGORIES = [
  'All',
  'Finance, Banking & Valuation',
  'Trading, Quant & Markets',
  'Business & Strategy Analyst',
  'Data, Risk & Compliance',
  'Fintech & Product',
];

const FRESHNESS_OPTIONS: { label: string; days: number | null }[] = [
  { label: 'All Active', days: null },
  { label: 'Last 24h', days: 1 },
  { label: 'Last 7d', days: 7 },
  { label: 'Last 30d', days: 30 },
];

const DUBAI_DIRECT_PORTALS = [
  {
    name: 'eFinancialCareers Dubai',
    badge: 'Finance & Trading Job Board',
    focus: 'Investment Banking, Asset Mgmt, Sales & Trading, Equity Research in DIFC/Dubai',
    url: 'https://www.efinancialcareers.com/jobs-United_Arab_Emirates-Dubai',
  },
  {
    name: 'DIFC Career & Financial Hub',
    badge: 'Dubai Financial District',
    focus: 'Global funds, boutique IB, family offices & FinTech licensed in DIFC',
    url: 'https://www.difc.ae/',
  },
  {
    name: 'ADIA (Abu Dhabi Investment Auth)',
    badge: 'Sovereign Wealth Fund',
    focus: 'Equities, Fixed Income, Quant Research, Private Equity & Real Assets',
    url: 'https://www.adia.ae/en/careers',
  },
  {
    name: 'Mubadala Investment Company',
    badge: 'UAE Sovereign Investor',
    focus: 'Direct Investments, Credit, Financial Planning & Strategy Analyst Tracks',
    url: 'https://www.mubadala.com/en/careers',
  },
  {
    name: 'Mashreq Bank Dubai',
    badge: 'Major Dubai Bank',
    focus: 'Corporate & Investment Banking, Treasury, Risk Analytics & Digital Banking',
    url: 'https://www.mashreq.com/en/uae/about-us/careers/',
  },
  {
    name: 'ADCB Careers',
    badge: 'UAE Commercial & IB',
    focus: 'Wholesale Banking, Treasury Markets, Financial Control & Business Analytics',
    url: 'https://www.adcbcareers.com/',
  },
  {
    name: 'Standard Chartered UAE',
    badge: 'International Bank (DIFC)',
    focus: 'MENA Corporate Finance, Financial Markets, Credit & Graduate Programmes',
    url: 'https://jobs.standardchartered.com/',
  },
  {
    name: 'HSBC Middle East / Dubai',
    badge: 'Global Banking & Markets',
    focus: 'MENA Investment Banking, Global Markets, Commercial Banking & Analyst Roles',
    url: 'https://www.hsbc.com/careers',
  },
];

export const DubaiFinanceView: React.FC<Props> = ({
  onSelectJob,
  refreshTick = 0,
  isRefreshing = false,
  onTriggerLiveRefresh,
  onTriggerStaleRefresh,
}) => {
  const [groups, setGroups] = useState<CompanyJobGroup[]>([]);
  const [summary, setSummary] = useState<DubaiFinanceSummary | null>(null);
  const [totalCompanies, setTotalCompanies] = useState(0);
  const [totalJobs, setTotalJobs] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [expandedIds, setExpandedIds] = useState<Record<number, boolean>>({});

  const [q, setQ] = useState('');
  const [category, setCategory] = useState('All');
  const [freshDays, setFreshDays] = useState<number | null>(null);
  const [excludeEmiratisation, setExcludeEmiratisation] = useState(true);
  const [fresherOnly, setFresherOnly] = useState(false);
  const [officialAtsOnly, setOfficialAtsOnly] = useState(false);
  const [includeAllDubaiRoles, setIncludeAllDubaiRoles] = useState(false);
  const [sortBy, setSortBy] = useState('newest');

  const staleAutoTriggeredRef = useRef(false);

  const load = async (targetPage = page) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        sort_by: sortBy,
        page: String(targetPage),
        page_size: '25',
      });
      if (includeAllDubaiRoles) {
        params.set('dubai_uae_only', 'true');
      } else {
        params.set('dubai_finance_only', 'true');
      }
      if (excludeEmiratisation) params.set('exclude_emiratisation', 'true');
      if (q.trim()) params.set('q', q.trim());
      if (category !== 'All') params.set('dubai_role_category', category);
      if (freshDays !== null) params.set('fresh_days', String(freshDays));
      if (fresherOnly) params.set('max_exp_years', '2');
      if (officialAtsOnly) params.set('official_ats_only', 'true');

      const [grpRes, sumRes] = await Promise.all([
        apiFetch<{
          total_companies: number;
          total_jobs: number;
          items: CompanyJobGroup[];
        }>(`/api/jobs/grouped?${params.toString()}`),
        apiFetch<DubaiFinanceSummary>('/api/jobs/dubai-finance/summary'),
      ]);

      setGroups(grpRes.items);
      setTotalCompanies(grpRes.total_companies);
      setTotalJobs(grpRes.total_jobs);
      setSummary(sumRes);

      // Auto-expand the first 3 firm cards so the newest Dubai openings are visible immediately
      const autoOpen: Record<number, boolean> = {};
      grpRes.items.slice(0, 3).forEach((g) => {
        autoOpen[g.company_id] = true;
      });
      setExpandedIds(autoOpen);

      if (!staleAutoTriggeredRef.current && onTriggerStaleRefresh && !isRefreshing) {
        staleAutoTriggeredRef.current = true;
        const intervalMs = (sumRes.auto_fetch_interval_minutes || 20) * 60 * 1000;
        const lastScanMs = sumRes.last_dubai_scan_at
          ? new Date(
              sumRes.last_dubai_scan_at.endsWith('Z') ? sumRes.last_dubai_scan_at : `${sumRes.last_dubai_scan_at}Z`
            ).getTime()
          : 0;
        if (!lastScanMs || Date.now() - lastScanMs > intervalMs) {
          onTriggerStaleRefresh();
        }
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(page);
  }, [
    page,
    category,
    freshDays,
    excludeEmiratisation,
    fresherOnly,
    officialAtsOnly,
    includeAllDubaiRoles,
    sortBy,
    refreshTick,
  ]);

  const toggleSave = async (e: React.MouseEvent, jobId: number) => {
    e.stopPropagation();
    const res = await apiFetch<{ is_saved: boolean }>(`/api/jobs/${jobId}/save`, { method: 'POST' });
    setGroups((prev) =>
      prev.map((g) => ({
        ...g,
        roles: g.roles.map((r) => (r.id === jobId ? { ...r, is_saved: res.is_saved } : r)),
      }))
    );
  };

  const anyExpanded = groups.some((g) => expandedIds[g.company_id]);
  const toggleAll = () => {
    if (anyExpanded) {
      setExpandedIds({});
    } else {
      const next: Record<number, boolean> = {};
      groups.forEach((g) => {
        next[g.company_id] = true;
      });
      setExpandedIds(next);
    }
  };

  const intervalMin = summary?.auto_fetch_interval_minutes ?? 20;
  const totalPages = Math.ceil(totalCompanies / 25);

  return (
    <div className="space-y-5">
      {/* Executive Header Banner */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-mono uppercase tracking-widest text-amber-400 mb-1.5">
              <Compass className="w-3.5 h-3.5" />
              <span>DUBAI &amp; UAE • DIFC / ADGM • AUTO-FETCH EVERY {intervalMin} MIN</span>
              <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[10px]">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                {summary?.scheduler_running ? 'Scheduler Online' : 'Live Sync Ready'}
              </span>
            </div>
            <h1 className="text-xl sm:text-2xl font-bold text-white">
              Dubai Finance, Trading &amp; Business Analyst Hub
            </h1>
            <p className="text-xs text-slate-400 mt-1 max-w-3xl">
              Newest live openings across Dubai/UAE banks, trading &amp; quant desks, fintechs, consultancies, and
              corporate analytics teams — sorted newest first with automatic Emiratisation filtering.
            </p>
            <div className="text-[11px] font-mono text-slate-500 mt-1.5">
              Last Dubai Sync:{' '}
              <span className="text-slate-300">{formatIstDateTime(summary?.last_dubai_scan_at)}</span>
              {summary && summary.emiratisation_filtered_count > 0 && (
                <span className="ml-2 text-amber-400/90">
                  • {summary.emiratisation_filtered_count} UAE-Nationals-Only roles auto-hidden
                </span>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {onTriggerLiveRefresh && (
              <button
                onClick={onTriggerLiveRefresh}
                disabled={isRefreshing}
                className="flex items-center gap-1.5 px-3.5 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 rounded-lg text-xs font-semibold text-white transition shadow-sm"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
                {isRefreshing ? 'Fetching Dubai Boards...' : 'Fetch New Dubai Jobs'}
              </button>
            )}
            <button
              onClick={() => {
                setSortBy((s) => (s === 'newest' ? 'match_score' : 'newest'));
                setPage(1);
              }}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-lg border text-xs font-medium transition ${
                sortBy === 'newest'
                  ? 'bg-amber-500/20 border-amber-500/40 text-amber-300'
                  : 'bg-[#090B10] border-[#1E2534] text-slate-300 hover:border-amber-500/40'
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              {sortBy === 'newest' ? 'Newest First' : 'Best Match'}
            </button>
            {groups.length > 0 && (
              <button
                onClick={toggleAll}
                className="flex items-center gap-1 px-3 py-2 bg-[#090B10] border border-[#1E2534] hover:border-blue-500/40 rounded-lg text-xs text-slate-200"
              >
                {anyExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                {anyExpanded ? 'Collapse All' : 'Expand All'}
              </button>
            )}
          </div>
        </div>

        {/* 4-Card KPI Strip */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-2 border-t border-[#1E2534]">
          <MiniStat
            label="Live Dubai Finance Roles"
            value={totalJobs}
            sub={includeAllDubaiRoles ? 'All Dubai/UAE categories' : 'Finance, Trading & Analyst'}
            icon={Landmark}
            accent="text-amber-400"
          />
          <MiniStat
            label="Active Hiring Firms"
            value={totalCompanies}
            sub={`${summary?.companies_with_openings ?? totalCompanies} firms with Dubai finance roles`}
            icon={Building2}
            accent="text-cyan-400"
          />
          <MiniStat
            label="New This Week (7d)"
            value={summary?.new_7d_count ?? 0}
            sub={`+${summary?.new_24h_count ?? 0} in 24h`}
            icon={Sparkles}
            accent="text-emerald-400"
          />
          <MiniStat
            label="Auto-Monitored Dubai Feeds"
            value={summary?.monitored_dubai_sources ?? 0}
            sub={`Checks every ${intervalMin}m`}
            icon={Activity}
            accent="text-blue-400"
          />
        </div>

        {/* Search & Smart Filters */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            load(1);
          }}
          className="flex flex-col sm:flex-row flex-wrap gap-2.5 pt-2"
        >
          <div className="relative flex-1 min-w-[240px]">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search business analyst, financial analyst, trading, quant, treasury, DIFC, valuation..."
              className="w-full bg-[#090B10] border border-[#1E2534] rounded-lg pl-9 pr-3 py-2 text-xs text-white focus:outline-none focus:border-amber-500"
            />
          </div>
          <select
            value={sortBy}
            onChange={(e) => {
              setSortBy(e.target.value);
              setPage(1);
            }}
            className="bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 text-xs text-white"
          >
            <option value="newest">Sort: Newest Openings First</option>
            <option value="match_score">Sort: Highest Profile Match</option>
            <option value="most_roles">Sort: Most Open Roles</option>
            <option value="prestige">Sort: Highest Prestige</option>
          </select>
          <label
            title={`Hide roles restricted exclusively to Emirati nationals (${summary?.emiratisation_filtered_count ?? 0} filtered)`}
            className={`flex items-center gap-1.5 text-xs rounded-lg px-3 py-2 cursor-pointer border transition ${
              excludeEmiratisation
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                : 'text-slate-300 bg-[#090B10] border-[#1E2534]'
            }`}
          >
            <input
              type="checkbox"
              checked={excludeEmiratisation}
              onChange={(e) => {
                setExcludeEmiratisation(e.target.checked);
                setPage(1);
              }}
            />
            Hide UAE Nationals Only ({summary?.emiratisation_filtered_count ?? 0})
          </label>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 cursor-pointer">
            <input
              type="checkbox"
              checked={fresherOnly}
              onChange={(e) => {
                setFresherOnly(e.target.checked);
                setPage(1);
              }}
            />
            Fresher / 0–2 Yrs Only
          </label>
          <label
            title="Show only direct Official Company ATS boards (hides external aggregator boards)"
            className={`flex items-center gap-1.5 text-xs rounded-lg px-3 py-2 cursor-pointer border transition ${
              officialAtsOnly
                ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                : 'text-slate-300 bg-[#090B10] border-[#1E2534]'
            }`}
          >
            <input
              type="checkbox"
              checked={officialAtsOnly}
              onChange={(e) => {
                setOfficialAtsOnly(e.target.checked);
                setPage(1);
              }}
            />
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            Direct Company ATS Only
          </label>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 cursor-pointer">
            <input
              type="checkbox"
              checked={includeAllDubaiRoles}
              onChange={(e) => {
                setIncludeAllDubaiRoles(e.target.checked);
                setPage(1);
              }}
            />
            All Dubai/UAE Roles
          </label>
          <button
            type="submit"
            className="px-4 py-2 bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold rounded-lg"
          >
            Search
          </button>
        </form>

        {/* Freshness & Role Category Pills */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-2.5">
          <div className="flex flex-wrap gap-1.5">
            {CATEGORIES.map((cat) => {
              const cnt =
                cat === 'All'
                  ? summary?.total_dubai_finance_jobs ?? totalJobs
                  : summary?.by_category?.[cat] ?? 0;
              return (
                <button
                  key={cat}
                  onClick={() => {
                    setCategory(cat);
                    setPage(1);
                  }}
                  className={`px-2.5 py-1 rounded text-xs font-medium border transition ${
                    category === cat
                      ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                      : 'bg-[#090B10] text-slate-400 border-[#1E2534] hover:text-slate-200'
                  }`}
                >
                  {cat}{' '}
                  <span className="font-mono text-[10px] opacity-80 ml-0.5">({cnt})</span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <span className="text-[10px] font-mono uppercase text-slate-500 mr-1">Freshness:</span>
            {FRESHNESS_OPTIONS.map((opt) => (
              <button
                key={opt.label}
                onClick={() => {
                  setFreshDays(opt.days);
                  setPage(1);
                }}
                className={`px-2 py-1 rounded text-[11px] font-medium border transition ${
                  freshDays === opt.days
                    ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                    : 'bg-[#090B10] text-slate-400 border-[#1E2534] hover:text-slate-200'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Grouped Dubai Firm Cards */}
      {loading ? (
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-10 text-center text-sm text-slate-400">
          Loading newest Dubai Finance, Trading &amp; Analyst openings...
        </div>
      ) : groups.length === 0 ? (
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-10 text-center space-y-3">
          <div className="text-sm text-slate-300">
            No Dubai openings match the current filters.
          </div>
          <div className="flex items-center justify-center gap-2">
            <button
              onClick={() => {
                setQ('');
                setCategory('All');
                setFreshDays(null);
                setFresherOnly(false);
                setOfficialAtsOnly(false);
                setIncludeAllDubaiRoles(false);
                setPage(1);
              }}
              className="px-3 py-1.5 bg-[#161B26] border border-[#1E2534] text-xs text-slate-200 rounded-lg"
            >
              Reset Filters
            </button>
            {onTriggerLiveRefresh && (
              <button
                onClick={onTriggerLiveRefresh}
                className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold text-white rounded-lg"
              >
                Fetch New Dubai Jobs Now
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-2.5">
          {groups.map((grp) => (
            <CompanyJobGroupCard
              key={grp.company_id}
              group={grp}
              expanded={Boolean(expandedIds[grp.company_id])}
              onToggleExpand={() =>
                setExpandedIds((prev) => ({ ...prev, [grp.company_id]: !prev[grp.company_id] }))
              }
              onSelectJob={onSelectJob}
              onToggleSave={toggleSave}
              showDubaiMeta={true}
            />
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-slate-400">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="px-3 py-1.5 bg-[#11141C] border border-[#1E2534] rounded disabled:opacity-40"
          >
            ← Previous
          </button>
          <span className="font-mono">
            Page {page} of {totalPages}
          </span>
          <button
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="px-3 py-1.5 bg-[#11141C] border border-[#1E2534] rounded disabled:opacity-40"
          >
            Next →
          </button>
        </div>
      )}

      {/* Direct Dubai Finance, Banking & Trading Career Portals */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-3">
        <div>
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <ExternalLink className="w-4 h-4 text-amber-400" /> Direct Dubai Finance, Banking &amp; Trading Career Portals
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Key DIFC, Abu Dhabi sovereign funds, and MENA banking portals to pair with our automated 20-minute ATS radar.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
          {DUBAI_DIRECT_PORTALS.map((p) => (
            <a
              key={p.name}
              href={p.url}
              target="_blank"
              rel="noopener noreferrer"
              className="bg-[#090B10] hover:bg-[#151A25] border border-[#1E2534] hover:border-amber-500/40 rounded-lg p-3.5 flex flex-col justify-between gap-2 transition"
            >
              <div>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-white">{p.name}</span>
                  <ArrowUpRight className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                </div>
                <div className="text-[11px] font-mono text-emerald-400 mt-0.5">{p.badge}</div>
                <div className="text-xs text-slate-300 mt-1.5">{p.focus}</div>
              </div>
            </a>
          ))}
        </div>
      </div>

      {/* Attribution Footer */}
      <div className="text-[11px] text-slate-500 text-center pb-2">
        Aggregated UAE feed powered by{' '}
        <a
          href="https://devglobaljobs.com"
          target="_blank"
          rel="noopener noreferrer"
          className="text-amber-400 hover:underline"
        >
          Dev Global Jobs
        </a>{' '}
        alongside direct official company ATS boards (Workday, Oracle HCM, Greenhouse, Ashby, SmartRecruiters, Workable,
        Goldman Sachs Higher).
      </div>
    </div>
  );
};

const MiniStat: React.FC<{
  label: string;
  value: number;
  sub?: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
}> = ({ label, value, sub, icon: Icon, accent }) => (
  <div className="bg-[#090B10] border border-[#1E2534] rounded-lg p-3">
    <div className="flex items-center justify-between text-[10px] font-mono uppercase text-slate-400">
      <span>{label}</span>
      <Icon className={`w-3.5 h-3.5 ${accent}`} />
    </div>
    <div className={`text-xl font-mono font-bold mt-1 ${accent}`}>{value.toLocaleString()}</div>
    {sub && <div className="text-[10px] text-slate-500 truncate">{sub}</div>}
  </div>
);
