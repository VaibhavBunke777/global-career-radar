import React, { useEffect, useState } from 'react';
import { Activity, Bell, Download, RefreshCw, Shield, Sliders, Upload } from 'lucide-react';
import { apiFetch, formatIstDateTime } from '../api';
import { CandidateProfile, NotificationSettings } from '../types';

interface MonitoringHealth {
  scheduler_running: boolean;
  intervals_minutes: { high_priority: number; normal_priority: number; secondary_feed: number };
  integrations_configured: { telegram: boolean; email_smtp: boolean; llm_key: boolean };
  failing_sources: { id: number; name: string; ats_type: string; status: string; consecutive_failures: number; last_error: string }[];
  recent_runs: {
    id: number;
    source_name: string;
    ats_type: string;
    started_at: string;
    status: string;
    jobs_fetched: number;
    new_jobs: number;
    duration_ms: number;
    error_message: string | null;
  }[];
}

export const SettingsView: React.FC = () => {
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [notifSettings, setNotifSettings] = useState<NotificationSettings | null>(null);
  const [health, setHealth] = useState<MonitoringHealth | null>(null);
  const [statusMsg, setStatusMsg] = useState('');
  const [uploading, setUploading] = useState(false);

  const loadAll = async () => {
    const [p, ns, mh] = await Promise.all([
      apiFetch<CandidateProfile>('/api/profile'),
      apiFetch<NotificationSettings>('/api/notifications/settings'),
      apiFetch<MonitoringHealth>('/api/system/monitoring-health'),
    ]);
    setProfile(p);
    setNotifSettings(ns);
    setHealth(mh);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const saveProfile = async () => {
    if (!profile) return;
    const res = await apiFetch<{ rescored_jobs: number }>('/api/profile', {
      method: 'PATCH',
      body: JSON.stringify({
        cpi: profile.cpi,
        graduation_year: profile.graduation_year,
        notification_threshold: profile.notification_threshold,
        max_experience_years: profile.max_experience_years,
        allow_stretch_years: profile.allow_stretch_years,
        international_enabled: profile.international_enabled,
        weights: profile.weights,
      }),
    });
    setStatusMsg(`Profile & weights saved. Re-scored ${res.rescored_jobs} active jobs!`);
  };

  const saveNotif = async () => {
    if (!notifSettings) return;
    await apiFetch('/api/notifications/settings', {
      method: 'PATCH',
      body: JSON.stringify(notifSettings),
    });
    setStatusMsg('Notification preferences updated.');
  };

  const handleResumeUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await apiFetch<{ filename: string; skills_count: number; rescored_jobs: number }>(
        '/api/profile/upload-resume',
        { method: 'POST', body: fd }
      );
      setStatusMsg(`Uploaded ${res.filename} (${res.skills_count} skills matched) and re-scored ${res.rescored_jobs} jobs!`);
      await loadAll();
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const requestBrowserNotifs = async () => {
    if (!('Notification' in window)) {
      setStatusMsg('Browser notifications are not supported in this browser.');
      return;
    }
    const perm = await Notification.requestPermission();
    setStatusMsg(`Browser notification permission: ${perm}`);
  };

  const runFullScan = async () => {
    const res = await apiFetch<{ message: string }>('/api/system/scan-now?priority=all&limit=40', { method: 'POST' });
    setStatusMsg(res.message);
  };

  const runMaintenance = async () => {
    const res = await apiFetch<{ expired_by_deadline: number; closing_soon_marked: number }>('/api/system/maintenance', {
      method: 'POST',
    });
    setStatusMsg(`Maintenance complete: ${res.expired_by_deadline} expired, ${res.closing_soon_marked} closing soon.`);
  };

  if (!profile || !notifSettings || !health) {
    return <div className="p-10 text-center text-sm text-slate-400">Loading system configuration...</div>;
  }

  return (
    <div className="space-y-6">
      {statusMsg && (
        <div className="bg-blue-600/15 border border-blue-500/40 text-blue-200 text-xs font-mono px-4 py-2.5 rounded-lg">
          {statusMsg}
        </div>
      )}

      {/* Candidate Profile & Resume Upload */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Sliders className="w-4 h-4 text-blue-400" /> Candidate Profile &amp; AI Matching Weights
            </h2>
            <p className="text-xs text-slate-400">
              {profile.institution} • {profile.degree} {profile.branch} • Minor: {profile.minor}
            </p>
          </div>
          <label className="cursor-pointer flex items-center gap-2 px-3.5 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg">
            <Upload className="w-3.5 h-3.5" />
            {uploading ? 'Parsing & Re-scoring...' : 'Upload Resume (PDF/TXT/TEX)'}
            <input type="file" accept=".pdf,.txt,.tex" onChange={handleResumeUpload} className="hidden" />
          </label>
        </div>

        {profile.uploaded_resume_filename && (
          <div className="text-xs font-mono text-emerald-400 bg-emerald-500/10 border border-emerald-500/30 rounded px-3 py-2">
            Active Custom Resume: {profile.uploaded_resume_filename}
          </div>
        )}

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">CPI</label>
            <input type="number" step="0.01" value={profile.cpi} onChange={(e) => setProfile({ ...profile, cpi: Number(e.target.value) })} className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Notification Threshold</label>
            <input type="number" min={0} max={100} value={profile.notification_threshold} onChange={(e) => setProfile({ ...profile, notification_threshold: Number(e.target.value) })} className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Max Exp Years (Fresher)</label>
            <input type="number" min={0} max={5} value={profile.max_experience_years} onChange={(e) => setProfile({ ...profile, max_experience_years: Number(e.target.value) })} className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white" />
          </div>
          <div className="flex items-end pb-1.5">
            <label className="flex items-center gap-2 text-slate-200 cursor-pointer">
              <input type="checkbox" checked={profile.international_enabled} onChange={(e) => setProfile({ ...profile, international_enabled: e.target.checked })} />
              International Roles Enabled
            </label>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs pt-2 border-t border-[#1E2534]">
          {Object.entries(profile.weights).map(([k, v]) => (
            <div key={k}>
              <label className="block text-slate-400 mb-1 capitalize">{k.replace('_', ' ')} (%)</label>
              <input
                type="number"
                value={v}
                onChange={(e) => setProfile({ ...profile, weights: { ...profile.weights, [k]: Number(e.target.value) } })}
                className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white font-mono"
              />
            </div>
          ))}
        </div>

        <button onClick={saveProfile} className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg">
          Save Weights &amp; Re-score Active Jobs
        </button>
      </div>

      {/* Notification Channels */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-white flex items-center gap-2">
            <Bell className="w-4 h-4 text-amber-400" /> Notification Channels &amp; Thresholds
          </h2>
          <button onClick={requestBrowserNotifs} className="px-3 py-1.5 bg-[#161B26] border border-[#1E2534] text-xs text-slate-200 rounded-lg">
            Enable Browser Push Permission
          </button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <label className="flex items-center gap-2 text-slate-200">
            <input type="checkbox" checked={notifSettings.in_app_enabled} onChange={(e) => setNotifSettings({ ...notifSettings, in_app_enabled: e.target.checked })} />
            In-App Real-Time
          </label>
          <label className="flex items-center gap-2 text-slate-200">
            <input type="checkbox" checked={notifSettings.telegram_enabled} onChange={(e) => setNotifSettings({ ...notifSettings, telegram_enabled: e.target.checked })} />
            Telegram Instant ({health.integrations_configured.telegram ? 'Connected' : 'Needs .env Token'})
          </label>
          <label className="flex items-center gap-2 text-slate-200">
            <input type="checkbox" checked={notifSettings.email_enabled} onChange={(e) => setNotifSettings({ ...notifSettings, email_enabled: e.target.checked })} />
            Email SMTP ({health.integrations_configured.email_smtp ? 'Connected' : 'Needs .env SMTP'})
          </label>
          <label className="flex items-center gap-2 text-slate-200">
            <input type="checkbox" checked={notifSettings.browser_push_enabled} onChange={(e) => setNotifSettings({ ...notifSettings, browser_push_enabled: e.target.checked })} />
            Browser Desktop Push
          </label>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">Alert Threshold (Default 70)</label>
            <input type="number" value={notifSettings.min_score_alert} onChange={(e) => setNotifSettings({ ...notifSettings, min_score_alert: Number(e.target.value) })} className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">P0 Immediate Threshold</label>
            <input type="number" value={notifSettings.p0_threshold} onChange={(e) => setNotifSettings({ ...notifSettings, p0_threshold: Number(e.target.value) })} className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Email Recipient</label>
            <input value={notifSettings.email_recipient} onChange={(e) => setNotifSettings({ ...notifSettings, email_recipient: e.target.value })} className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Telegram Chat ID Override</label>
            <input value={notifSettings.telegram_chat_id_override} onChange={(e) => setNotifSettings({ ...notifSettings, telegram_chat_id_override: e.target.value })} placeholder="Optional" className="w-full bg-[#090B10] border border-[#1E2534] rounded px-2.5 py-1.5 text-white" />
          </div>
        </div>

        <button onClick={saveNotif} className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg">
          Save Notification Settings
        </button>
      </div>

      {/* Monitoring Health & Backup */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Activity className="w-4 h-4 text-emerald-400" /> Monitoring Health &amp; Data Recovery
            </h2>
            <p className="text-xs text-slate-400">
              Scheduler: <strong className="text-emerald-400">{health.scheduler_running ? 'RUNNING' : 'PAUSED'}</strong> • Intervals: High{' '}
              {health.intervals_minutes.high_priority}m / Normal {health.intervals_minutes.normal_priority}m / Secondary{' '}
              {health.intervals_minutes.secondary_feed}m
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={runFullScan} className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 text-white text-xs font-semibold rounded-lg">
              <RefreshCw className="w-3.5 h-3.5" /> Scan All Sources
            </button>
            <button onClick={runMaintenance} className="flex items-center gap-1.5 px-3 py-1.5 bg-[#161B26] border border-[#1E2534] text-xs text-white rounded-lg">
              <Shield className="w-3.5 h-3.5" /> Run Expiry Check
            </button>
            <a href="/api/system/backup-db" className="flex items-center gap-1.5 px-3 py-1.5 bg-[#161B26] border border-[#1E2534] text-xs text-white rounded-lg">
              <Download className="w-3.5 h-3.5" /> Backup DB
            </a>
          </div>
        </div>

        {health.failing_sources.length > 0 && (
          <div className="bg-rose-500/10 border border-rose-500/30 rounded-lg p-3 text-xs text-rose-200">
            <strong>Source Warnings ({health.failing_sources.length}):</strong>{' '}
            {health.failing_sources.map((f) => `${f.name} (${f.status}: ${f.last_error})`).join(' | ')}
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[10px] font-mono uppercase text-slate-400 border-b border-[#1E2534]">
              <tr>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-3">ATS</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Fetched</th>
                <th className="py-2 pr-3">New</th>
                <th className="py-2 pr-3">Time (ms)</th>
                <th className="py-2">Started</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E2534]">
              {health.recent_runs.slice(0, 15).map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-3 font-medium text-white">{r.source_name}</td>
                  <td className="py-2 pr-3 font-mono text-slate-400">{r.ats_type}</td>
                  <td className="py-2 pr-3">
                    <span className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${r.status === 'success' ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'}`}>
                      {r.status}
                    </span>
                  </td>
                  <td className="py-2 pr-3 font-mono">{r.jobs_fetched}</td>
                  <td className="py-2 pr-3 font-mono text-blue-300">{r.new_jobs}</td>
                  <td className="py-2 pr-3 font-mono text-slate-400">{r.duration_ms}</td>
                  <td className="py-2 font-mono text-slate-500">{formatIstDateTime(r.started_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
