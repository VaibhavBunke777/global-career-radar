import React, { useEffect, useState } from 'react';
import { ArrowUpRight, Building2, Plus, RefreshCw, Search, Star, Trash2, Users } from 'lucide-react';
import { apiFetch, formatIstDateTime } from '../api';
import { Company } from '../types';

interface CompanyDetail extends Company {
  recent_jobs: {
    id: number;
    title: string;
    location_raw: string;
    match_score: number;
    eligibility_status: string;
    official_apply_url: string;
    first_seen_at: string;
  }[];
  crm_referrals: {
    lead_id: string;
    contact_name: string;
    designation: string;
    email: string;
    tier: string;
  }[];
}

interface Props {
  onSelectJob: (jobId: number) => void;
}

export const CompaniesView: React.FC<Props> = ({ onSelectJob }) => {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [industry, setIndustry] = useState('');
  const [followedOnly, setFollowedOnly] = useState(false);
  const [liveOnly, setLiveOnly] = useState(false);
  const [selected, setSelected] = useState<CompanyDetail | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [scanningId, setScanningId] = useState<number | null>(null);

  const [newComp, setNewComp] = useState({
    name: '',
    industry: 'Finance & Investment Banking',
    headquarters: '',
    career_page_url: '',
    ats_type: 'greenhouse',
    ats_slug: '',
    priority: 'high',
    india_presence: true,
    is_followed: true,
  });

  const load = async (targetPage = page) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (industry) params.set('industry', industry);
    if (followedOnly) params.set('followed_only', 'true');
    if (liveOnly) params.set('live_ats_only', 'true');
    params.set('page', String(targetPage));
    params.set('page_size', '30');

    const res = await apiFetch<{ total: number; items: Company[] }>(`/api/companies?${params.toString()}`);
    setCompanies(res.items);
    setTotal(res.total);
  };

  useEffect(() => {
    load(page);
  }, [page, industry, followedOnly, liveOnly]);

  const toggleFollow = async (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    const res = await apiFetch<{ is_followed: boolean }>(`/api/companies/${id}/follow`, { method: 'POST' });
    setCompanies((prev) => prev.map((c) => (c.id === id ? { ...c, is_followed: res.is_followed } : c)));
    if (selected?.id === id) setSelected({ ...selected, is_followed: res.is_followed });
  };

  const openDetail = async (id: number) => {
    const det = await apiFetch<CompanyDetail>(`/api/companies/${id}`);
    setSelected(det);
  };

  const scanOne = async (id: number) => {
    setScanningId(id);
    try {
      await apiFetch(`/api/companies/${id}/scan`, { method: 'POST' });
      await openDetail(id);
      await load(page);
    } finally {
      setScanningId(null);
    }
  };

  const handleDelete = async (id: number) => {
    await apiFetch(`/api/companies/${id}`, { method: 'DELETE' });
    setSelected(null);
    await load(page);
  };

  const handleAddCompany = async (e: React.FormEvent) => {
    e.preventDefault();
    const ats_config =
      newComp.ats_type === 'greenhouse'
        ? { board_token: newComp.ats_slug }
        : newComp.ats_type === 'lever' || newComp.ats_type === 'ashby' || newComp.ats_type === 'smartrecruiters' || newComp.ats_type === 'workable'
        ? { slug: newComp.ats_slug }
        : newComp.ats_type === 'oracle_hcm'
        ? { host: newComp.ats_slug, site: 'CX_1', keywords: [''] }
        : {};
    await apiFetch('/api/companies', {
      method: 'POST',
      body: JSON.stringify({
        name: newComp.name,
        industry: newComp.industry,
        headquarters: newComp.headquarters,
        career_page_url: newComp.career_page_url,
        ats_type: newComp.ats_type,
        ats_config,
        priority: newComp.priority,
        india_presence: newComp.india_presence,
        is_followed: newComp.is_followed,
      }),
    });
    setShowAdd(false);
    setNewComp({
      name: '',
      industry: 'Finance & Investment Banking',
      headquarters: '',
      career_page_url: '',
      ats_type: 'greenhouse',
      ats_slug: '',
      priority: 'high',
      india_presence: true,
      is_followed: true,
    });
    await load(1);
  };

  return (
    <div className="space-y-4">
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold text-white flex items-center gap-2">
              <Building2 className="w-5 h-5 text-blue-400" /> Global Company Intelligence &amp; Watchlist
            </h1>
            <p className="text-xs text-slate-400">
              {total.toLocaleString()} monitored employers • Follow companies for priority alerts even outside default keywords.
            </p>
          </div>
          <button
            onClick={() => setShowAdd((s) => !s)}
            className="flex items-center gap-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg"
          >
            <Plus className="w-3.5 h-3.5" /> Add Employer
          </button>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            load(1);
          }}
          className="flex flex-wrap gap-2.5"
        >
          <div className="relative flex-1 min-w-[200px]">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search company, HQ, sub-industry..."
              className="w-full bg-[#090B10] border border-[#1E2534] rounded-lg pl-9 pr-3 py-2 text-xs text-white"
            />
          </div>
          <select
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            className="bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 text-xs text-white"
          >
            <option value="">All Industries</option>
            <option value="Finance">Finance &amp; IB</option>
            <option value="Quant">Quant &amp; Trading</option>
            <option value="Consulting">Consulting &amp; Strategy</option>
            <option value="Product">Product &amp; Ops</option>
            <option value="Fintech">Fintech</option>
            <option value="AI">AI &amp; Business</option>
            <option value="Technology">Technology</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 cursor-pointer">
            <input type="checkbox" checked={followedOnly} onChange={(e) => setFollowedOnly(e.target.checked)} />
            Followed Only
          </label>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 bg-[#090B10] border border-[#1E2534] rounded-lg px-3 py-2 cursor-pointer">
            <input type="checkbox" checked={liveOnly} onChange={(e) => setLiveOnly(e.target.checked)} />
            Live ATS API Only
          </label>
          <button type="submit" className="px-4 py-2 bg-[#161B26] border border-[#1E2534] text-white text-xs rounded-lg">
            Search
          </button>
        </form>
      </div>

      {showAdd && (
        <form onSubmit={handleAddCompany} className="bg-[#11141C] border border-blue-500/40 rounded-xl p-5 grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input required value={newComp.name} onChange={(e) => setNewComp({ ...newComp, name: e.target.value })} placeholder="Company Name *" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
          <input required value={newComp.career_page_url} onChange={(e) => setNewComp({ ...newComp, career_page_url: e.target.value })} placeholder="Official Career URL *" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
          <input value={newComp.headquarters} onChange={(e) => setNewComp({ ...newComp, headquarters: e.target.value })} placeholder="Headquarters (e.g. Mumbai, India)" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
          <select value={newComp.industry} onChange={(e) => setNewComp({ ...newComp, industry: e.target.value })} className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white">
            <option>Finance &amp; Investment Banking</option>
            <option>Quantitative Finance &amp; Trading</option>
            <option>Consulting &amp; Strategy</option>
            <option>Product Management &amp; Operations</option>
            <option>Fintech</option>
            <option>AI &amp; Business</option>
          </select>
          <select value={newComp.ats_type} onChange={(e) => setNewComp({ ...newComp, ats_type: e.target.value })} className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white">
            <option value="greenhouse">Greenhouse API</option>
            <option value="lever">Lever API</option>
            <option value="ashby">Ashby API</option>
            <option value="smartrecruiters">SmartRecruiters API</option>
            <option value="workable">Workable API</option>
            <option value="oracle_hcm">Oracle HCM API</option>
            <option value="direct_portal">Direct Career Portal</option>
          </select>
          <input value={newComp.ats_slug} onChange={(e) => setNewComp({ ...newComp, ats_slug: e.target.value })} placeholder="ATS Slug / Board Token (if ATS)" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
          <div className="col-span-full flex gap-2">
            <button type="submit" className="px-4 py-2 bg-blue-600 text-white text-xs font-semibold rounded-lg">Save Company</button>
            <button type="button" onClick={() => setShowAdd(false)} className="px-4 py-2 bg-[#161B26] text-slate-300 text-xs rounded-lg">Cancel</button>
          </div>
        </form>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <div className="xl:col-span-2 bg-[#11141C] border border-[#1E2534] rounded-xl overflow-hidden">
          <div className="divide-y divide-[#1E2534]">
            {companies.map((c) => (
              <div
                key={c.id}
                onClick={() => openDetail(c.id)}
                className={`p-4 hover:bg-[#161B26] cursor-pointer transition flex items-center justify-between gap-3 ${
                  selected?.id === c.id ? 'bg-[#161B26]' : ''
                }`}
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-white">{c.name}</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#090B10] border border-[#1E2534] text-slate-400">
                      {c.ats_type.toUpperCase()}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                        c.monitoring_status === 'active'
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : c.monitoring_status === 'error' || c.monitoring_status === 'rate_limited'
                          ? 'bg-rose-500/15 text-rose-300'
                          : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      {c.monitoring_status}
                    </span>
                    {c.india_presence && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-300">India Office</span>
                    )}
                    {c.hires_from_india_policy === 'indian_firm' && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300">Indian Firm</span>
                    )}
                    {c.hires_from_india_policy === 'global_india_sponsor' && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300">Visa Sponsor</span>
                    )}
                    {c.hires_from_india_policy === 'dubai_finance_hub' && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">Dubai / UAE Hub</span>
                    )}
                    {c.crm_referral_count > 0 && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300">
                        {c.crm_referral_count} CRM Leads
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-400 mt-1">
                    {c.industry} • {c.headquarters || 'Global'} •{' '}
                    <span className="text-slate-300 font-mono">{c.fresher_jobs_count}</span> matched /{' '}
                    <span className="font-mono">{c.jobs_count}</span> active jobs
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={(e) => toggleFollow(e, c.id)}
                    className={`p-1.5 rounded border transition ${
                      c.is_followed
                        ? 'bg-amber-500/20 border-amber-500/40 text-amber-300'
                        : 'bg-[#090B10] border-[#1E2534] text-slate-500 hover:text-white'
                    }`}
                    title="Follow Company"
                  >
                    <Star className="w-3.5 h-3.5" />
                  </button>
                  <a
                    href={c.career_page_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={(e) => e.stopPropagation()}
                    className="p-1.5 rounded bg-[#090B10] border border-[#1E2534] text-slate-400 hover:text-white"
                    title="Official Career Page"
                  >
                    <ArrowUpRight className="w-3.5 h-3.5" />
                  </a>
                </div>
              </div>
            ))}
          </div>

          {total > 30 && (
            <div className="p-3 border-t border-[#1E2534] flex items-center justify-between text-xs text-slate-400">
              <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="px-2.5 py-1 bg-[#090B10] border border-[#1E2534] rounded disabled:opacity-40">
                ← Prev
              </button>
              <span className="font-mono">
                Page {page} / {Math.ceil(total / 30)}
              </span>
              <button disabled={page >= Math.ceil(total / 30)} onClick={() => setPage((p) => p + 1)} className="px-2.5 py-1 bg-[#090B10] border border-[#1E2534] rounded disabled:opacity-40">
                Next →
              </button>
            </div>
          )}
        </div>

        {/* Company Intelligence Drawer */}
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-4 h-fit">
          {!selected ? (
            <div className="text-xs text-slate-400 py-10 text-center">
              Select any company from the watchlist to inspect HQ, India offices, graduate programs, CRM referrals, and live openings.
            </div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-white">{selected.name}</h2>
                  <p className="text-xs text-slate-400">{selected.sub_industry || selected.industry}</p>
                </div>
                <button onClick={() => handleDelete(selected.id)} className="text-slate-500 hover:text-rose-400" title="Remove Company">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">{selected.overview}</p>
              {selected.hires_from_india_reason && (
                <div className="text-[11px] bg-blue-500/10 border border-blue-500/30 text-blue-200 rounded-lg px-3 py-2">
                  <strong>India Hiring Policy:</strong> {selected.hires_from_india_reason}
                </div>
              )}

              <div className="space-y-1.5 text-xs border-t border-[#1E2534] pt-3">
                <div className="flex justify-between"><span className="text-slate-500">HQ</span><span className="text-slate-200">{selected.headquarters || '—'}</span></div>
                <div className="flex justify-between"><span className="text-slate-500">India Locations</span><span className="text-slate-200">{selected.india_locations.join(', ') || 'None listed'}</span></div>
                <div className="flex justify-between"><span className="text-slate-500">Connector</span><span className="font-mono text-slate-200">{selected.ats_type}</span></div>
                <div className="flex justify-between"><span className="text-slate-500">Last Scan</span><span className="font-mono text-slate-200">{formatIstDateTime(selected.last_scan_at)}</span></div>
                <div className="flex justify-between"><span className="text-slate-500">7d / 30d Velocity</span><span className="font-mono text-emerald-300">{selected.velocity_7d} / {selected.velocity_30d} ({selected.velocity_trend})</span></div>
              </div>

              {selected.graduate_programs.length > 0 && (
                <div className="border-t border-[#1E2534] pt-3">
                  <div className="text-[11px] font-mono uppercase text-slate-400 mb-1.5">Graduate Programs</div>
                  <div className="flex flex-wrap gap-1.5">
                    {selected.graduate_programs.map((gp) => (
                      <span key={gp} className="px-2 py-0.5 text-[11px] rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
                        {gp}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex gap-2 pt-1">
                <a
                  href={selected.career_page_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex-1 text-center py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg"
                >
                  Official Career Page ↗
                </a>
                {selected.ats_type !== 'direct_portal' && (
                  <button
                    onClick={() => scanOne(selected.id)}
                    disabled={scanningId === selected.id}
                    className="px-3 py-2 bg-[#161B26] border border-[#1E2534] text-xs text-white rounded-lg flex items-center gap-1"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${scanningId === selected.id ? 'animate-spin' : ''}`} />
                    Scan
                  </button>
                )}
              </div>

              {selected.crm_referrals.length > 0 && (
                <div className="border-t border-[#1E2534] pt-3 space-y-1.5">
                  <div className="text-[11px] font-mono uppercase text-purple-400 flex items-center gap-1">
                    <Users className="w-3.5 h-3.5" /> Referral Contacts ({selected.crm_referrals.length})
                  </div>
                  {selected.crm_referrals.slice(0, 4).map((r) => (
                    <div key={r.lead_id} className="text-[11px] bg-[#090B10] p-2 rounded border border-[#1E2534]">
                      <div className="text-white font-medium">{r.contact_name}</div>
                      <div className="text-slate-400">{r.designation}</div>
                    </div>
                  ))}
                </div>
              )}

              {selected.recent_jobs.length > 0 && (
                <div className="border-t border-[#1E2534] pt-3 space-y-2">
                  <div className="text-[11px] font-mono uppercase text-slate-400">Active Discovered Roles</div>
                  {selected.recent_jobs.slice(0, 8).map((rj) => (
                    <button
                      key={rj.id}
                      onClick={() => onSelectJob(rj.id)}
                      className="w-full text-left p-2 bg-[#090B10] hover:bg-[#161B26] border border-[#1E2534] rounded flex items-center justify-between gap-2"
                    >
                      <span className="text-xs text-slate-200 truncate">{rj.title}</span>
                      <span className="text-xs font-mono text-emerald-400 shrink-0">{rj.match_score}</span>
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
