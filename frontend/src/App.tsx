import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Clock, Menu, Radar, RefreshCw, Sparkles } from 'lucide-react';
import { IS_DEMO_MODE, apiFetch, formatIstDateTime } from './api';
import { AnalyticsView } from './components/AnalyticsView';
import { ApplicationTrackerView } from './components/ApplicationTrackerView';
import { AtsResumeStudioView } from './components/AtsResumeStudioView';
import { CompaniesView } from './components/CompaniesView';
import { DubaiFinanceView } from './components/DubaiFinanceView';
import { ForeignRemoteAIView } from './components/ForeignRemoteAIView';
import { JobDetailModal } from './components/JobDetailModal';
import { JobFeedView } from './components/JobFeedView';
import { LoginView } from './components/LoginView';
import { NotificationsView } from './components/NotificationsView';
import { OverviewView } from './components/OverviewView';
import { ResumesView } from './components/ResumesView';
import { SettingsView } from './components/SettingsView';
import { Sidebar } from './components/Sidebar';
import { LiveRefreshStatus, NavSection, OverviewMetrics, User } from './types';

export function App() {
  const [user, setUser] = useState<User | null>({
    id: 1,
    username: 'vaibhav',
    email: 'vaibhavbunke@iitb.ac.in',
    full_name: 'Vaibhav Bunke',
    auth_required: false,
  });
  const [authRequired, setAuthRequired] = useState(false);
  const [section, setSection] = useState<NavSection>('overview');
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);
  const [unreadCount, setUnreadCount] = useState(0);
  const [lastScanAt, setLastScanAt] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [liveToast, setLiveToast] = useState<string>('');
  const [refreshStatus, setRefreshStatus] = useState<LiveRefreshStatus | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [forceNewestTick, setForceNewestTick] = useState(0);
  const [recentNewJobs, setRecentNewJobs] = useState(0);
  const [studioPreload, setStudioPreload] = useState<{ jd: string; track: string } | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const refreshPulse = useCallback(async () => {
    try {
      const m = await apiFetch<OverviewMetrics>('/api/analytics/overview');
      setUnreadCount(m.unread_notifications);
      setLastScanAt(m.last_scan_at);
    } catch {
      // ignore
    }
  }, []);

  const pollRefreshStatus = useCallback(() => {
    stopPolling();
    pollTimerRef.current = window.setInterval(async () => {
      try {
        const st = await apiFetch<LiveRefreshStatus>('/api/system/refresh-status');
        setRefreshStatus(st);
        if (!st.running) {
          stopPolling();
          setRefreshTick((t) => t + 1);
          refreshPulse();
          if (st.new_jobs > 0) {
            setRecentNewJobs(st.new_jobs);
          }
          if (st.finished_at) {
            setLastScanAt(st.finished_at);
          }
        }
      } catch {
        stopPolling();
      }
    }, 1500);
  }, [refreshPulse, stopPolling]);

  const triggerLiveRefresh = useCallback(
    async (scopeOverride?: 'latest' | 'india' | 'foreign_remote' | 'dubai_finance' | 'all', force = true) => {
      const scope =
        scopeOverride ??
        (section === 'dubai_finance'
          ? 'dubai_finance'
          : section === 'foreign_remote_ai'
          ? 'foreign_remote'
          : section === 'india'
          ? 'india'
          : 'latest');
      const limit = scope === 'all' ? 140 : 40;
      try {
        const res = await apiFetch<{
          ok: boolean;
          started: boolean;
          reason: string;
          status: LiveRefreshStatus;
        }>(`/api/system/refresh-latest?scope=${scope}&limit=${limit}&force=${force ? 'true' : 'false'}&min_age_seconds=120`, {
          method: 'POST',
        });
        if (res.status) {
          setRefreshStatus(res.status);
        }
        if (res.started || res.reason === 'already_running') {
          setRefreshStatus((prev) =>
            prev
              ? { ...prev, running: true, message: prev.message || 'Fetching latest postings from live boards...' }
              : {
                  running: true,
                  scope,
                  progress_scanned: 0,
                  progress_total: limit,
                  current_source: 'Connecting to live ATS boards...',
                  success: 0,
                  errors: 0,
                  jobs_fetched: 0,
                  new_jobs: 0,
                  updated_jobs: 0,
                  expired_jobs: 0,
                  started_at: new Date().toISOString(),
                  finished_at: null,
                  last_completed_at: lastScanAt,
                  message: 'Fetching latest postings from live boards...',
                }
          );
          pollRefreshStatus();
        } else if (force) {
          setRefreshTick((t) => t + 1);
          refreshPulse();
        }
      } catch (err) {
        setLiveToast(err instanceof Error ? `Refresh failed: ${err.message}` : 'Live refresh failed');
        setTimeout(() => setLiveToast(''), 5000);
      }
    },
    [lastScanAt, pollRefreshStatus, refreshPulse, section]
  );

  useEffect(() => {
    apiFetch<User>('/api/auth/me')
      .then((u) => {
        setUser(u);
        setAuthRequired(Boolean(u.auth_required));
        refreshPulse();
        // Automatically fetch fresh postings on page load / Cmd+R (respects 2-min cooldown)
        if (!IS_DEMO_MODE) {
          triggerLiveRefresh('latest', false);
        }
      })
      .catch(() => {
        setAuthRequired(true);
        setUser(null);
      });
    return () => stopPolling();
  }, []);

  // Real-time Server-Sent Events for live alerts + live refresh progress
  useEffect(() => {
    if (!user || IS_DEMO_MODE) return;
    const es = new EventSource('/api/system/events', { withCredentials: true });
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data);
        if (parsed.type === 'notification') {
          setUnreadCount((c) => c + 1);
          setLiveToast(parsed.data?.title || 'New opportunity detected');
          setTimeout(() => setLiveToast(''), 6000);
          if ('Notification' in window && Notification.permission === 'granted' && parsed.data?.priority === 'P0') {
            new Notification('Global Career Radar • P0 Alert', {
              body: parsed.data?.title || 'High-match opportunity detected',
            });
          }
        } else if (parsed.type === 'refresh_progress') {
          setRefreshStatus(parsed.data as LiveRefreshStatus);
        } else if (parsed.type === 'scan_finished') {
          stopPolling();
          const newCnt = Number(parsed.data?.new_jobs || 0);
          if (newCnt > 0) {
            setRecentNewJobs(newCnt);
          }
          if (parsed.data?.finished_at) {
            setLastScanAt(parsed.data.finished_at);
          }
          setRefreshStatus((prev) =>
            prev
              ? {
                  ...prev,
                  running: false,
                  new_jobs: newCnt,
                  message: parsed.data?.message || prev.message,
                  finished_at: parsed.data?.finished_at || new Date().toISOString(),
                }
              : prev
          );
          setRefreshTick((t) => t + 1);
          refreshPulse();
        }
      } catch {
        // ignore keepalive
      }
    };
    return () => es.close();
  }, [user, refreshPulse, stopPolling]);

  const handleLogout = async () => {
    await apiFetch('/api/auth/logout', { method: 'POST' });
    setUser(null);
  };

  if (!user && authRequired) {
    return (
      <LoginView
        onSuccess={(u) => {
          setUser(u);
          refreshPulse();
          triggerLiveRefresh('latest', false);
        }}
      />
    );
  }

  const openJob = (id: number) => setSelectedJobId(id);
  const isRefreshing = Boolean(refreshStatus?.running);

  const openNewestFeed = () => {
    setRecentNewJobs(0);
    setSelectedJobId(null);
    setSection('feed');
    setForceNewestTick((t) => t + 1);
  };

  const renderMain = () => {
    if (selectedJobId !== null) {
      return (
        <JobDetailModal
          jobId={selectedJobId}
          onClose={() => setSelectedJobId(null)}
          onUpdated={refreshPulse}
          onOptimizeForJob={(jdText, track) => {
            setStudioPreload({ jd: jdText, track });
            setSelectedJobId(null);
            setSection('ats_studio');
          }}
        />
      );
    }

    switch (section) {
      case 'overview':
        return (
          <OverviewView
            onSelectJob={openJob}
            onNavigate={setSection}
            onRefreshPulse={refreshPulse}
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
          />
        );
      case 'india':
        return (
          <JobFeedView
            title="India & Remote-from-India Jobs"
            subtitle="All active roles in Mumbai, Bengaluru, Hyderabad, Gurugram, Pune, Noida, Chennai, GIFT City & India-compatible remote"
            presetIndiaOnly
            refreshTick={refreshTick}
            forceNewestTick={forceNewestTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('india', true)}
            onSelectJob={openJob}
          />
        );
      case 'dubai_finance':
        return (
          <DubaiFinanceView
            onSelectJob={openJob}
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('dubai_finance', true)}
            onTriggerStaleRefresh={() => triggerLiveRefresh('dubai_finance', false)}
          />
        );
      case 'feed':
        return (
          <JobFeedView
            title="Live Global Job Feed"
            subtitle="All verified official ATS vacancies ranked for Vaibhav Bunke (IIT Bombay '27)"
            refreshTick={refreshTick}
            forceNewestTick={forceNewestTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'finance':
        return (
          <JobFeedView
            title="Finance & Investment Banking"
            subtitle="IB, Private Equity, Venture Capital, Asset Management, Corporate Finance & Equity Research"
            presetIndustry="Finance"
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'consulting':
        return (
          <JobFeedView
            title="Consulting & Strategy"
            subtitle="Management consulting, corporate strategy, BizOps, and Chief of Staff / Founder's Office roles"
            presetIndustry="Consulting"
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'quant':
        return (
          <JobFeedView
            title="Quantitative Finance & Trading"
            subtitle="Quant Research, Algorithmic Trading, Market Making, Risk & Systematic Strategies"
            presetIndustry="Quant & Trading"
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'product':
        return (
          <JobFeedView
            title="Product & Technology"
            subtitle="APM, Product Analyst, Product Operations & High-Impact Early Career Tech"
            presetIndustry="Product & Technology"
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'fintech':
        return (
          <JobFeedView
            title="Fintech"
            subtitle="Payments, WealthTech, Digital Banking, Credit Infrastructure & Financial APIs"
            presetIndustry="Fintech"
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'ai_business':
        return (
          <JobFeedView
            title="AI & Business"
            subtitle="AI Strategy, Applied AI Product, Forward Deployed Strategist, Data Analytics & BI"
            presetIndustry="AI & Business"
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'graduate':
        return (
          <JobFeedView
            title="Graduate Programs & Internships"
            subtitle="Rotational programs, university graduate tracks & off-cycle conversion internships"
            presetIndustry="graduate_programs"
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'international':
        return (
          <JobFeedView
            title="International Opportunities Intelligence"
            subtitle="Global roles classified by visa sponsorship, work authorization, relocation & remote-from-India access"
            presetInternational
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'foreign_remote_ai':
        return (
          <ForeignRemoteAIView
            onSelectJob={openJob}
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('foreign_remote', true)}
          />
        );
      case 'resumes':
        return <ResumesView />;
      case 'ats_studio':
        return (
          <AtsResumeStudioView
            initialJd={studioPreload?.jd}
            initialTrack={studioPreload?.track}
            onResumesUpdated={refreshPulse}
          />
        );
      case 'saved':
        return (
          <JobFeedView
            title="Saved Opportunities"
            subtitle="Your shortlisted high-priority applications"
            presetSavedOnly
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
            onSelectJob={openJob}
          />
        );
      case 'tracker':
        return <ApplicationTrackerView />;
      case 'companies':
        return <CompaniesView onSelectJob={openJob} />;
      case 'notifications':
        return <NotificationsView onSelectJob={openJob} onRefreshPulse={refreshPulse} />;
      case 'analytics':
        return <AnalyticsView onSelectJob={openJob} />;
      case 'settings':
        return <SettingsView />;
      default:
        return (
          <OverviewView
            onSelectJob={openJob}
            onNavigate={setSection}
            onRefreshPulse={refreshPulse}
            refreshTick={refreshTick}
            isRefreshing={isRefreshing}
            onTriggerLiveRefresh={() => triggerLiveRefresh('latest', true)}
          />
        );
    }
  };

  return (
    <div className="min-h-screen bg-[#090B10] text-slate-100 flex">
      <Sidebar
        active={section}
        onSelect={(s) => {
          setSection(s);
          setSelectedJobId(null);
        }}
        unreadCount={unreadCount}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        onLogout={handleLogout}
        authRequired={authRequired}
      />

      <div className="flex-1 flex flex-col min-w-0">
        {/* Global Persistent Top Bar (Desktop + Mobile) with Dedicated Fetch Latest Jobs Button */}
        <header className="sticky top-0 z-30 bg-[#0C0F16]/95 backdrop-blur border-b border-[#1E2534] px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex items-center gap-3 min-w-0">
            <button onClick={() => setMobileOpen(true)} className="lg:hidden text-slate-300 p-1">
              <Menu className="w-5 h-5" />
            </button>
            <div className="lg:hidden flex items-center gap-1.5 text-xs font-bold tracking-wider uppercase text-white">
              <Radar className="w-4 h-4 text-blue-400" /> Career Radar
            </div>
            {IS_DEMO_MODE && (
              <span className="px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/40 text-amber-300 text-[10px] font-mono uppercase tracking-wider shrink-0">
                Live Demo
              </span>
            )}
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400 min-w-0">
              <span
                className={`w-2 h-2 rounded-full shrink-0 ${
                  isRefreshing ? 'bg-blue-400 animate-ping' : 'bg-emerald-400'
                }`}
              />
              {isRefreshing ? (
                <span className="font-mono text-blue-300 truncate">
                  {refreshStatus?.progress_total
                    ? `Live fetching ${refreshStatus.progress_scanned}/${refreshStatus.progress_total} boards${
                        refreshStatus.current_source ? ` (${refreshStatus.current_source})` : ''
                      } • +${refreshStatus.new_jobs} new`
                    : refreshStatus?.message || 'Fetching latest live jobs...'}
                </span>
              ) : (
                <span className="truncate">
                  <span className="text-slate-500">Live Sync:</span>{' '}
                  <span className="font-mono text-slate-300">
                    {formatIstDateTime(refreshStatus?.finished_at || lastScanAt)}
                  </span>
                  {refreshStatus?.message && refreshStatus.finished_at && (
                    <span className="ml-2 text-[11px] font-mono text-emerald-400/90 hidden xl:inline">
                      • {refreshStatus.message}
                    </span>
                  )}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {recentNewJobs > 0 && !isRefreshing && (
              <button
                onClick={openNewestFeed}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 text-xs font-semibold transition"
              >
                <Sparkles className="w-3.5 h-3.5" />+{recentNewJobs} New • View Latest
              </button>
            )}
            <button
              onClick={openNewestFeed}
              title="View newest job postings first"
              className="hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#161B26] hover:bg-[#1E2534] border border-[#273145] text-slate-200 text-xs font-medium transition"
            >
              <Clock className="w-3.5 h-3.5 text-cyan-400" />
              Latest Postings
            </button>
            <button
              onClick={() => triggerLiveRefresh(undefined, true)}
              disabled={isRefreshing}
              title="Fetch brand-new live job postings from official ATS & career feeds right now"
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white text-xs font-semibold shadow-sm transition"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
              {isRefreshing
                ? `Fetching (${refreshStatus?.progress_scanned ?? 0}/${refreshStatus?.progress_total || '...'})`
                : 'Fetch Latest Jobs'}
            </button>
          </div>
        </header>

        {liveToast && (
          <div className="mx-4 mt-4 bg-blue-600/20 border border-blue-500/40 text-blue-200 px-4 py-2.5 rounded-lg text-xs font-mono flex items-center justify-between">
            <span>🚨 {liveToast}</span>
            <button onClick={() => setSection('notifications')} className="underline">
              View Alerts
            </button>
          </div>
        )}

        <main className="flex-1 p-4 sm:p-6 max-w-[1560px] w-full mx-auto">{renderMain()}</main>
      </div>
    </div>
  );
}

export default App;
