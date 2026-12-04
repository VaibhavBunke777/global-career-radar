import React, { useEffect, useState } from 'react';
import {
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
  Clock,
  DollarSign,
  ExternalLink,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Zap,
} from 'lucide-react';
import { apiFetch } from '../api';
import { CompanyJobGroup } from '../types';
import { CompanyJobGroupCard } from './CompanyJobGroupCard';

interface Props {
  onSelectJob: (jobId: number) => void;
  refreshTick?: number;
  isRefreshing?: boolean;
  onTriggerLiveRefresh?: () => void;
}

const CATEGORIES = [
  'All',
  'AI Training & Evaluation',
  'AI-Assisted Dev & Automation',
  'Data, Quant & Analytics',
  'Research, Finance & Strategy',
  'Product, Growth & Ops',
  'Content, Design & Media AI',
];

const DIRECT_PLATFORMS = [
  {
    name: 'Mercor',
    pay: '$40 – $150+/hr (USD)',
    focus: 'AI Interviewer & Domain Expert Contracts (Finance, Quant, CS)',
    tip: 'Ideal for IITB + CFA L1 profile: apply for Quantitative / Finance / STEM LLM evaluation contracts.',
    url: 'https://mercor.com/jobs/',
  },
  {
    name: 'Outlier AI',
    pay: '$25 – $60/hr (USD)',
    focus: 'RLHF, Math/Code Reasoning & Financial Rubric Grading',
    tip: 'Use structured chain-of-thought verification & Python checks on reasoning prompts.',
    url: 'https://outlier.ai/',
  },
  {
    name: 'Alignerr (Labelbox)',
    pay: '$30 – $75/hr (USD)',
    focus: 'STEM, Data Science & Finance Model Evaluation',
    tip: 'Pass domain assessment once to unlock recurring async USD evaluation tasks.',
    url: 'https://www.alignerr.com/',
  },
  {
    name: 'Turing',
    pay: 'USD Hourly / Monthly Contracts',
    focus: 'Remote LLM Training, Python/TypeScript & Analytics',
    tip: 'Strong fit for C++/Python + AI minor; async remote contracts accessible from India.',
    url: 'https://www.turing.com/jobs',
  },
  {
    name: 'Micro1',
    pay: '$30 – $90/hr (USD)',
    focus: 'AI-vetted Remote Engineering & Data Contracts',
    tip: 'Quick AI technical screening unlocks direct foreign startup contracts.',
    url: 'https://www.micro1.ai/jobs',
  },
  {
    name: 'Toptal',
    pay: '$50 – $150/hr (USD)',
    focus: 'Remote Finance Modeling, Strategy & Engineering',
    tip: 'Target Management Consulting / Financial Modeling & Valuation freelance network.',
    url: 'https://www.toptal.com/talent/apply',
  },
  {
    name: 'DataAnnotation Tech',
    pay: '$20 – $45/hr (USD)',
    focus: 'AI Code & Analytical Reasoning Evaluation',
    tip: 'Flexible async hours compatible with college schedule.',
    url: 'https://www.dataannotation.tech/',
  },
  {
    name: 'Wellfound (Remote Global)',
    pay: 'USD / Equity',
    focus: 'Remote Startup Internships, Founder’s Office & AI Product',
    tip: 'Filter by "Remote - Anywhere" for foreign seed/Series-A internships & contracts.',
    url: 'https://wellfound.com/jobs',
  },
];

export const ForeignRemoteAIView: React.FC<Props> = ({
  onSelectJob,
  refreshTick = 0,
  isRefreshing = false,
  onTriggerLiveRefresh,
}) => {
  const [groups, setGroups] = useState<CompanyJobGroup[]>([]);
  const [totalCompanies, setTotalCompanies] = useState(0);
  const [totalJobs, setTotalJobs] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [expandedIds, setExpandedIds] = useState<Record<number, boolean>>({});

  const [q, setQ] = useState('');
  const [category, setCategory] = useState('All');
  const [internOrContractOnly, setInternOrContractOnly] = useState(false);
  const [salaryOnly, setSalaryOnly] = useState(false);
  const [officialAtsOnly, setOfficialAtsOnly] = useState(false);
  const [sortBy, setSortBy] = useState('ai_leverage');

  const load = async (targetPage = page) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        foreign_remote_ai_only: 'true',
        sort_by: sortBy,
        page: String(targetPage),
        page_size: '25',
      });
      if (q.trim()) params.set('q', q.trim());
      if (category !== 'All') params.set('ai_income_category', category);
      if (internOrContractOnly) params.set('employment_type', 'internship');
      if (salaryOnly) params.set('salary_disclosed_only', 'true');
      if (officialAtsOnly) params.set('official_ats_only', 'true');

      const res = await apiFetch<{
        total_companies: number;
        total_jobs: number;
        items: CompanyJobGroup[];
      }>(`/api/jobs/grouped?${params.toString()}`);
      setGroups(res.items);
      setTotalCompanies(res.total_companies);
      setTotalJobs(res.total_jobs);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(page);
  }, [page, category, internOrContractOnly, salaryOnly, officialAtsOnly, sortBy, refreshTick]);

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

  const allLoadedRoles = groups.flatMap((g) => g.roles);
  const highAiCount = allLoadedRoles.filter((r) => (r.ai_leverage_score || 0) >= 80).length;
  const paidCount = allLoadedRoles.filter((r) => r.salary_raw && r.salary_raw !== 'Not disclosed').length;
  const totalPages = Math.ceil(totalCompanies / 25);

  return (
    <div className="space-y-5">
      {/* Executive Banner */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-widest text-amber-400 mb-1">
              <Sparkles className="w-3.5 h-3.5" /> Foreign Remote • India-Accessible • AI-Leverage Income
            </div>
            <h1 className="text-xl font-bold text-white">
              Foreign Remote Jobs, Internships &amp; AI-Assisted Income Hub
            </h1>
            <p className="text-xs text-slate-400 mt-1 max-w-3xl">
              Every posting here is remote, accessible from India (US/EU-only restrictions stripped out), from foreign or
              worldwide-remote employers, and scored on how effectively AI workflows can accelerate delivery for strong
              USD/global income.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {onTriggerLiveRefresh && (
              <button
                onClick={onTriggerLiveRefresh}
                disabled={isRefreshing}
                className="flex items-center gap-1.5 px-3 py-2 bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 disabled:opacity-50 rounded-lg text-xs font-semibold text-emerald-300 transition"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
                {isRefreshing ? 'Fetching...' : 'Fetch Latest Remote'}
              </button>
            )}
            <button
              onClick={() => {
                setSortBy((s) => (s === 'newest' ? 'ai_leverage' : 'newest'));
                setPage(1);
              }}
              className={`flex items-center gap-1 px-3 py-2 rounded-lg border text-xs font-medium transition ${
                sortBy === 'newest'
                  ? 'bg-cyan-500/20 border-cyan-500/40 text-cyan-300'
                  : 'bg-[#090B10] border-[#1E2534] text-slate-300 hover:border-cyan-500/40'
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              Latest First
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

        {/* KPI Strip */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-2 border-t border-[#1E2534]">
          <MiniStat label="Foreign Remote Firms" value={totalCompanies} icon={Sparkles} accent="text-amber-400" />
          <MiniStat label="Live Remote Roles" value={totalJobs} icon={Zap} accent="text-cyan-400" />
          <MiniStat label="High AI Leverage (80+)" value={highAiCount} sub="on current page" icon={Zap} accent="text-emerald-400" />
          <MiniStat label="Disclosed Pay Roles" value={paidCount} sub="on current page" icon={DollarSign} accent="text-blue-400" />
        </div>

        {/* Search & Filters */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            load(1);
          }}
          className="flex flex-col sm:flex-row gap-2.5 pt-2"
        >
          <div className="relative flex-1">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search AI trainer, Python, quant, research, product, contract..."
              className="w-full bg-[#090B10] border border-[#1E2534] rounded-lg pl-9 pr-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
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
            <option value="ai_leverage">Sort: Highest AI Leverage</option>
            <option value="match_score">Sort: Highest Profile Match</option>
            <option value="most_roles">Sort: Most Open Roles</option>
            <option value="newest">Sort: Newest First</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 cursor-pointer">
            <input
              type="checkbox"
              checked={internOrContractOnly}
              onChange={(e) => {
                setInternOrContractOnly(e.target.checked);
                setPage(1);
              }}
            />
            Internships Only
          </label>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 cursor-pointer">
            <input
              type="checkbox"
              checked={salaryOnly}
              onChange={(e) => {
                setSalaryOnly(e.target.checked);
                setPage(1);
              }}
            />
            Pay Disclosed
          </label>
          <label
            title="Show only direct Official Company ATS boards (hides external boards like Himalayas/Jobicy/Remotive)"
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
          <button type="submit" className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg">
            Search
          </button>
        </form>

        {/* Category Pills */}
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((cat) => (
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
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* Grouped Foreign Remote Firm Dropdowns */}
      {loading ? (
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-10 text-center text-sm text-slate-400">
          Loading foreign remote AI-income opportunities...
        </div>
      ) : groups.length === 0 ? (
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-10 text-center text-sm text-slate-400">
          No foreign remote opportunities match these filters. Try resetting filters or switching category to All.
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
              showAiLeverage={true}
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

      {/* Direct Foreign AI-Income & Freelance Sign-Up Platforms */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-3">
        <div>
          <h2 className="text-sm font-bold text-white flex items-center gap-2">
            <ExternalLink className="w-4 h-4 text-emerald-400" /> Direct Foreign AI-Income &amp; Freelance Platforms
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Official sign-up portals for USD AI-evaluation, freelance consulting, and remote international contracts
            accessible from India (external portals — register once to unlock recurring tasks).
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
          {DIRECT_PLATFORMS.map((p) => (
            <a
              key={p.name}
              href={p.url}
              target="_blank"
              rel="noopener noreferrer"
              className="bg-[#090B10] hover:bg-[#151A25] border border-[#1E2534] hover:border-blue-500/40 rounded-lg p-3.5 flex flex-col justify-between gap-2 transition"
            >
              <div>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-white">{p.name}</span>
                  <ArrowUpRight className="w-3.5 h-3.5 text-blue-400" />
                </div>
                <div className="text-[11px] font-mono text-emerald-400 mt-0.5">{p.pay}</div>
                <div className="text-xs text-slate-300 mt-1.5 font-medium">{p.focus}</div>
                <div className="text-[11px] text-slate-500 mt-1">{p.tip}</div>
              </div>
            </a>
          ))}
        </div>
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
    {sub && <div className="text-[10px] text-slate-500">{sub}</div>}
  </div>
);
