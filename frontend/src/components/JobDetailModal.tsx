import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowUpRight,
  Bookmark,
  Calendar,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  EyeOff,
  FileText,
  Share2,
  ShieldCheck,
  Users,
  Wand2,
} from 'lucide-react';
import { apiFetch, eligibilityBadge, formatIstDateTime, formatShortDate, scoreBadgeColor } from '../api';
import { Job } from '../types';

interface Props {
  jobId: number;
  onClose: () => void;
  onUpdated?: () => void;
  onOptimizeForJob?: (jdText: string, track: string) => void;
}

export const JobDetailModal: React.FC<Props> = ({ jobId, onClose, onUpdated, onOptimizeForJob }) => {
  const [job, setJob] = useState<Job | null>(null);
  const [notes, setNotes] = useState('');
  const [reminder, setReminder] = useState('');
  const [feedback, setFeedback] = useState('');
  const [saving, setSaving] = useState(false);
  const [copiedCoRole, setCopiedCoRole] = useState(false);

  const load = async () => {
    const data = await apiFetch<Job>(`/api/jobs/${jobId}`);
    setJob(data);
    setNotes(data.personal_notes || '');
    setReminder(data.followup_reminder_at ? data.followup_reminder_at.slice(0, 10) : '');
  };

  useEffect(() => {
    load();
  }, [jobId]);

  const handleSave = async () => {
    const res = await apiFetch<{ is_saved: boolean }>(`/api/jobs/${jobId}/save`, { method: 'POST' });
    setJob((j) => (j ? { ...j, is_saved: res.is_saved } : j));
    onUpdated?.();
  };

  const handleMarkApplied = async () => {
    await apiFetch(`/api/jobs/${jobId}/mark-applied`, { method: 'POST' });
    setFeedback('Marked as Applied and added to Application Tracker.');
    await load();
    onUpdated?.();
  };

  const handleNotInterested = async () => {
    const res = await apiFetch<{ is_not_interested: boolean }>(`/api/jobs/${jobId}/not-interested`, {
      method: 'POST',
    });
    setJob((j) => (j ? { ...j, is_not_interested: res.is_not_interested } : j));
    setFeedback(res.is_not_interested ? 'Hidden from main feed.' : 'Restored to feed.');
    onUpdated?.();
  };

  const handleSaveNotes = async () => {
    setSaving(true);
    await apiFetch(`/api/jobs/${jobId}/notes`, {
      method: 'POST',
      body: JSON.stringify({ personal_notes: notes }),
    });
    if (reminder) {
      await apiFetch(`/api/jobs/${jobId}/reminder`, {
        method: 'POST',
        body: JSON.stringify({ followup_reminder_at: `${reminder}T09:00:00` }),
      });
    }
    setSaving(false);
    setFeedback('Personal notes & reminder saved.');
  };

  const handleShare = async () => {
    if (!job) return;
    const text = `${job.company_name} — ${job.title} (${job.match_score}/100)\nApply: ${job.official_apply_url}`;
    await navigator.clipboard.writeText(text);
    setFeedback('Opportunity details & official URL copied to clipboard.');
  };

  const handleCopyCompanyRole = async () => {
    if (!job) return;
    await navigator.clipboard.writeText(`${job.company_name} — ${job.title}`);
    setCopiedCoRole(true);
    setFeedback('Copied "Company — Role" to clipboard for direct career-page search.');
    setTimeout(() => setCopiedCoRole(false), 2000);
  };

  const inferStudioTrack = (industry: string): string => {
    const low = (industry || '').toLowerCase();
    if (low.includes('quant')) return 'Quant';
    if (low.includes('consult')) return 'Consulting';
    if (low.includes('product')) return 'Product';
    if (low.includes('tech') || low.includes('ai')) return 'Tech';
    return 'Finance';
  };

  if (!job) {
    return (
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-10 text-center text-sm text-slate-400">
        Loading job intelligence...
      </div>
    );
  }

  const elig = eligibilityBadge(job.eligibility_status);

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <button
          onClick={onClose}
          className="flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-white transition"
        >
          <ArrowLeft className="w-4 h-4" /> Back to Opportunities
        </button>
        {feedback && <span className="text-xs font-mono text-emerald-400">{feedback}</span>}
      </div>

      {/* Header Card */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="w-9 h-9 rounded-lg bg-blue-600/20 border border-blue-500/40 flex items-center justify-center font-mono font-bold text-blue-300 text-sm">
                {job.company_name.slice(0, 2).toUpperCase()}
              </div>
              <div>
                <div className="text-sm font-semibold text-blue-400">{job.company_name}</div>
                <div className="text-xs text-slate-500">
                  Source: {job.source_name} ({job.source_type})
                </div>
              </div>
              <span className={`ml-2 px-2 py-0.5 text-xs font-medium rounded border ${elig.cls}`}>{elig.label}</span>
              {job.apply_channel === 'external_board' ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded border bg-amber-500/15 text-amber-300 border-amber-500/35">
                  <ExternalLink className="w-3 h-3" /> External Board • Free ({job.apply_domain || 'aggregator'})
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded border bg-emerald-500/15 text-emerald-300 border-emerald-500/35">
                  <ShieldCheck className="w-3 h-3" /> Official Company ATS • 100% Free ({job.apply_domain || 'direct'})
                </span>
              )}
            </div>

            <h1 className="text-xl sm:text-2xl font-bold text-white">{job.title}</h1>
            <div className="flex flex-wrap gap-3 text-xs text-slate-400">
              <span>📍 {job.location_raw || job.country}</span>
              <span>•</span>
              <span>🏢 {job.work_mode.toUpperCase()}</span>
              <span>•</span>
              <span>💼 {job.employment_type.replace('_', ' ').toUpperCase()}</span>
              <span>•</span>
              <span>💰 {job.salary_raw}</span>
            </div>
          </div>

          <div className="flex flex-col items-end gap-2 shrink-0">
            <div className={`px-4 py-2 rounded-lg border text-center ${scoreBadgeColor(job.match_score)}`}>
              <div className="text-2xl font-mono font-bold tabular-nums">{job.match_score}/100</div>
              <div className="text-[10px] font-mono uppercase">{job.match_tier}</div>
            </div>
          </div>
        </div>

        {job.apply_channel === 'external_board' && (
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
            <div className="text-amber-200">
              <strong>External Free Board ({job.apply_domain}):</strong> Click through to the hiring firm&apos;s own
              application page on the board — or copy &ldquo;Company + Role&rdquo; to apply straight on their official site.
            </div>
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                onClick={handleCopyCompanyRole}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded bg-[#090B10] hover:bg-[#161B26] border border-[#273145] text-slate-200 font-medium"
              >
                {copiedCoRole ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5 text-amber-300" />}
                {copiedCoRole ? 'Copied Co+Role!' : 'Copy Company + Role'}
              </button>
              {(job.company_career_page_url || job.direct_company_search_url) && (
                <a
                  href={job.company_career_page_url || job.direct_company_search_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                >
                  Find Direct Company Career Page <ArrowUpRight className="w-3.5 h-3.5" />
                </a>
              )}
            </div>
          </div>
        )}

        {/* All 7 Mandatory Actions */}
        <div className="flex flex-wrap gap-2 pt-2 border-t border-[#1E2534]">
          <a
            href={job.official_apply_url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg transition"
          >
            {job.apply_channel === 'external_board' ? 'Open Board Listing' : 'Apply Now (Official Page)'}{' '}
            <ArrowUpRight className="w-3.5 h-3.5" />
          </a>
          {onOptimizeForJob && (
            <button
              onClick={() =>
                onOptimizeForJob(
                  `${job.company_name} — ${job.title}\n\n${job.description_text || ''}`,
                  inferStudioTrack(job.industry)
                )
              }
              className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold transition"
            >
              <Wand2 className="w-3.5 h-3.5" /> Optimize Resume (95+) for This JD
            </button>
          )}
          <button
            onClick={handleSave}
            className={`flex items-center gap-1.5 px-3 py-2 rounded-lg border text-xs font-medium transition ${
              job.is_saved
                ? 'bg-amber-500/20 border-amber-500/40 text-amber-300'
                : 'bg-[#161B26] border-[#1E2534] text-slate-200 hover:bg-[#1E2534]'
            }`}
          >
            <Bookmark className="w-3.5 h-3.5" /> {job.is_saved ? 'Saved' : 'Save Job'}
          </button>
          <button
            onClick={handleMarkApplied}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-xs font-medium transition"
          >
            <CheckCircle2 className="w-3.5 h-3.5" /> {job.application ? `Status: ${job.application.status}` : 'Mark as Applied'}
          </button>
          <button
            onClick={handleNotInterested}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#161B26] hover:bg-[#1E2534] border border-[#1E2534] text-slate-300 text-xs font-medium transition"
          >
            <EyeOff className="w-3.5 h-3.5" /> {job.is_not_interested ? 'Restore Job' : 'Not Interested'}
          </button>
          <button
            onClick={handleShare}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#161B26] hover:bg-[#1E2534] border border-[#1E2534] text-slate-300 text-xs font-medium transition"
          >
            <Share2 className="w-3.5 h-3.5" /> Share
          </button>
        </div>
      </div>

      {/* Intelligence Breakdown Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 space-y-5">
          {/* Why Matches & Disqualifying Factors */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-[#11141C] border border-emerald-500/30 rounded-xl p-4">
              <h3 className="text-xs font-mono uppercase tracking-wider text-emerald-400 font-semibold mb-2.5">
                Why This Matches Your Profile
              </h3>
              <ul className="space-y-1.5 text-xs text-slate-200">
                {job.why_matches.map((w, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="text-emerald-400">✓</span>
                    <span>{w}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="bg-[#11141C] border border-amber-500/30 rounded-xl p-4">
              <h3 className="text-xs font-mono uppercase tracking-wider text-amber-400 font-semibold mb-2.5">
                What Might Make You Ineligible?
              </h3>
              {job.disqualifying_factors.length === 0 ? (
                <div className="text-xs text-slate-400">No blocking disqualifiers detected.</div>
              ) : (
                <ul className="space-y-1.5 text-xs text-slate-200">
                  {job.disqualifying_factors.map((d, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <AlertCircle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                      <span>{d}</span>
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-3 pt-2.5 border-t border-[#1E2534] text-[11px] text-slate-400">
                {job.eligibility_reason}
              </div>
            </div>
          </div>

          {/* Skills Match & Gap Analysis */}
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Resume &amp; Skills Intelligence</h3>
              <span className="text-xs font-mono text-blue-300 bg-blue-500/15 border border-blue-500/30 px-2 py-0.5 rounded">
                Best Resume: {job.recommended_resume_track}
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {job.matched_skills.map((s) => (
                <span key={s} className="px-2 py-0.5 text-xs rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  ✓ {s}
                </span>
              ))}
              {job.missing_skills.map((s) => (
                <span key={s} className="px-2 py-0.5 text-xs rounded bg-rose-500/15 text-rose-300 border border-rose-500/30">
                  Missing: {s}
                </span>
              ))}
              {job.matched_skills.length === 0 && job.missing_skills.length === 0 && (
                <span className="text-xs text-slate-500">General analytical / academic evaluation applied.</span>
              )}
            </div>
          </div>

          {/* Full Official Description */}
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5">
            <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
              <FileText className="w-4 h-4 text-slate-400" /> Official Job Description
            </h3>
            <div className="text-xs sm:text-sm text-slate-300 whitespace-pre-wrap leading-relaxed max-h-[520px] overflow-y-auto pr-2">
              {job.description_text || 'Full description not exposed by portal API; click Apply Now to view on the official career page.'}
            </div>
          </div>
        </div>

        {/* Right Metadata & Notes Rail */}
        <div className="space-y-4">
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 space-y-2.5 text-xs">
            <h3 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold">Metadata &amp; Eligibility</h3>
            <MetaRow label="Posting Date" value={formatShortDate(job.posted_at)} />
            <MetaRow label="Detected At" value={formatIstDateTime(job.first_seen_at)} />
            <MetaRow label="Deadline" value={job.deadline_at ? formatShortDate(job.deadline_at) : 'Not disclosed'} />
            <MetaRow label="Experience" value={job.experience_text} />
            <MetaRow label="2027 Eligibility" value={job.graduation_year_eligibility} />
            <MetaRow label="Min Qualification" value={job.min_qualification} />
            <MetaRow label="Work Auth" value={job.work_authorization_text} />
            <MetaRow label="Visa Sponsorship" value={job.visa_sponsorship.toUpperCase()} />
            <MetaRow label="Relocation" value={job.relocation_supported.toUpperCase()} />
          </div>

          {/* 6-Dimension Score Breakdown */}
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 space-y-2.5">
            <h3 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold">Score Breakdown</h3>
            {Object.entries(job.score_breakdown).map(([k, val]) => (
              <div key={k} className="space-y-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-slate-300 capitalize">{k.replace('_', ' ')}</span>
                  <span className="font-mono text-white">{val}%</span>
                </div>
                <div className="h-1.5 bg-[#090B10] rounded-full overflow-hidden">
                  <div className="h-full bg-blue-500 rounded-full" style={{ width: `${val}%` }} />
                </div>
              </div>
            ))}
          </div>

          {/* Personal Notes & Follow-up Reminder */}
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 space-y-3">
            <h3 className="text-xs font-mono uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5" /> Personal Notes &amp; Reminder
            </h3>
            <textarea
              rows={4}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Track referral outreach, prep notes, or custom resume tweaks..."
              className="w-full bg-[#090B10] border border-[#1E2534] rounded-lg p-2.5 text-xs text-white focus:outline-none focus:border-blue-500"
            />
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Follow-up Reminder Date</label>
              <input
                type="date"
                value={reminder}
                onChange={(e) => setReminder(e.target.value)}
                className="w-full bg-[#090B10] border border-[#1E2534] rounded-lg px-2.5 py-1.5 text-xs text-white"
              />
            </div>
            <button
              onClick={handleSaveNotes}
              disabled={saving}
              className="w-full py-2 bg-[#161B26] hover:bg-[#1E2534] border border-[#2A344B] text-white text-xs font-medium rounded-lg transition"
            >
              {saving ? 'Saving...' : 'Save Notes & Reminder'}
            </button>
          </div>

          {/* CRM Referral Leads at this Company */}
          {job.crm_referrals && job.crm_referrals.length > 0 && (
            <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 space-y-2">
              <h3 className="text-xs font-mono uppercase tracking-wider text-emerald-400 font-semibold flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5" /> Your Existing CRM Leads ({job.crm_referrals.length})
              </h3>
              {job.crm_referrals.map((lead) => (
                <div key={lead.lead_id} className="p-2 bg-[#090B10] border border-[#1E2534] rounded text-[11px]">
                  <div className="font-semibold text-white">{lead.contact_name}</div>
                  <div className="text-slate-400">{lead.designation}</div>
                  {lead.email && <div className="text-blue-400 font-mono">{lead.email}</div>}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

const MetaRow: React.FC<{ label: string; value: string }> = ({ label, value }) => (
  <div className="flex justify-between gap-2 border-b border-[#1E2534]/60 pb-1.5">
    <span className="text-slate-500">{label}</span>
    <span className="text-slate-200 text-right">{value}</span>
  </div>
);
