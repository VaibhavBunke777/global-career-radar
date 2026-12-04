import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3, Download, FileText, Mail } from 'lucide-react';
import { apiFetch } from '../api';

interface MarketAnalytics {
  jobs_over_time: { date: string; count: number }[];
  jobs_by_industry: { name: string; count: number }[];
  jobs_by_country: { name: string; count: number }[];
  most_active_recruiters: { name: string; count: number }[];
  top_fresher_hirers: { name: string; count: number }[];
  india_vs_international: { india: number; international: number; remote_from_india: number };
  high_match_count: number;
  salaries_disclosed_count: number;
  application_funnel: {
    total: number;
    assessment_rate_pct: number;
    interview_rate_pct: number;
  };
}

interface WeeklyReport {
  title: string;
  generated_at: string;
  new_this_week: number;
  best_10: {
    id: number;
    company: string;
    title: string;
    location: string;
    match_score: number;
    eligibility_status: string;
    official_apply_url: string;
  }[];
  active_companies: {
    id: number;
    name: string;
    industry: string;
    velocity_7d: number;
    fresher_jobs_count: number;
    velocity_trend: string;
  }[];
  recommended_to_follow: { id: number; name: string; industry: string; fresher_jobs_count: number }[];
  next_actions: string[];
  markdown: string;
}

interface Props {
  onSelectJob: (jobId: number) => void;
}

export const AnalyticsView: React.FC<Props> = ({ onSelectJob }) => {
  const [market, setMarket] = useState<MarketAnalytics | null>(null);
  const [report, setReport] = useState<WeeklyReport | null>(null);
  const [emailStatus, setEmailStatus] = useState('');

  useEffect(() => {
    Promise.all([
      apiFetch<MarketAnalytics>('/api/analytics/market'),
      apiFetch<WeeklyReport>('/api/analytics/weekly-report'),
    ]).then(([m, r]) => {
      setMarket(m);
      setReport(r);
    });
  }, []);

  const downloadMd = () => {
    if (!report) return;
    const blob = new Blob([report.markdown], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Global_Career_Intelligence_Report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const emailReport = async () => {
    const res = await apiFetch<{ ok: boolean; error?: string }>('/api/analytics/weekly-report/email', { method: 'POST' });
    setEmailStatus(res.ok ? 'Report emailed successfully!' : `Email: ${res.error}`);
  };

  if (!market || !report) {
    return <div className="p-10 text-center text-sm text-slate-400">Computing market intelligence...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-white flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-blue-400" /> Analytics &amp; Market Intelligence
          </h1>
          <p className="text-xs text-slate-400">
            India: <strong className="text-white">{market.india_vs_international.india}</strong> • International:{' '}
            <strong className="text-white">{market.india_vs_international.international}</strong> • Remote (India OK):{' '}
            <strong className="text-emerald-400">{market.india_vs_international.remote_from_india}</strong> • High Match:{' '}
            <strong className="text-blue-400">{market.high_match_count}</strong>
          </p>
        </div>
        <div className="text-xs font-mono text-slate-400">
          App → OA: <span className="text-white">{market.application_funnel.assessment_rate_pct}%</span> | App → Interview:{' '}
          <span className="text-emerald-400">{market.application_funnel.interview_rate_pct}%</span>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ChartCard title="Jobs by Industry">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={market.jobs_by_industry} layout="vertical" margin={{ left: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E2534" />
              <XAxis type="number" stroke="#64748b" fontSize={11} />
              <YAxis type="category" dataKey="name" width={140} stroke="#94a3b8" fontSize={10} />
              <Tooltip contentStyle={{ backgroundColor: '#11141C', borderColor: '#1E2534', fontSize: 12 }} />
              <Bar dataKey="count" fill="#3b82f6" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Jobs by Country">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={market.jobs_by_country.slice(0, 10)}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E2534" />
              <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
              <YAxis stroke="#64748b" fontSize={11} />
              <Tooltip contentStyle={{ backgroundColor: '#11141C', borderColor: '#1E2534', fontSize: 12 }} />
              <Bar dataKey="count" fill="#10b981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Companies Hiring Most Freshers (Score 70+)">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={market.top_fresher_hirers.slice(0, 8)} layout="vertical" margin={{ left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E2534" />
              <XAxis type="number" stroke="#64748b" fontSize={11} />
              <YAxis type="category" dataKey="name" width={120} stroke="#94a3b8" fontSize={11} />
              <Tooltip contentStyle={{ backgroundColor: '#11141C', borderColor: '#1E2534', fontSize: 12 }} />
              <Bar dataKey="count" fill="#8b5cf6" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Discovery Activity (14 Days)">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={market.jobs_over_time}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E2534" />
              <XAxis dataKey="date" stroke="#94a3b8" fontSize={10} />
              <YAxis stroke="#64748b" fontSize={11} />
              <Tooltip contentStyle={{ backgroundColor: '#11141C', borderColor: '#1E2534', fontSize: 12 }} />
              <Bar dataKey="count" fill="#06b6d4" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Weekly Report */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1E2534] pb-4">
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <FileText className="w-4 h-4 text-emerald-400" /> {report.title}
            </h2>
            <p className="text-xs text-slate-400">
              {report.new_this_week.toLocaleString()} new vacancies discovered in the past 7 days
            </p>
          </div>
          <div className="flex gap-2">
            <button onClick={downloadMd} className="flex items-center gap-1.5 px-3 py-1.5 bg-[#161B26] border border-[#1E2534] text-xs text-white rounded-lg">
              <Download className="w-3.5 h-3.5" /> Export Markdown
            </button>
            <button onClick={emailReport} className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-xs text-white font-semibold rounded-lg">
              <Mail className="w-3.5 h-3.5" /> Email Report
            </button>
          </div>
        </div>

        {emailStatus && <div className="text-xs font-mono text-blue-300">{emailStatus}</div>}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div>
            <h3 className="text-xs font-mono uppercase text-slate-400 mb-2.5">Top 10 Best Opportunities Discovered</h3>
            <div className="space-y-2">
              {report.best_10.map((j, idx) => (
                <div
                  key={j.id}
                  onClick={() => onSelectJob(j.id)}
                  className="p-3 bg-[#090B10] hover:bg-[#161B26] border border-[#1E2534] rounded-lg cursor-pointer flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-white truncate">
                      {idx + 1}. {j.company} — {j.title}
                    </div>
                    <div className="text-[11px] text-slate-400">{j.location}</div>
                  </div>
                  <span className="px-2 py-0.5 text-xs font-mono font-bold rounded bg-emerald-500/15 text-emerald-300">
                    {j.match_score}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <h3 className="text-xs font-mono uppercase text-slate-400 mb-2">Suggested Next Actions</h3>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {report.next_actions.map((a, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="text-blue-400">→</span>
                    <span>{a}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h3 className="text-xs font-mono uppercase text-slate-400 mb-2">Recommended Companies to Follow</h3>
              <div className="flex flex-wrap gap-2">
                {report.recommended_to_follow.map((c) => (
                  <span key={c.id} className="px-2.5 py-1 text-xs rounded bg-[#090B10] border border-[#1E2534] text-slate-200">
                    {c.name} ({c.fresher_jobs_count})
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const ChartCard: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5">
    <h3 className="text-xs font-mono uppercase tracking-wider text-slate-400 mb-3">{title}</h3>
    {children}
  </div>
);
