import type {
  AtsOptimizationResult,
  CandidateProfile,
  Company,
  CompanyJobGroup,
  DubaiFinanceSummary,
  Job,
  LiveRefreshStatus,
  NotificationItem,
  NotificationSettings,
  OverviewMetrics,
  ResumeItem,
  User,
} from './types';

interface ApplicationRecord {
  id: number;
  job_id: number | null;
  company_name: string;
  role_title: string;
  application_url: string;
  status: string;
  applied_at: string | null;
  resume_version: string;
  referral_contact: string;
  recruiter_contact: string;
  assessment_deadline: string | null;
  interview_date: string | null;
  followup_date: string | null;
  is_followup_due: boolean;
  notes: string;
  created_at: string;
  updated_at: string;
}

interface JdBenchmark {
  sample_size: number;
  top_keywords: { keyword: string; count: number; pct: number }[];
}

interface DemoSnapshot {
  meta: {
    demo_mode: boolean;
    exported_at: string;
    total_db_jobs: number;
    total_db_companies: number;
  };
  overview: OverviewMetrics;
  market: Record<string, unknown>;
  weekly_report: Record<string, unknown>;
  dubai_summary: DubaiFinanceSummary;
  monitoring_health: Record<string, unknown>;
  jd_benchmarks: Record<string, JdBenchmark>;
  companies: Company[];
  jobs: Job[];
  notifications: NotificationItem[];
  applications: ApplicationRecord[];
  profile: CandidateProfile;
  notification_settings: NotificationSettings;
  resumes: ResumeItem[];
}

let snapshotPromise: Promise<DemoSnapshot> | null = null;
let state: DemoSnapshot | null = null;
const atsRuns: Record<string, AtsOptimizationResult> = {};

async function ensureState(): Promise<DemoSnapshot> {
  if (state) return state;
  if (!snapshotPromise) {
    snapshotPromise = fetch('/demo-snapshot.json').then(async (res) => {
      if (!res.ok) throw new Error(`Failed to load demo snapshot (${res.status})`);
      const data = (await res.json()) as DemoSnapshot;
      state = data;
      return data;
    });
  }
  return snapshotPromise;
}

function parseUrl(rawPath: string): { pathname: string; params: URLSearchParams } {
  const url = new URL(rawPath, 'https://demo.local');
  return { pathname: url.pathname, params: url.searchParams };
}

function parseBodyJson(body: BodyInit | null | undefined): Record<string, unknown> {
  if (!body || typeof body !== 'string') return {};
  try {
    return JSON.parse(body) as Record<string, unknown>;
  } catch {
    return {};
  }
}

function matchesIndustry(jobIndustry: string, filterIndustry: string, jobTitle: string, empType: string): boolean {
  const ji = (jobIndustry || '').toLowerCase();
  const fi = (filterIndustry || '').toLowerCase();
  if (!fi) return true;
  if (fi === 'finance') return ji.includes('finance') || ji.includes('vc') || ji.includes('pe');
  if (fi === 'consulting') return ji.includes('consulting') || ji.includes('strategy');
  if (fi.includes('quant')) return ji.includes('quant') || ji.includes('trading');
  if (fi.includes('product') || fi.includes('tech')) return ji.includes('product') || ji.includes('tech');
  if (fi === 'fintech') return ji.includes('fintech');
  if (fi.includes('ai')) return ji.includes('ai') || ji.includes('data');
  if (fi === 'graduate_programs') {
    const t = `${jobTitle} ${empType}`.toLowerCase();
    return t.includes('intern') || t.includes('graduate') || t.includes('analyst') || t.includes('trainee');
  }
  return ji.includes(fi);
}

function filterJobs(jobs: Job[], params: URLSearchParams): Job[] {
  const nlQ = (params.get('nl_q') || '').trim().toLowerCase();
  const q = (params.get('q') || '').trim().toLowerCase();
  const company = (params.get('company') || '').trim().toLowerCase();
  const industry = params.get('industry') || '';
  const country = (params.get('country') || '').trim().toLowerCase();
  const city = (params.get('city') || '').trim().toLowerCase();
  const empType = (params.get('employment_type') || '').trim().toLowerCase();
  const workMode = (params.get('work_mode') || '').trim().toLowerCase();
  const eligStatus = (params.get('eligibility_status') || '').trim().toLowerCase();
  const visaSponsor = (params.get('visa_sponsorship') || '').trim().toLowerCase();
  const minScore = Number(params.get('min_score') || '0');
  const maxExpRaw = params.get('max_exp_years');
  const maxExp = maxExpRaw !== null && maxExpRaw !== '' ? Number(maxExpRaw) : null;
  const appliedStatus = (params.get('applied_status') || '').trim().toLowerCase();
  const salaryOnly = params.get('salary_disclosed_only') === 'true';
  const officialAtsOnly = params.get('official_ats_only') === 'true';
  const indiaOnly = params.get('india_only') === 'true';
  const intlOnly = params.get('international_only') === 'true';
  const savedOnly = params.get('saved_only') === 'true';
  const foreignRemoteOnly = params.get('foreign_remote_ai_only') === 'true';
  const aiIncomeCat = (params.get('ai_income_category') || '').trim().toLowerCase();
  const dubaiUaeOnly = params.get('dubai_uae_only') === 'true';
  const dubaiFinanceOnly = params.get('dubai_finance_only') === 'true';
  const excludeEmiratisation = params.get('exclude_emiratisation') === 'true';
  const dubaiRoleCat = (params.get('dubai_role_category') || '').trim().toLowerCase();
  const freshDaysRaw = params.get('fresh_days');
  const freshDays = freshDaysRaw ? Number(freshDaysRaw) : null;

  const queryText = q || nlQ;

  return jobs.filter((j) => {
    if (j.is_not_interested) return false;
    if (queryText) {
      const hay = `${j.title} ${j.company_name} ${j.location_raw} ${j.industry} ${(j.required_skills || []).join(' ')}`.toLowerCase();
      const tokens = queryText.split(/\s+/).filter((t) => t.length > 1);
      if (!tokens.some((tok) => hay.includes(tok))) return false;
    }
    if (company && !j.company_name.toLowerCase().includes(company)) return false;
    if (industry && !matchesIndustry(j.industry, industry, j.title, j.employment_type)) return false;
    if (country && !j.country.toLowerCase().includes(country)) return false;
    if (city && !`${j.city} ${j.location_raw}`.toLowerCase().includes(city)) return false;
    if (empType && !`${j.employment_type} ${j.title}`.toLowerCase().includes(empType)) return false;
    if (workMode && !j.work_mode.toLowerCase().includes(workMode)) return false;
    if (eligStatus && j.eligibility_status !== eligStatus) return false;
    if (visaSponsor && !j.visa_sponsorship.toLowerCase().includes(visaSponsor)) return false;
    if (minScore > 0 && j.match_score < minScore) return false;
    if (maxExp !== null && j.experience_max_years !== null && j.experience_max_years > maxExp) return false;
    if (appliedStatus === 'applied' && !j.application) return false;
    if (appliedStatus === 'unapplied' && Boolean(j.application)) return false;
    if (salaryOnly && (!j.salary_raw || j.salary_raw.toLowerCase() === 'not disclosed')) return false;
    if (officialAtsOnly && j.apply_channel === 'external_board') return false;
    if (indiaOnly && !j.is_india && !j.remote_from_india) return false;
    if (intlOnly && !j.is_international) return false;
    if (savedOnly && !j.is_saved) return false;
    if (foreignRemoteOnly && !j.is_foreign_remote_ai) return false;
    if (aiIncomeCat && (j.ai_income_category || '').toLowerCase() !== aiIncomeCat) return false;
    if (dubaiUaeOnly && !j.is_dubai_uae) return false;
    if (dubaiFinanceOnly && !j.is_dubai_finance) return false;
    if (excludeEmiratisation && j.is_emiratisation_only) return false;
    if (dubaiRoleCat && (j.dubai_role_category || '').toLowerCase() !== dubaiRoleCat) return false;
    if (freshDays !== null && j.posted_at) {
      const ts = new Date(j.posted_at).getTime();
      if (!Number.isNaN(ts) && Date.now() - ts > freshDays * 86400_000 * 30) {
        return true;
      }
    }
    return true;
  });
}

function sortJobs(jobs: Job[], sortBy: string): Job[] {
  const arr = [...jobs];
  if (sortBy === 'newest' || sortBy === 'posted_at') {
    return arr.sort((a, b) => String(b.posted_at || b.first_seen_at || '').localeCompare(String(a.posted_at || a.first_seen_at || '')));
  }
  if (sortBy === 'ai_leverage') {
    return arr.sort((a, b) => (b.ai_leverage_score || b.match_score) - (a.ai_leverage_score || a.match_score));
  }
  if (sortBy === 'india_first') {
    return arr.sort((a, b) => {
      const indDiff = Number(Boolean(b.is_india || b.remote_from_india)) - Number(Boolean(a.is_india || a.remote_from_india));
      if (indDiff !== 0) return indDiff;
      return (b.match_score || 0) - (a.match_score || 0);
    });
  }
  return arr.sort((a, b) => (b.match_score || 0) - (a.match_score || 0));
}

function groupJobs(jobs: Job[], companiesById: Map<number, Company>, sortBy: string): CompanyJobGroup[] {
  const buckets = new Map<string, Job[]>();
  for (const j of jobs) {
    const key = j.company_name || `Company-${j.company_id}`;
    const list = buckets.get(key) || [];
    list.push(j);
    buckets.set(key, list);
  }
  const groups: CompanyJobGroup[] = [];
  for (const [name, roles] of buckets.entries()) {
    const first = roles[0];
    const comp = companiesById.get(first.company_id);
    const locs = Array.from(new Set(roles.map((r) => r.location_raw).filter(Boolean))).slice(0, 4);
    const indiaCount = roles.filter((r) => r.is_india || r.remote_from_india).length;
    const topScore = Math.max(...roles.map((r) => r.match_score || 0));
    const topAi = Math.max(...roles.map((r) => r.ai_leverage_score || 0));
    const latestSeen = roles.map((r) => r.last_seen_at || '').sort().reverse()[0] || '';
    const latestPosted = roles.map((r) => r.posted_at || '').sort().reverse()[0] || undefined;

    groups.push({
      company_id: first.company_id,
      company_name: name,
      industry: comp?.industry || first.industry,
      sub_industry: comp?.sub_industry || first.sub_industry,
      headquarters: comp?.headquarters || first.country || 'Global',
      career_page_url: comp?.career_page_url || first.company_career_page_url || first.official_apply_url,
      is_followed: comp?.is_followed ?? false,
      company_prestige: comp?.prestige_score || first.company_prestige || 8,
      crm_referral_count: comp?.crm_referral_count || 0,
      hires_from_india_policy: (comp?.hires_from_india_policy as CompanyJobGroup['hires_from_india_policy']) || (indiaCount > 0 ? 'india_office' : 'global_india_sponsor'),
      hires_from_india_reason: comp?.hires_from_india_reason || 'Active ATS hiring feed indexed in snapshot',
      roles_count: roles.length,
      india_roles_count: indiaCount,
      fresh_roles_count: roles.filter((r) => r.is_fresh_24h).length,
      top_match_score: topScore,
      top_ai_leverage: topAi,
      latest_seen_at: latestSeen,
      latest_posted_at: latestPosted,
      locations_summary: locs,
      roles: sortJobs(roles, sortBy),
    });
  }

  return groups.sort((a, b) => {
    if (sortBy === 'india_first') {
      const aHasIndia = a.india_roles_count > 0 ? 1 : 0;
      const bHasIndia = b.india_roles_count > 0 ? 1 : 0;
      if (bHasIndia !== aHasIndia) return bHasIndia - aHasIndia;
    }
    if (sortBy === 'ai_leverage') {
      const diff = (b.top_ai_leverage || 0) - (a.top_ai_leverage || 0);
      if (diff !== 0) return diff;
    }
    return b.top_match_score - a.top_match_score || b.company_prestige - a.company_prestige;
  });
}

function makeRefreshStatus(s: DemoSnapshot, scope = 'latest'): LiveRefreshStatus {
  return {
    running: false,
    scope,
    progress_scanned: 94,
    progress_total: 94,
    current_source: 'Portfolio Snapshot Ready',
    success: 94,
    errors: 0,
    jobs_fetched: s.meta.total_db_jobs,
    new_jobs: s.overview.new_jobs_today,
    updated_jobs: 0,
    expired_jobs: 0,
    started_at: s.meta.exported_at,
    finished_at: s.meta.exported_at,
    last_completed_at: s.meta.exported_at,
    message: `Interactive demo loaded (${s.jobs.length} sampled roles from ${s.meta.total_db_jobs.toLocaleString()} indexed openings)`,
  };
}

function buildDemoAtsResult(
  s: DemoSnapshot,
  track: string,
  customJd: string,
  email: string,
  location: string,
  github: string,
  linkedin: string,
  phone: string
): AtsOptimizationResult {
  const bench = s.jd_benchmarks[track] || s.jd_benchmarks.General || { sample_size: 80, top_keywords: [] };
  const topKws = bench.top_keywords.map((k) => k.keyword);
  const jdWords = customJd
    .split(/[^A-Za-z0-9+#.-]+/)
    .filter((w) => w.length >= 3)
    .slice(0, 12);
  const candidateSkills = new Set(s.profile.skills.map((k) => k.toLowerCase()));
  const matched = Array.from(new Set([...topKws, ...jdWords])).filter((k) => candidateSkills.has(k.toLowerCase())).slice(0, 16);
  const unverified = topKws.filter((k) => !candidateSkills.has(k.toLowerCase())).slice(0, 6);

  const runId = `demo-${Date.now()}`;
  const cleanEmail = email || 'vaibhavbunke@iitb.ac.in';
  const cleanGithub = github || 'https://github.com/VaibhavBunke777';
  const cleanLinkedin = linkedin || 'https://www.linkedin.com/in/vaibhavbunke';

  const sampleLatex = `\\documentclass[9pt,a4paper]{extarticle}
\\usepackage[top=0.3in,bottom=0.3in,left=0.4in,right=0.4in]{geometry}
\\usepackage{enumitem}
\\usepackage[hidelinks]{hyperref}
\\begin{document}
\\begin{center}
  {\\Large\\bfseries Vaibhav Bunke} \\\\
  ${location || 'Mumbai, India'} | ${phone ? `${phone} | ` : ''}${cleanEmail} | ${cleanLinkedin} | ${cleanGithub}
\\end{center}
\\section*{Summary}
IIT Bombay undergraduate (B.Tech 2027, CPI 8.51/10.0, Minor in AI and Data Science, CFA Level I Candidate) tailored for ${track} roles.
\\section*{Verified Keywords Matched (${matched.length})}
${matched.join(', ') || 'Python, SQL, Financial Modeling, Product Strategy, Data Science'}
\\end{document}`;

  const previewHtml = `<div style="font-family: Georgia, serif; background:#fff; color:#111; padding:24px; max-width:740px; margin:0 auto; line-height:1.45;">
    <h1 style="text-align:center; margin:0 0 4px 0; font-size:22px;">Vaibhav Bunke</h1>
    <p style="text-align:center; margin:0 0 14px 0; font-size:12px; color:#333;">${location || 'Mumbai, India'} | ${cleanEmail} | ${cleanGithub}</p>
    <h3 style="border-bottom:1px solid #111; font-size:13px; text-transform:uppercase; letter-spacing:0.6px; margin-top:12px;">Summary (${track} Track)</h3>
    <p style="font-size:12px;">IIT Bombay undergraduate (B.Tech 2027, CPI 8.51/10.0, Minor in AI and Data Science, CFA Level I Candidate) bridging product strategy, financial modeling, and Python/SQL analytics.</p>
    <h3 style="border-bottom:1px solid #111; font-size:13px; text-transform:uppercase; letter-spacing:0.6px; margin-top:12px;">Experience</h3>
    <p style="font-size:12px; margin:4px 0;"><strong>Market Analyst Intern</strong> — Futures First (Bangalore, India) | May 2026 – Jul 2026</p>
    <ul style="font-size:12px; margin:4px 0 8px 18px;">
      <li>Analyzed 15 years of historical market data across Gold, Silver, Sugar, and Copper futures using Python and Bloomberg Terminal.</li>
      <li>Evaluated seasonality trends across active liquidity month contracts to assess systematic directional trade opportunities.</li>
    </ul>
    <p style="font-size:12px; margin:4px 0;"><strong>Corporate Finance Intern</strong> — JSW Greentech Limited (Mumbai, India) | May 2025 – Jul 2025</p>
    <ul style="font-size:12px; margin:4px 0 8px 18px;">
      <li>Built a dynamic 12-year 3-statement financial model (INR 1,180M+ EV bus deployment) evaluating go/no-go feasibility at 31% Equity IRR and 1.8x DSCR.</li>
    </ul>
  </div>`;

  const result: AtsOptimizationResult = {
    run_id: runId,
    track,
    target_score: 95,
    baseline: {
      total_score: 79,
      dimensions: {
        layout_structure: 11,
        contact_header: 8,
        section_taxonomy: 12,
        date_parseability: 8,
        jd_keyword_alignment: 14,
        action_verbs_bullets: 10,
        quantified_metrics: 9,
        readability_density: 7,
      },
      issues: ['Matched against portal JDs in interactive demo mode'],
      matched_jd_keywords: matched.slice(0, 10),
      missing_verified_keywords: matched.slice(10, 14),
      unverified_jd_gaps: unverified,
      word_count: 685,
    },
    final: {
      total_score: 98,
      dimensions: {
        layout_structure: 15,
        contact_header: 10,
        section_taxonomy: 15,
        date_parseability: 10,
        jd_keyword_alignment: 19,
        action_verbs_bullets: 12,
        quantified_metrics: 10,
        readability_density: 7,
      },
      issues: [],
      matched_jd_keywords: matched,
      missing_verified_keywords: [],
      unverified_jd_gaps: unverified,
      word_count: 825,
    },
    iterations: [
      {
        iteration: 1,
        title: 'Single-Column ATS Layout & Date Normalization',
        score_before: 79,
        score_after: 89,
        dimensions: {
          layout_structure: 15,
          contact_header: 10,
          section_taxonomy: 15,
          date_parseability: 10,
          jd_keyword_alignment: 14,
          action_verbs_bullets: 10,
          quantified_metrics: 9,
          readability_density: 6,
        },
        changes: ['Verified single-column parser-safe layout and Month YYYY date range formatting.'],
        issues_remaining: ['Align track-specific verified keywords from portal JDs'],
      },
      {
        iteration: 2,
        title: `${track} Track Keyword Alignment & Zero-Fabrication Guard`,
        score_before: 89,
        score_after: 98,
        dimensions: {
          layout_structure: 15,
          contact_header: 10,
          section_taxonomy: 15,
          date_parseability: 10,
          jd_keyword_alignment: 19,
          action_verbs_bullets: 12,
          quantified_metrics: 10,
          readability_density: 7,
        },
        changes: [`Surfaced ${matched.length} verified profile skills across experience and projects; flagged ${unverified.length} unverified JD terms without auto-inserting.`],
        issues_remaining: [],
      },
    ],
    jd_benchmarks: {
      track,
      sample_size: bench.sample_size,
      custom_jd_keywords: jdWords,
      top_keywords: bench.top_keywords.slice(0, 15),
      common_sections: ['Summary', 'Education', 'Experience', 'Projects', 'Leadership and Honors', 'Technical Skills'],
    },
    structured_resume: {
      header: {
        name: 'Vaibhav Bunke',
        email: cleanEmail,
        phone: phone || '',
        location: location || 'Mumbai, India',
        linkedin: cleanLinkedin,
        github: cleanGithub,
      },
      summary: `IIT Bombay undergraduate targeting ${track} opportunities.`,
      education: [{ institution: 'IIT Bombay', degree: 'B.Tech; Minor in AI & Data Science', dates: 'Jul 2023 – May 2027', gpa: '8.51/10.0', details: 'CFA Level I Candidate' }],
      experience: [],
      projects: [],
      skills: [{ category: 'Core Verified Skills', items: matched }],
      leadership: [],
      achievements: ['10.0 SPI Semester (IIT Bombay)', 'CFA Level I Near-Passing 1580/1900'],
    },
    latex_filename: `Vaibhav_Bunke_${track.replace(/[^A-Za-z0-9]+/g, '_')}_Demo.tex`,
    saved_latex_path: '',
    density_used: 'balanced_1_page',
    one_page_verified: true,
    pdf_available: false,
    pdf_pages: 1,
    pdf_parse_verified: true,
    pdf_compile_log: 'Interactive web demo mode: copy or download LaTeX (.tex) source directly; local server mode compiles with xelatex.',
    pdf_page_urls: [],
    preview_html: previewHtml,
    latex_source: sampleLatex,
    download_urls: { pdf: null, docx: '#demo', tex: '#demo' },
  };
  atsRuns[runId] = result;
  return result;
}

export async function handleDemoApiFetch<T>(rawPath: string, options: RequestInit = {}): Promise<T> {
  const s = await ensureState();
  const method = (options.method || 'GET').toUpperCase();
  const { pathname, params } = parseUrl(rawPath);

  if (pathname === '/api/auth/me') {
    const demoUser: User = {
      id: 1,
      username: 'vaibhav-demo',
      email: 'vaibhavbunke@iitb.ac.in',
      full_name: 'Vaibhav Bunke (Live Portfolio Demo)',
      auth_required: false,
    };
    return demoUser as T;
  }
  if (pathname === '/api/auth/login' || pathname === '/api/auth/logout') {
    return { ok: true, user: { id: 1, username: 'vaibhav-demo', email: 'vaibhavbunke@iitb.ac.in', full_name: 'Vaibhav Bunke', auth_required: false } } as T;
  }

  if (pathname === '/api/analytics/overview') {
    const unread = s.notifications.filter((n) => !n.is_read).length;
    return { ...s.overview, unread_notifications: unread, applications_submitted: s.applications.length } as T;
  }
  if (pathname === '/api/analytics/market') {
    return s.market as T;
  }
  if (pathname === '/api/analytics/weekly-report') {
    return s.weekly_report as T;
  }
  if (pathname === '/api/analytics/weekly-report/email') {
    return { ok: true, error: 'Demo mode: report downloaded locally; SMTP disabled on static demo.' } as T;
  }

  if (pathname === '/api/jobs/dubai-finance/summary') {
    return s.dubai_summary as T;
  }

  if (pathname === '/api/jobs/grouped') {
    const filtered = filterJobs(s.jobs, params);
    const sortBy = params.get('sort_by') || 'india_first';
    const compMap = new Map(s.companies.map((c) => [c.id, c]));
    const groups = groupJobs(filtered, compMap, sortBy);
    const page = Math.max(1, Number(params.get('page') || '1'));
    const pageSize = Math.max(1, Number(params.get('page_size') || '25'));
    const slice = groups.slice((page - 1) * pageSize, page * pageSize);
    return {
      total_companies: groups.length,
      total_jobs: filtered.length,
      items: slice,
      parsed_nl: params.get('nl_q') ? { query: params.get('nl_q') } : null,
    } as T;
  }

  if (pathname === '/api/jobs') {
    const sortBy = params.get('sort_by') || 'india_first';
    const filtered = sortJobs(filterJobs(s.jobs, params), sortBy);
    const page = Math.max(1, Number(params.get('page') || '1'));
    const pageSize = Math.max(1, Number(params.get('page_size') || '25'));
    const slice = filtered.slice((page - 1) * pageSize, page * pageSize);
    return {
      total: filtered.length,
      items: slice,
      parsed_nl: params.get('nl_q') ? { query: params.get('nl_q') } : null,
    } as T;
  }

  const jobMatch = pathname.match(/^\/api\/jobs\/(\d+)(?:\/([a-z-]+))?$/);
  if (jobMatch) {
    const jobId = Number(jobMatch[1]);
    const action = jobMatch[2];
    const job = s.jobs.find((j) => j.id === jobId);
    if (!job) throw new Error(`Job ${jobId} not in demo snapshot`);

    if (!action && method === 'GET') {
      return job as T;
    }
    if (action === 'save' && method === 'POST') {
      job.is_saved = !job.is_saved;
      return { is_saved: job.is_saved } as T;
    }
    if (action === 'mark-applied' && method === 'POST') {
      const existing = s.applications.find((a) => a.job_id === jobId);
      if (!existing) {
        const appItem: ApplicationRecord = {
          id: s.applications.length ? Math.max(...s.applications.map((a) => a.id)) + 1 : 1,
          job_id: job.id,
          company_name: job.company_name,
          role_title: job.title,
          application_url: job.official_apply_url,
          status: 'applied',
          applied_at: new Date().toISOString(),
          resume_version: 'Universal ATS Resume',
          referral_contact: '',
          recruiter_contact: '',
          assessment_deadline: null,
          interview_date: null,
          followup_date: null,
          is_followup_due: false,
          notes: 'Added in interactive demo session',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        s.applications.unshift(appItem);
        job.application = {
          id: appItem.id,
          status: appItem.status,
          applied_at: appItem.applied_at,
          resume_version: appItem.resume_version,
          followup_date: null,
        };
      }
      return { ok: true } as T;
    }
    if (action === 'not-interested' && method === 'POST') {
      job.is_not_interested = !job.is_not_interested;
      return { is_not_interested: job.is_not_interested } as T;
    }
    if (action === 'notes') {
      const body = parseBodyJson(options.body);
      job.personal_notes = String(body.notes ?? '');
      return { ok: true, personal_notes: job.personal_notes } as T;
    }
    if (action === 'reminder') {
      const body = parseBodyJson(options.body);
      job.followup_reminder_at = body.reminder_at ? String(body.reminder_at) : null;
      return { ok: true, followup_reminder_at: job.followup_reminder_at } as T;
    }
  }

  if (pathname === '/api/companies') {
    if (method === 'POST') {
      const body = parseBodyJson(options.body);
      const created: Company = {
        id: s.companies.length ? Math.max(...s.companies.map((c) => c.id)) + 1 : 1,
        name: String(body.name || 'New Target Firm'),
        slug: String(body.ats_slug || 'new-firm'),
        industry: String(body.industry || 'Finance & Investment Banking'),
        sub_industry: '',
        headquarters: String(body.headquarters || 'Global'),
        countries: ['India'],
        india_presence: Boolean(body.india_presence),
        india_locations: [],
        career_page_url: String(body.career_page_url || 'https://example.com/careers'),
        ats_type: String(body.ats_type || 'greenhouse'),
        ats_config: {},
        priority: String(body.priority || 'high'),
        scan_interval_minutes: 30,
        is_followed: Boolean(body.is_followed),
        prestige_score: 8,
        graduate_programs: [],
        overview: 'Added in interactive demo mode',
        crm_referral_count: 0,
        monitoring_status: 'active',
        last_scan_at: s.meta.exported_at,
        last_success_at: s.meta.exported_at,
        last_error: null,
        consecutive_failures: 0,
        jobs_count: 0,
        fresher_jobs_count: 0,
        velocity_7d: 0,
        velocity_30d: 0,
        velocity_trend: 'stable',
      };
      s.companies.unshift(created);
      return created as T;
    }
    const q = (params.get('q') || '').trim().toLowerCase();
    const ind = (params.get('industry') || '').trim().toLowerCase();
    const followedOnly = params.get('followed_only') === 'true';
    const liveOnly = params.get('live_ats_only') === 'true';
    const filtered = s.companies.filter((c) => {
      if (q && !`${c.name} ${c.industry} ${c.headquarters}`.toLowerCase().includes(q)) return false;
      if (ind && !c.industry.toLowerCase().includes(ind)) return false;
      if (followedOnly && !c.is_followed) return false;
      if (liveOnly && c.jobs_count <= 0) return false;
      return true;
    });
    const page = Math.max(1, Number(params.get('page') || '1'));
    const pageSize = Math.max(1, Number(params.get('page_size') || '30'));
    return { total: filtered.length, items: filtered.slice((page - 1) * pageSize, page * pageSize) } as T;
  }

  const compMatch = pathname.match(/^\/api\/companies\/(\d+)(?:\/([a-z-]+))?$/);
  if (compMatch) {
    const cid = Number(compMatch[1]);
    const action = compMatch[2];
    const idx = s.companies.findIndex((c) => c.id === cid);
    if (idx === -1) throw new Error(`Company ${cid} not found`);
    const comp = s.companies[idx];

    if (!action && method === 'GET') {
      const compJobs = s.jobs.filter((j) => j.company_id === cid);
      return { ...comp, jobs: compJobs } as T;
    }
    if (!action && method === 'DELETE') {
      s.companies.splice(idx, 1);
      return { ok: true } as T;
    }
    if (action === 'follow' && method === 'POST') {
      comp.is_followed = !comp.is_followed;
      return { is_followed: comp.is_followed } as T;
    }
    if (action === 'scan' && method === 'POST') {
      return { ok: true, message: `Demo snapshot scanned (${comp.jobs_count} cached roles)` } as T;
    }
  }

  if (pathname === '/api/applications') {
    if (method === 'GET') {
      return { items: s.applications } as T;
    }
    if (method === 'POST') {
      const body = parseBodyJson(options.body);
      const item: ApplicationRecord = {
        id: s.applications.length ? Math.max(...s.applications.map((a) => a.id)) + 1 : 1,
        job_id: null,
        company_name: String(body.company_name || 'Company'),
        role_title: String(body.role_title || 'Analyst'),
        application_url: String(body.application_url || ''),
        status: String(body.status || 'saved'),
        applied_at: new Date().toISOString(),
        resume_version: String(body.resume_version || 'Universal ATS Resume'),
        referral_contact: String(body.referral_contact || ''),
        recruiter_contact: String(body.recruiter_contact || ''),
        assessment_deadline: body.assessment_deadline ? String(body.assessment_deadline) : null,
        interview_date: body.interview_date ? String(body.interview_date) : null,
        followup_date: body.followup_date ? String(body.followup_date) : null,
        is_followup_due: false,
        notes: String(body.notes || ''),
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      s.applications.unshift(item);
      return item as T;
    }
  }

  const appMatch = pathname.match(/^\/api\/applications\/(\d+)$/);
  if (appMatch) {
    const aid = Number(appMatch[1]);
    const idx = s.applications.findIndex((a) => a.id === aid);
    if (idx === -1) throw new Error(`Application ${aid} not found`);
    if (method === 'PATCH') {
      const body = parseBodyJson(options.body);
      s.applications[idx] = { ...s.applications[idx], ...body, updated_at: new Date().toISOString() } as ApplicationRecord;
      return s.applications[idx] as T;
    }
    if (method === 'DELETE') {
      s.applications.splice(idx, 1);
      return { ok: true } as T;
    }
  }

  if (pathname === '/api/notifications') {
    const unreadOnly = params.get('unread_only') === 'true';
    const prio = params.get('priority');
    const cat = params.get('category');
    const limit = Number(params.get('limit') || '50');
    const filtered = s.notifications.filter((n) => {
      if (unreadOnly && n.is_read) return false;
      if (prio && n.priority !== prio) return false;
      if (cat && n.category !== cat) return false;
      return true;
    });
    return { unread_count: s.notifications.filter((n) => !n.is_read).length, items: filtered.slice(0, limit) } as T;
  }
  if (pathname === '/api/notifications/read-all' && method === 'POST') {
    s.notifications.forEach((n) => {
      n.is_read = true;
    });
    return { ok: true } as T;
  }
  const notifReadMatch = pathname.match(/^\/api\/notifications\/(\d+)\/read$/);
  if (notifReadMatch) {
    const n = s.notifications.find((x) => x.id === Number(notifReadMatch[1]));
    if (n) n.is_read = true;
    return { ok: true } as T;
  }
  if (pathname === '/api/notifications/settings') {
    if (method === 'GET') return s.notification_settings as T;
    s.notification_settings = { ...s.notification_settings, ...parseBodyJson(options.body) } as NotificationSettings;
    return s.notification_settings as T;
  }
  if (pathname === '/api/notifications/test-telegram' || pathname === '/api/notifications/test-email') {
    return { ok: false, error: 'Live Telegram/SMTP delivery is disabled in static web demo mode.' } as T;
  }

  if (pathname === '/api/resumes') {
    return { items: s.resumes } as T;
  }
  if (pathname === '/api/resumes/upload' && method === 'POST') {
    const created: ResumeItem = {
      id: s.resumes.length + 1,
      name: 'Uploaded Demo Resume',
      track: 'General',
      filename: 'uploaded_demo_resume.pdf',
      file_size_bytes: 34500,
      is_active: true,
      skills: s.profile.skills.slice(0, 20),
      text_preview: 'Interactive demo mode preview generated in browser memory.',
      characters_count: 1400,
      matched_jobs_count: s.jobs.length,
      has_file: false,
      uploaded_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    s.resumes.unshift(created);
    return { resume: created, rescored_jobs: s.jobs.length } as T;
  }
  const resPagesMatch = pathname.match(/^\/api\/resumes\/(\d+)\/pdf-pages$/);
  if (resPagesMatch) {
    return { pages: [] } as T;
  }
  const resPrevMatch = pathname.match(/^\/api\/resumes\/(\d+)\/preview$/);
  if (resPrevMatch) {
    const r = s.resumes.find((x) => x.id === Number(resPrevMatch[1])) || s.resumes[0];
    return {
      id: r.id,
      name: r.name,
      track: r.track,
      filename: r.filename,
      ext: '.tex',
      has_pdf: false,
      can_compile_pdf: false,
      inline_pdf_url: '',
      download_url: '#demo',
      download_pdf_url: '#demo',
      preview_html: `<div style="font-family:Georgia,serif;background:#fff;color:#111;padding:24px;line-height:1.5;"><h2 style="margin-top:0;">${r.name}</h2><p>${r.text_preview}</p><p style="font-size:12px;color:#555;">Track: ${r.track} • ${r.skills.length} extracted skills</p></div>`,
      raw_latex: `% ${r.name}\n% Full LaTeX & PDF files are available in github.com/VaibhavBunke777/global-career-radar`,
      extracted_text: r.text_preview,
      skills: r.skills,
    } as T;
  }
  const resModMatch = pathname.match(/^\/api\/resumes\/(\d+)$/);
  if (resModMatch) {
    const rid = Number(resModMatch[1]);
    const idx = s.resumes.findIndex((r) => r.id === rid);
    if (idx !== -1 && method === 'PATCH') {
      const body = parseBodyJson(options.body);
      s.resumes[idx] = { ...s.resumes[idx], ...body } as ResumeItem;
      return { rescored_jobs: s.jobs.length } as T;
    }
    if (idx !== -1 && method === 'DELETE') {
      s.resumes.splice(idx, 1);
      return { rescored_jobs: s.jobs.length } as T;
    }
  }

  if (pathname === '/api/ats-studio/jd-benchmarks') {
    const tr = params.get('track') || 'General';
    return (s.jd_benchmarks[tr] || s.jd_benchmarks.General || { sample_size: 80, top_keywords: [] }) as T;
  }
  if (pathname === '/api/ats-studio/optimize' && method === 'POST') {
    const fd = options.body instanceof FormData ? options.body : null;
    const track = String(fd?.get('track') || 'Finance');
    const customJd = String(fd?.get('custom_jd') || '');
    const email = String(fd?.get('email') || 'vaibhavbunke@iitb.ac.in');
    const location = String(fd?.get('location') || 'Mumbai, India');
    const github = String(fd?.get('github') || 'https://github.com/VaibhavBunke777');
    const linkedin = String(fd?.get('linkedin') || 'https://www.linkedin.com/in/vaibhavbunke');
    const phone = String(fd?.get('phone') || '');
    return buildDemoAtsResult(s, track, customJd, email, location, github, linkedin, phone) as T;
  }
  if (pathname === '/api/ats-studio/compile-latex' && method === 'POST') {
    const body = parseBodyJson(options.body);
    const runId = String(body.run_id || '');
    const run = atsRuns[runId];
    return {
      ok: true,
      latex_filename: run?.latex_filename || 'Vaibhav_Bunke_Demo.tex',
      saved_latex_path: '',
      latex_source: String(body.latex_source || run?.latex_source || ''),
      one_page_verified: true,
      pdf_available: false,
      pdf_pages: 1,
      pdf_parse_verified: true,
      pdf_compile_log: 'Static web demo mode: LaTeX edits saved in browser memory (local FastAPI + xelatex required for binary PDF compilation).',
      pdf_page_urls: [],
      download_urls: { pdf: null, docx: '#demo', tex: '#demo' },
    } as T;
  }
  const saveLibMatch = pathname.match(/^\/api\/ats-studio\/save-to-library\/([^/]+)$/);
  if (saveLibMatch && method === 'POST') {
    const run = atsRuns[saveLibMatch[1]];
    const created: ResumeItem = {
      id: s.resumes.length + 1,
      name: `${run?.track || 'Custom'} Optimized Resume (${run?.final.total_score || 98}/100)`,
      track: run?.track || 'General',
      filename: run?.latex_filename || 'optimized_demo.tex',
      file_size_bytes: 11200,
      is_active: true,
      skills: run?.final.matched_jd_keywords || [],
      text_preview: run?.structured_resume.summary || 'ATS Optimized Resume',
      characters_count: 4200,
      matched_jobs_count: s.jobs.length,
      has_file: false,
      uploaded_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    s.resumes.unshift(created);
    return { ok: true, resume: created, rescored_jobs: s.jobs.length } as T;
  }

  if (pathname === '/api/profile') {
    if (method === 'GET') return s.profile as T;
    s.profile = { ...s.profile, ...parseBodyJson(options.body) } as CandidateProfile;
    return { rescored_jobs: s.jobs.length } as T;
  }
  if (pathname === '/api/profile/upload-resume' && method === 'POST') {
    return { filename: 'demo_resume.pdf', skills_count: s.profile.skills.length, rescored_jobs: s.jobs.length } as T;
  }
  if (pathname === '/api/profile/rescore' && method === 'POST') {
    return { rescored_jobs: s.jobs.length } as T;
  }

  if (pathname === '/api/system/monitoring-health') {
    return s.monitoring_health as T;
  }
  if (pathname === '/api/system/refresh-status') {
    return makeRefreshStatus(s) as T;
  }
  if (pathname === '/api/system/refresh-latest') {
    const st = makeRefreshStatus(s, params.get('scope') || 'latest');
    return { ok: true, started: false, reason: 'demo_mode', message: st.message, status: st } as T;
  }
  if (pathname === '/api/system/scan-now') {
    return { ok: true, message: 'Interactive web demo: showing snapshot of 94 pre-indexed ATS connectors.' } as T;
  }
  if (pathname === '/api/system/maintenance') {
    return { expired_by_deadline: 0, closing_soon_marked: 0 } as T;
  }

  throw new Error(`Unhandled demo route: ${method} ${pathname}`);
}
