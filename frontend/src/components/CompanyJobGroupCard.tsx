import React, { useState } from 'react';
import {
  ArrowUpRight,
  Bookmark,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  ExternalLink,
  Search,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { eligibilityBadge, formatShortDate, scoreBadgeColor } from '../api';
import { CompanyJobGroup } from '../types';

interface Props {
  group: CompanyJobGroup;
  expanded: boolean;
  onToggleExpand: () => void;
  onSelectJob: (jobId: number) => void;
  onToggleSave: (e: React.MouseEvent, jobId: number) => void;
  showAiLeverage?: boolean;
  showDubaiMeta?: boolean;
}

function policyBadge(policy: string): { label: string; cls: string } {
  if (policy === 'indian_firm') {
    return { label: 'Indian Firm', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35' };
  }
  if (policy === 'india_office') {
    return { label: 'India Hub', cls: 'bg-blue-500/15 text-blue-300 border-blue-500/35' };
  }
  if (policy === 'global_india_sponsor') {
    return { label: 'Visa Sponsor (India OK)', cls: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/35' };
  }
  if (policy === 'foreign_remote_ai') {
    return { label: 'Foreign Remote • USD/Global', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/35' };
  }
  if (policy === 'dubai_finance_hub') {
    return { label: 'Dubai / UAE Hub', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/35' };
  }
  return { label: 'Overseas', cls: 'bg-slate-800 text-slate-400 border-slate-700' };
}

export const CompanyJobGroupCard: React.FC<Props> = ({
  group,
  expanded,
  onToggleExpand,
  onSelectJob,
  onToggleSave,
  showAiLeverage = false,
  showDubaiMeta = false,
}) => {
  const [roleFilter, setRoleFilter] = useState('');
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const pol = policyBadge(group.hires_from_india_policy);

  const handleCopyCompanyRole = async (e: React.MouseEvent, jobId: number, companyName: string, title: string) => {
    e.stopPropagation();
    await navigator.clipboard.writeText(`${companyName} — ${title}`);
    setCopiedId(jobId);
    setTimeout(() => setCopiedId((prev) => (prev === jobId ? null : prev)), 1800);
  };

  const visibleRoles = roleFilter.trim()
    ? group.roles.filter(
        (r) =>
          r.title.toLowerCase().includes(roleFilter.toLowerCase()) ||
          r.location_raw.toLowerCase().includes(roleFilter.toLowerCase())
      )
    : group.roles;

  const topRole = group.roles[0];

  return (
    <div className="bg-[#11141C] border border-[#1E2534] rounded-xl overflow-hidden transition">
      {/* Collapsed Firm Row */}
      <div
        onClick={onToggleExpand}
        className="p-4 hover:bg-[#161B26] cursor-pointer transition flex flex-col sm:flex-row sm:items-center justify-between gap-3"
      >
        <div className="flex items-start gap-3 min-w-0">
          <div className="w-9 h-9 rounded-lg bg-blue-600/15 border border-blue-500/30 flex items-center justify-center font-mono font-bold text-blue-300 text-xs shrink-0 mt-0.5">
            {group.company_name.slice(0, 2).toUpperCase()}
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-white">{group.company_name}</span>
              <span className={`px-1.5 py-0.5 text-[10px] font-medium rounded border ${pol.cls}`}>
                {pol.label}
              </span>
              <span className="text-[11px] px-1.5 py-0.5 rounded bg-[#182030] text-slate-300">
                {group.industry}
              </span>
              {group.crm_referral_count > 0 && (
                <span className="flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300 border border-purple-500/30">
                  <Users className="w-3 h-3" /> {group.crm_referral_count} CRM
                </span>
              )}
              {(group.fresh_roles_count || 0) > 0 && (
                <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                  +{group.fresh_roles_count} NEW
                </span>
              )}
            </div>

            <div className="text-xs text-slate-400 mt-1 flex flex-wrap items-center gap-2">
              <span>{group.locations_summary.join(', ') || group.headquarters || 'India / Global'}</span>
              {topRole && (
                <>
                  <span className="text-slate-600">•</span>
                  <span className="text-slate-300 truncate max-w-md">
                    Top match: <strong className="font-medium text-white">{topRole.title}</strong>
                  </span>
                </>
              )}
            </div>

            {group.hires_from_india_reason && (
              <div className="text-[11px] text-slate-500 mt-0.5 truncate">{group.hires_from_india_reason}</div>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <div
            className={`px-2.5 py-1 rounded border text-xs font-mono font-bold tabular-nums ${scoreBadgeColor(
              group.top_match_score
            )}`}
            title="Highest Match Score at this firm"
          >
            {group.top_match_score}/100
          </div>

          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onToggleExpand();
            }}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition ${
              expanded
                ? 'bg-blue-600/20 border-blue-500/40 text-blue-300'
                : 'bg-[#090B10] border-[#263147] text-slate-200 hover:border-blue-500/40'
            }`}
          >
            <span className="font-mono">{group.roles_count}</span>
            <span>{group.roles_count === 1 ? 'role' : 'roles'}</span>
            {expanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      {/* Expanded Roles Dropdown */}
      {expanded && (
        <div className="border-t border-[#1E2534] bg-[#0B0E14]">
          {group.roles_count > 6 && (
            <div className="px-4 py-2.5 border-b border-[#1E2534] flex items-center justify-between gap-3">
              <div className="relative flex-1 max-w-sm">
                <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                <input
                  value={roleFilter}
                  onChange={(e) => setRoleFilter(e.target.value)}
                  placeholder={`Filter ${group.roles_count} roles at ${group.company_name}...`}
                  className="w-full bg-[#11141C] border border-[#1E2534] rounded pl-8 pr-3 py-1.5 text-xs text-white focus:outline-none focus:border-blue-500"
                />
              </div>
              <span className="text-[11px] font-mono text-slate-500">
                Showing {visibleRoles.length} of {group.roles_count}
              </span>
            </div>
          )}

          <div className="divide-y divide-[#1E2534]/70 max-h-[460px] overflow-y-auto">
            {visibleRoles.map((job) => {
              const elig = eligibilityBadge(job.eligibility_status);
              return (
                <div
                  key={job.id}
                  onClick={() => onSelectJob(job.id)}
                  className="px-4 py-3 hover:bg-[#141925] cursor-pointer transition flex flex-col md:flex-row md:items-center justify-between gap-2.5"
                >
                  <div className="min-w-0 space-y-0.5 pl-2 border-l-2 border-blue-500/30">
                    <div className="flex flex-wrap items-center gap-2">
                      {job.company_name && job.company_name !== group.company_name && (
                        <span className="text-[11px] font-semibold text-amber-300">{job.company_name} —</span>
                      )}
                      <span className="text-xs sm:text-sm font-medium text-white">{job.title}</span>
                      {job.is_fresh_24h && (
                        <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                          NEW
                        </span>
                      )}
                      {showDubaiMeta && job.dubai_role_category && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/35 font-medium">
                          {job.dubai_role_category}
                        </span>
                      )}
                      {showDubaiMeta && job.is_emiratisation_only && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300 border border-rose-500/35 font-medium">
                          UAE Nationals Only
                        </span>
                      )}
                      <span className={`text-[10px] px-1.5 py-0.5 rounded border font-medium ${elig.cls}`}>
                        {elig.label}
                      </span>
                      {job.remote_from_india && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                          Remote (India OK)
                        </span>
                      )}
                      {job.apply_channel === 'external_board' ? (
                        <span
                          title={`Listed via external free job board (${job.apply_domain || 'aggregator'}). Click through to company page or use Direct Search.`}
                          className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/35"
                        >
                          <ExternalLink className="w-2.5 h-2.5" /> External Board • Free
                        </span>
                      ) : (
                        <span
                          title={`Direct company Official ATS (${job.apply_domain || 'official portal'}) — 100% free & goes straight to HR`}
                          className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/35"
                        >
                          <ShieldCheck className="w-2.5 h-2.5" /> Official ATS • Free
                        </span>
                      )}
                      {showAiLeverage && job.ai_leverage_score !== undefined && (
                        <>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 font-mono">
                            ⚡ {job.ai_leverage_score}% AI
                          </span>
                          {job.ai_income_category && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#182030] text-cyan-300">
                              {job.ai_income_category}
                            </span>
                          )}
                        </>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <span>{job.location_raw || job.country}</span>
                      <span>•</span>
                      <span>{job.experience_text}</span>
                      <span>•</span>
                      <span>Salary: {job.salary_raw}</span>
                      <span>•</span>
                      <span className="text-slate-500">
                        Posted: {formatShortDate(job.posted_at)} | Best Resume: {job.recommended_resume_track}
                      </span>
                    </div>
                    {showAiLeverage && job.ai_workflow_playbook && (
                      <div className="text-[11px] text-cyan-300/85 pt-0.5">
                        AI Playbook: {job.ai_workflow_playbook}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <div
                      className={`px-2 py-0.5 rounded border text-xs font-mono font-bold tabular-nums ${scoreBadgeColor(
                        job.match_score
                      )}`}
                    >
                      {job.match_score}
                    </div>
                    <button
                      onClick={(e) => onToggleSave(e, job.id)}
                      title="Save Job"
                      className={`p-1.5 rounded border transition ${
                        job.is_saved
                          ? 'bg-amber-500/20 border-amber-500/40 text-amber-300'
                          : 'bg-[#11141C] border-[#1E2534] text-slate-400 hover:text-white'
                      }`}
                    >
                      <Bookmark className="w-3.5 h-3.5" />
                    </button>
                    {job.apply_channel === 'external_board' && (
                      <>
                        <button
                          onClick={(e) => handleCopyCompanyRole(e, job.id, job.company_name, job.title)}
                          title="Copy Company + Role title to search/apply directly on firm's career page"
                          className="flex items-center gap-1 px-2 py-1 rounded bg-[#161B26] hover:bg-[#1E2534] border border-[#273145] text-slate-200 text-[11px] font-medium transition"
                        >
                          {copiedId === job.id ? (
                            <>
                              <Check className="w-3 h-3 text-emerald-400" /> Copied
                            </>
                          ) : (
                            <>
                              <Copy className="w-3 h-3 text-amber-300" /> Copy Co+Role
                            </>
                          )}
                        </button>
                        {(job.company_career_page_url || job.direct_company_search_url) && (
                          <a
                            href={job.company_career_page_url || job.direct_company_search_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            title="Find & apply on the company's own career page"
                            className="flex items-center gap-1 px-2 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-[11px] font-medium transition"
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
                      className="flex items-center gap-1 px-2.5 py-1 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition"
                    >
                      {job.apply_channel === 'external_board' ? 'Board Apply' : 'Apply'} <ArrowUpRight className="w-3 h-3" />
                    </a>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
