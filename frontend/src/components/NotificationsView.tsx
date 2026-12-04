import React, { useEffect, useState } from 'react';
import { Bell, CheckCheck, Mail, Send } from 'lucide-react';
import { apiFetch, formatIstDateTime } from '../api';
import { NotificationItem } from '../types';

interface Props {
  onSelectJob: (jobId: number) => void;
  onRefreshPulse?: () => void;
}

export const NotificationsView: React.FC<Props> = ({ onSelectJob, onRefreshPulse }) => {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [tab, setTab] = useState<'all' | 'unread' | 'P0' | 'new_job' | 'followed_company' | 'system_alert'>('all');
  const [testResult, setTestResult] = useState('');

  const load = async () => {
    const params = new URLSearchParams({ limit: '100' });
    if (tab === 'unread') params.set('unread_only', 'true');
    if (tab === 'P0') params.set('priority', 'P0');
    if (['new_job', 'followed_company', 'system_alert'].includes(tab)) params.set('category', tab);
    const res = await apiFetch<{ unread_count: number; items: NotificationItem[] }>(`/api/notifications?${params.toString()}`);
    setItems(res.items);
    setUnreadCount(res.unread_count);
  };

  useEffect(() => {
    load();
  }, [tab]);

  const markRead = async (id: number) => {
    await apiFetch(`/api/notifications/${id}/read`, { method: 'POST' });
    setItems((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    setUnreadCount((c) => Math.max(0, c - 1));
    onRefreshPulse?.();
  };

  const markAllRead = async () => {
    await apiFetch('/api/notifications/read-all', { method: 'POST' });
    setItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
    setUnreadCount(0);
    onRefreshPulse?.();
  };

  const testTelegram = async () => {
    const res = await apiFetch<{ ok: boolean; error?: string }>('/api/notifications/test-telegram', { method: 'POST' });
    setTestResult(res.ok ? 'Telegram test message delivered!' : `Telegram: ${res.error}`);
  };

  const testEmail = async () => {
    const res = await apiFetch<{ ok: boolean; error?: string }>('/api/notifications/test-email', { method: 'POST' });
    setTestResult(res.ok ? 'Email test message delivered!' : `Email: ${res.error}`);
  };

  return (
    <div className="space-y-4">
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-white flex items-center gap-2">
            <Bell className="w-5 h-5 text-blue-400" /> Notification Centre
          </h1>
          <p className="text-xs text-slate-400">
            {unreadCount} unread alert(s) • Real-time In-App SSE + Telegram Bot + SMTP Email.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={testTelegram} className="flex items-center gap-1.5 px-3 py-1.5 bg-[#161B26] border border-[#1E2534] hover:border-blue-500/40 text-xs text-slate-200 rounded-lg">
            <Send className="w-3.5 h-3.5 text-sky-400" /> Test Telegram
          </button>
          <button onClick={testEmail} className="flex items-center gap-1.5 px-3 py-1.5 bg-[#161B26] border border-[#1E2534] hover:border-blue-500/40 text-xs text-slate-200 rounded-lg">
            <Mail className="w-3.5 h-3.5 text-emerald-400" /> Test Email
          </button>
          <button onClick={markAllRead} className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg">
            <CheckCheck className="w-3.5 h-3.5" /> Mark All Read
          </button>
        </div>
      </div>

      {testResult && (
        <div className="bg-[#11141C] border border-blue-500/40 rounded-lg px-4 py-2.5 text-xs font-mono text-blue-300">
          {testResult}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {[
          { id: 'all', label: 'All Alerts' },
          { id: 'unread', label: 'Unread' },
          { id: 'P0', label: 'P0 Immediate (85+)' },
          { id: 'new_job', label: 'New Vacancies' },
          { id: 'followed_company', label: 'Followed Companies' },
          { id: 'system_alert', label: 'System / Health' },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id as typeof tab)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
              tab === t.id
                ? 'bg-blue-600/20 text-blue-300 border-blue-500/40'
                : 'bg-[#11141C] text-slate-400 border-[#1E2534]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl divide-y divide-[#1E2534]">
        {items.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-400">No notifications in this category yet.</div>
        ) : (
          items.map((n) => (
            <div
              key={n.id}
              onClick={() => {
                if (!n.is_read) markRead(n.id);
                if (n.job_id) onSelectJob(n.job_id);
              }}
              className={`p-4 hover:bg-[#161B26] cursor-pointer transition flex items-start justify-between gap-4 ${
                n.is_read ? 'opacity-70' : 'bg-blue-950/10'
              }`}
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`px-1.5 py-0.5 text-[10px] font-mono font-bold rounded ${
                      n.priority === 'P0'
                        ? 'bg-rose-500/20 text-rose-300'
                        : n.priority === 'P1'
                        ? 'bg-amber-500/20 text-amber-300'
                        : 'bg-slate-700 text-slate-300'
                    }`}
                  >
                    {n.priority}
                  </span>
                  <span className="text-[11px] font-mono text-slate-400">{n.category}</span>
                  {n.channels_sent.map((ch) => (
                    <span key={ch} className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#090B10] border border-[#1E2534] text-emerald-300">
                      {ch}
                    </span>
                  ))}
                  {!n.is_read && <span className="w-2 h-2 rounded-full bg-blue-400" />}
                </div>
                <div className="text-sm font-semibold text-white">{n.title}</div>
                <div className="text-xs text-slate-300">{n.message}</div>
              </div>
              <div className="text-[11px] font-mono text-slate-500 shrink-0">{formatIstDateTime(n.created_at)}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
