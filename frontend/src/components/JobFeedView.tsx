import React, { useEffect, useState } from 'react';
import {
  ArrowUpRight,
  Bookmark,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Copy,
  ExternalLink,
  Filter,
  Globe2,
  Layers,
  List,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { apiFetch, eligibilityBadge, formatShortDate, scoreBadgeColor } from '../api';
import { CompanyJobGroup, Job } from '../types';
import { CompanyJobGroupCard } from './CompanyJobGroupCard';

interface Props {
  title: string;
  subtitle: string;
  presetIndustry?: string;
  presetIndiaOnly?: boolean;
  presetInternational?: boolean;
  presetSavedOnly?: boolean;
  refreshTick?: number;
  forceNewestTick?: number;
  isRefreshing?: boolean;
  onTriggerLiveRefresh?: () => void;
  onSelectJob: (jobId: number) => void;
}

const INDIA_CITIES = [
  'Mumbai',
  'Bengaluru',
  'Hyderabad',
  'Gurugram',
  'Pune',
  'Noida',
  'Chennai',
  'GIFT City',
  'Remote',
];

const NL_EXAMPLES = [
  'Show me all finance analyst jobs in Singapore and London suitable for 2027 graduates',
  'Quantitative trading or researcher internships for freshers',
  'Product analyst or APM roles in India',
  'Remote fintech strategy roles',
];

const INTL_MARKETS = [
  'United States',
  'United Kingdom',
  'Singapore',
  'UAE',
  'Hong Kong',
  'Switzerland',
  'Germany',
  'Netherlands',
  'France',
  'Ireland',
  'Canada',
  'Australia',
  'Japan',
];

export const JobFeedView: React.FC<Props> = ({
  title,
  subtitle,
  presetIndustry,
  presetIndiaOnly,
  presetInternational,
  presetSavedOnly,
  refreshTick = 0,
  forceNewestTick = 0,
  isRefreshing = false,
  onTriggerLiveRefresh,
  onSelectJob,
}) => {
  const [viewMode, setViewMode] = useState<'grouped' | 'flat'>('grouped');
  const [groups, setGroups] = useState<CompanyJobGroup[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [totalCompanies, setTotalCompanies] = useState(0);
  const [totalJobs, setTotalJobs] = useState(0);
  const [expandedIds, setExpandedIds] = useState<Record<number, boolean>>({});
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);

  const [nlQuery, setNlQuery] = useState('');
  const [keyword, setKeyword] = useState('');
  const [company, setCompany] = useState('');
  const [industry, setIndustry] = useState(presetIndustry || '');
  const [country, setCountry] = useState('');
  const [city, setCity] = useState('');
  const [empType, setEmpType] = useState('');
  const [workMode, setWorkMode] = useState('');
  const [eligStatus, setEligStatus] = useState('');
  const [visaSponsor, setVisaSponsor] = useState('');
  const [minScore, setMinScore] = useState<string>(presetSavedOnly ? '' : '55');
  const [maxExp, setMaxExp] = useState('');
  const [gradYear, setGradYear] = useState('');
  const [appliedStatus, setAppliedStatus] = useState('');
  const [salaryOnly, setSalaryOnly] = useState(false);
  const [officialAtsOnly, setOfficialAtsOnly] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [sortBy, setSortBy] = useState('india_first');
  const [showFilters, setShowFilters] = useState(false);
  const [parsedChips, setParsedChips] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    setIndustry(presetIndustry || '');
    setCountry('');
    setCity('');
    setPage(1);
    setExpandedIds({});
  }, [presetIndustry, presetIndiaOnly, presetInternational, presetSavedOnly]);

  const fetchFeed = async (targetPage = page) => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (nlQuery.trim()) params.set('nl_q', nlQuery.trim());
      if (keyword.trim()) params.set('q', keyword.trim());
      if (company.trim()) params.set('company', company.trim());
      if (industry) params.set('industry', industry);
      if (country) params.set('country', country);
      if (city.trim()) params.set('city', city.trim());
      if (empType) params.set('employment_type', empType);
      if (workMode) params.set('work_mode', workMode);
      if (eligStatus) params.set('eligibility_status', eligStatus);
      if (visaSponsor) params.set('visa_sponsorship', visaSponsor);
      if (minScore) params.set('min_score', minScore);
      if (maxExp) params.set('max_exp_years', maxExp);
      if (gradYear) params.set('grad_year', gradYear);
      if (appliedStatus) params.set('applied_status', appliedStatus);
      if (salaryOnly) params.set('salary_disclosed_only', 'true');
      if (officialAtsOnly) params.set('official_ats_only', 'true');
      if (presetIndiaOnly) params.set('india_only', 'true');
      if (presetInternational) params.set('international_only', 'true');
      if (presetSavedOnly) params.set('saved_only', 'true');
      params.set('sort_by', sortBy);
      params.set('page', String(targetPage));
      params.set('page_size', '25');

      if (viewMode === 'grouped') {
        const res = await apiFetch<{
          total_companies: number;
          total_jobs: number;
          items: CompanyJobGroup[];
          parsed_nl: Record<string, unknown> | null;
        }>(`/api/jobs/grouped?${params.toString()}`);
        setGroups(res.items);
        setTotalCompanies(res.total_companies);
        setTotalJobs(res.total_jobs);
        setParsedChips(res.parsed_nl);
      } else {
        const res = await apiFetch<{
          total: number;
          items: Job[];
          parsed_nl: Record<string, unknown> | null;
        }>(`/api/jobs?${params.toString()}`);
        setJobs(res.items);
        setTotalJobs(res.total);
        setTotalCompanies(0);
        setParsedChips(res.parsed_nl);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (forceNewestTick > 0) {
      setSortBy('newest');
      setMinScore('');
      setPage(1);
    }
  }, [forceNewestTick]);

  useEffect(() => {
    fetchFeed(page);
  }, [
    page,
    viewMode,
    industry,
    country,
    city,
    empType,
    workMode,
    eligStatus,
    visaSponsor,
    minScore,
    maxExp,
    gradYear,
    appliedStatus,
    salaryOnly,
    officialAtsOnly,
    sortBy,
    presetIndiaOnly,
    presetInternational,
    presetSavedOnly,
    refreshTick,
  ]);

  const handleCopyCompanyRole = async (e: React.MouseEvent, jobId: number, companyName: string, roleTitle: string) => {
    e.stopPropagation();
    await navigator.clipboard.writeText(`${companyName} — ${roleTitle}`);
    setCopiedId(jobId);
    setTimeout(() => setCopiedId((prev) => (prev === jobId ? null : prev)), 1800);
  };

  const toggleSave = async (e: React.MouseEvent, jobId: number) => {
    e.stopPropagation();
    const res = await apiFetch<{ is_saved: boolean }>(`/api/jobs/${jobId}/save`, { method: 'POST' });
    setJobs((prev) => prev.map((j) => (j.id === jobId ? { ...j, is_saved: res.is_saved } : j)));
    setGroups((prev) =>
      prev.map((g) => ({
        ...g,
        roles: g.roles.map((r) => (r.id === jobId ? { ...r, is_saved: res.is_saved } : r)),
      }))
    );
  };

  const resetFilters = () => {
    setNlQuery('');
    setKeyword('');
    setCompany('');
    setIndustry(presetIndustry || '');
    setCountry('');
    setCity('');
    setEmpType('');
    setWorkMode('');
    setEligStatus('');
    setVisaSponsor('');
    setMinScore('');
    setMaxExp('');
    setGradYear('');
    setAppliedStatus('');
    setSalaryOnly(false);
    setOfficialAtsOnly(false);
    setPage(1);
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

  const visibleRolesCount = groups.reduce((acc, g) => acc + g.roles_count, 0);
  const totalPages = viewMode === 'grouped' ? Math.ceil(totalCompanies / 25) : Math.ceil(totalJobs / 25);

  return (
    <div className="space-y-4">
      {/* Header & Natural Language Search */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-4">
          <div>
            <h1 className="text-lg font-bold text-white flex items-center gap-2">
              {presetInternational && <Globe2 className="w-5 h-5 text-indigo-400" />}
              {title}
            </h1>
            <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="text-xs font-mono text-slate-400 mr-2">
              {viewMode === 'grouped' ? (
                <>
                  Showing <span className="text-white font-semibold">{groups.length}</span> firms (
                  <span className="text-blue-300">{visibleRolesCount}</span> roles) of{' '}
                  <span className="text-white font-semibold">{totalCompanies}</span> firms (
                  <span className="text-white font-semibold">{totalJobs.toLocaleString()}</span> active)
                </>
              ) : (
                <>
                  Showing <span className="text-white font-semibold">{jobs.length}</span> of{' '}
                  <span className="text-white font-semibold">{totalJobs.toLocaleString()}</span> active roles
                </>
              )}
            </div>
            {onTriggerLiveRefresh && (
              <button
                onClick={onTriggerLiveRefresh}
                disabled={isRefreshing}
                className="flex items-center gap-1 px-2.5 py-1.5 bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 disabled:opacity-50 rounded-lg text-xs font-medium text-emerald-300 transition"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
                {isRefreshing ? 'Fetching...' : 'Fetch Latest'}
              </button>
            )}
            <button
              onClick={() => {
                setOfficialAtsOnly((v) => !v);
                setPage(1);
              }}
              title="Show only verified direct company Official ATS links (hides external aggregator boards)"
              className={`flex items-center gap-1 px-2.5 py-1.5 rounded-lg border text-xs font-medium transition ${
                officialAtsOnly
                  ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                  : 'bg-[#090B10] border-[#1E2534] text-slate-300 hover:border-emerald-500/40'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              Direct Company ATS Only
            </button>
            <button
              onClick={() => {
                setSortBy((s) => (s === 'newest' ? 'india_first' : 'newest'));
                setPage(1);
              }}
              className={`flex items-center gap-1 px-2.5 py-1.5 rounded-lg border text-xs font-medium transition ${
                sortBy === 'newest'
                  ? 'bg-cyan-500/20 border-cyan-500/40 text-cyan-300'
                  : 'bg-[#090B10] border-[#1E2534] text-slate-300 hover:border-cyan-500/40'
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              Latest First
            </button>
            {viewMode === 'grouped' && groups.length > 0 && (
              <button
                onClick={toggleAll}
                className="flex items-center gap-1 px-2.5 py-1.5 bg-[#090B10] border border-[#1E2534] hover:border-blue-500/40 rounded-lg text-xs text-slate-300"
              >
                {anyExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                {anyExpanded ? 'Collapse All' : 'Expand All'}
              </button>
            )}
            <div className="flex bg-[#090B10] border border-[#1E2534] rounded-lg p-0.5 text-xs">
              <button
                onClick={() => {
                  setViewMode('grouped');
                  setPage(1);
                }}
                className={`flex items-center gap-1 px-2.5 py-1 rounded ${
                  viewMode === 'grouped' ? 'bg-blue-600 text-white font-medium' : 'text-slate-400'
                }`}
              >
                <Layers className="w-3.5 h-3.5" /> By Firm
              </button>
              <button
                onClick={() => {
                  setViewMode('flat');
                  setPage(1);
                }}
                className={`flex items-center gap-1 px-2.5 py-1 rounded ${
                  viewMode === 'flat' ? 'bg-blue-600 text-white font-medium' : 'text-slate-400'
                }`}
              >
                <List className="w-3.5 h-3.5" /> Flat
              </button>
            </div>
          </div>
        </div>

        {/* Natural Language Search Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            fetchFeed(1);
          }}
          className="flex flex-col sm:flex-row gap-2"
        >
          <div className="relative flex-1">
            <Sparkles className="w-4 h-4 text-blue-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={nlQuery}
              onChange={(e) => setNlQuery(e.target.value)}
              placeholder='Natural-language search: "Show me all finance analyst jobs in Singapore and London suitable for 2027 graduates"'
              className="w-full bg-[#090B10] border border-[#1E2534] focus:border-blue-500 rounded-lg pl-10 pr-4 py-2.5 text-xs sm:text-sm text-white placeholder-slate-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="px-4 py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg flex items-center justify-center gap-1.5 transition"
          >
            <Search className="w-3.5 h-3.5" /> Search
          </button>
          <button
            type="button"
            onClick={() => setShowFilters((s) => !s)}
            className={`px-3.5 py-2.5 border rounded-lg text-xs font-medium flex items-center justify-center gap-1.5 transition ${
              showFilters
                ? 'bg-blue-600/15 border-blue-500/40 text-blue-300'
                : 'bg-[#161B26] border-[#1E2534] text-slate-300 hover:bg-[#1E2534]'
            }`}
          >
            <Filter className="w-3.5 h-3.5" /> Filters
          </button>
        </form>

        {/* Quick NL Examples */}
        <div className="flex flex-wrap items-center gap-1.5 mt-2.5">
          <span className="text-[10px] font-mono text-slate-500 uppercase">Try:</span>
          {NL_EXAMPLES.map((ex) => (
            <button
              key={ex}
              onClick={() => {
                setNlQuery(ex);
                setMinScore('');
                setPage(1);
                setTimeout(() => fetchFeed(1), 50);
              }}
              className="text-[11px] text-slate-400 hover:text-blue-300 bg-[#090B10] border border-[#1E2534] rounded px-2 py-0.5 transition truncate max-w-xs"
            >
              {ex}
            </button>
          ))}
        </div>

        {parsedChips && (
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px] font-mono text-blue-300">
            <span className="text-slate-500">AI Parsed:</span>
            <span className="bg-blue-500/10 border border-blue-500/30 rounded px-2 py-0.5">
              {JSON.stringify(parsedChips)}
            </span>
          </div>
        )}

        {/* India Quick City Selector */}
        {presetIndiaOnly && (
          <div className="mt-3 pt-3 border-t border-[#1E2534] flex flex-wrap gap-1.5">
            <button
              onClick={() => {
                setCity('');
                setWorkMode('');
                setPage(1);
              }}
              className={`px-2.5 py-1 rounded text-xs font-medium border ${
                city === '' && workMode === ''
                  ? 'bg-emerald-600/20 text-emerald-300 border-emerald-500/40'
                  : 'bg-[#090B10] text-slate-400 border-[#1E2534]'
              }`}
            >
              All India + Remote
            </button>
            {INDIA_CITIES.map((c) => (
              <button
                key={c}
                onClick={() => {
                  if (c === 'Remote') {
                    setCity('');
                    setWorkMode('remote');
                  } else {
                    setWorkMode('');
                    setCity(c);
                  }
                  setPage(1);
                }}
                className={`px-2.5 py-1 rounded text-xs font-medium border transition ${
                  (c === 'Remote' ? workMode === 'remote' : city === c)
                    ? 'bg-emerald-600/20 text-emerald-300 border-emerald-500/40'
                    : 'bg-[#090B10] text-slate-400 border-[#1E2534] hover:text-slate-200'
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        )}

        {/* International Quick Market Selector */}
        {presetInternational && (
          <div className="mt-3 pt-3 border-t border-[#1E2534] flex flex-wrap gap-1.5">
            <button
              onClick={() => setCountry('')}
              className={`px-2.5 py-1 rounded text-xs font-medium border ${
                country === ''
                  ? 'bg-indigo-600/20 text-indigo-300 border-indigo-500/40'
                  : 'bg-[#090B10] text-slate-400 border-[#1E2534]'
              }`}
            >
              All Global Markets
            </button>
            {INTL_MARKETS.map((m) => (
              <button
                key={m}
                onClick={() => setCountry(m)}
                className={`px-2.5 py-1 rounded text-xs font-medium border transition ${
                  country === m
                    ? 'bg-indigo-600/20 text-indigo-300 border-indigo-500/40'
                    : 'bg-[#090B10] text-slate-400 border-[#1E2534] hover:text-slate-200'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        )}

        {/* Full 15-Filter Panel */}
        {showFilters && (
          <div className="mt-4 pt-4 border-t border-[#1E2534] grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            <input
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              placeholder="Job title / keyword"
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            />
            <input
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              placeholder="Company name"
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            />
            <select
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">All Industries</option>
              <option value="Finance">Finance &amp; IB</option>
              <option value="Quant & Trading">Quant &amp; Trading</option>
              <option value="Consulting">Consulting &amp; Strategy</option>
              <option value="Product & Technology">Product &amp; Tech</option>
              <option value="Fintech">Fintech</option>
              <option value="AI & Business">AI &amp; Business</option>
            </select>
            <input
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              placeholder="Country (e.g. India, Singapore)"
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            />
            <input
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="City (e.g. Mumbai, London)"
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            />
            <select
              value={empType}
              onChange={(e) => setEmpType(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">All Employment Types</option>
              <option value="full_time">Full-Time</option>
              <option value="internship">Internship / Off-Cycle</option>
              <option value="graduate_program">Graduate Program</option>
            </select>
            <select
              value={workMode}
              onChange={(e) => setWorkMode(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">Any Work Mode</option>
              <option value="onsite">On-site</option>
              <option value="hybrid">Hybrid</option>
              <option value="remote">Remote</option>
            </select>
            <select
              value={eligStatus}
              onChange={(e) => setEligStatus(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">All Eligibility</option>
              <option value="confirmed_eligible">Confirmed Eligible</option>
              <option value="potentially_eligible">Requires Verification</option>
              <option value="likely_ineligible">Likely Ineligible</option>
            </select>
            <select
              value={visaSponsor}
              onChange={(e) => setVisaSponsor(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">Work Auth / Visa (Any)</option>
              <option value="yes">Visa Sponsorship Indicated</option>
              <option value="not_required">India / Remote Eligible</option>
              <option value="unknown">Undisclosed</option>
            </select>
            <select
              value={minScore}
              onChange={(e) => setMinScore(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">Any Match Score</option>
              <option value="85">85+ (Excellent)</option>
              <option value="70">70+ (Strong)</option>
              <option value="55">55+ (Possible)</option>
            </select>
            <select
              value={maxExp}
              onChange={(e) => setMaxExp(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">Experience (Any)</option>
              <option value="1">0–1 yrs (Fresher)</option>
              <option value="2">0–2 yrs</option>
              <option value="3">0–3 yrs</option>
            </select>
            <input
              value={gradYear}
              onChange={(e) => setGradYear(e.target.value)}
              placeholder="Grad Year (e.g. 2027)"
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            />
            <select
              value={appliedStatus}
              onChange={(e) => setAppliedStatus(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="">Application Status (Any)</option>
              <option value="Applied">Applied</option>
              <option value="Online Assessment">Online Assessment</option>
              <option value="Interview">Interview</option>
              <option value="Offer">Offer</option>
            </select>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
            >
              <option value="india_first">Sort: India Jobs First</option>
              <option value="match_score">Sort: Highest Match Score</option>
              <option value="most_roles">Sort: Most Open Roles</option>
              <option value="newest">Sort: Newest First</option>
              <option value="prestige">Sort: Most Prestigious Employers</option>
              <option value="deadline">Sort: Closest Deadline</option>
              <option value="salary">Sort: Salary Disclosed First</option>
            </select>
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={salaryOnly}
                  onChange={(e) => setSalaryOnly(e.target.checked)}
                  className="rounded border-slate-600"
                />
                Salary only
              </label>
              <button
                onClick={resetFilters}
                className="text-xs text-slate-400 hover:text-white flex items-center gap-1"
              >
                <X className="w-3 h-3" /> Reset
              </button>
            </div>
            <button
              onClick={() => {
                setPage(1);
                fetchFeed(1);
              }}
              className="col-span-full sm:col-span-1 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded px-3 py-1.5"
            >
              Apply Text Filters
            </button>
          </div>
        )}
      </div>

      {/* Results List */}
      {loading ? (
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-10 text-center text-sm text-slate-400">
          Loading opportunities...
        </div>
      ) : viewMode === 'grouped' ? (
        groups.length === 0 ? (
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-10 text-center text-sm text-slate-400">
            No active firms match the selected filters. Try lowering the minimum score or clearing filters.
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
              />
            ))}
          </div>
        )
      ) : (
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl overflow-hidden">
          {jobs.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-400">
              No active vacancies match the selected filters.
            </div>
          ) : (
            <div className="divide-y divide-[#1E2534]">
              {jobs.map((job) => {
                const elig = eligibilityBadge(job.eligibility_status);
                return (
                  <div
                    key={job.id}
                    onClick={() => onSelectJob(job.id)}
                    className="p-4 hover:bg-[#161B26] cursor-pointer transition flex flex-col md:flex-row md:items-center justify-between gap-3"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-mono font-semibold text-blue-400">{job.company_name}</span>
                        {job.is_fresh_24h && (
                          <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                            NEW
                          </span>
                        )}
                        <span className="text-[11px] px-1.5 py-0.5 rounded bg-[#1B2230] text-slate-300">
                          {job.industry}
                        </span>
                        <span className={`text-[10px] px-1.5 py-0.5 rounded border font-medium ${elig.cls}`}>
                          {elig.label}
                        </span>
                        {job.is_international && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                            {job.country}
                          </span>
                        )}
                        {job.apply_channel === 'external_board' ? (
                          <span className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/35">
                            <ExternalLink className="w-2.5 h-2.5" /> External Board • Free
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/35">
                            <ShieldCheck className="w-2.5 h-2.5" /> Official ATS • Free
                          </span>
                        )}
                      </div>
                      <h3 className="text-sm font-semibold text-white">{job.title}</h3>
                      <div className="flex flex-wrap items-center gap-2.5 text-xs text-slate-400">
                        <span>{job.location_raw || job.country}</span>
                        <span>•</span>
                        <span>Exp: {job.experience_text}</span>
                        <span>•</span>
                        <span>Salary: {job.salary_raw}</span>
                        <span>•</span>
                        <span className="text-slate-500">
                          Posted: {formatShortDate(job.posted_at)} | Resume: {job.recommended_resume_track}
                        </span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2.5 shrink-0">
                      <div
                        className={`px-2.5 py-1 rounded border text-xs font-mono font-bold tabular-nums ${scoreBadgeColor(
                          job.match_score
                        )}`}
                      >
                        {job.match_score}
                      </div>
                      <button
                        onClick={(e) => toggleSave(e, job.id)}
                        title="Save Job"
                        className={`p-1.5 rounded border transition ${
                          job.is_saved
                            ? 'bg-amber-500/20 border-amber-500/40 text-amber-300'
                            : 'bg-[#090B10] border-[#1E2534] text-slate-400 hover:text-white'
                        }`}
                      >
                        <Bookmark className="w-3.5 h-3.5" />
                      </button>
                      {job.apply_channel === 'external_board' && (
                        <>
                          <button
                            onClick={(e) => handleCopyCompanyRole(e, job.id, job.company_name, job.title)}
                            title="Copy Company + Role title to apply directly on firm's career page"
                            className="flex items-center gap-1 px-2 py-1.5 rounded border border-[#273145] bg-[#161B26] hover:bg-[#1E2534] text-slate-200 text-xs transition"
                          >
                            {copiedId === job.id ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3 text-amber-300" />}
                            {copiedId === job.id ? 'Copied' : 'Copy Co+Role'}
                          </button>
                          {(job.company_career_page_url || job.direct_company_search_url) && (
                            <a
                              href={job.company_career_page_url || job.direct_company_search_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              onClick={(e) => e.stopPropagation()}
                              className="flex items-center gap-1 px-2.5 py-1.5 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-xs font-medium transition"
                            >
                              Direct Page <ArrowUpRight className="w-3 h-3" />
                            </a>
                          )}
                        </>
                      )}
                      <a
                        href={job.official_apply_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="flex items-center gap-1 px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition"
                      >
                        {job.apply_channel === 'external_board' ? 'Board Apply' : 'Apply Now'} <ArrowUpRight className="w-3.5 h-3.5" />
                      </a>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Pagination */}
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
    </div>
  );
};
