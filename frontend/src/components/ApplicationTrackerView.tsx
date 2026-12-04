import React, { useEffect, useState } from 'react';
import { AlertTriangle, ArrowUpRight, Kanban, Plus, Table, Trash2 } from 'lucide-react';
import { apiFetch, formatShortDate } from '../api';
import { ApplicationItem } from '../types';

const STATUSES = [
  'Discovered',
  'Shortlisted',
  'Eligibility Verification',
  'Application In Progress',
  'Applied',
  'Online Assessment',
  'Interview',
  'Offer',
  'Rejected',
  'Withdrawn',
];

export const ApplicationTrackerView: React.FC = () => {
  const [items, setItems] = useState<ApplicationItem[]>([]);
  const [viewMode, setViewMode] = useState<'kanban' | 'table'>('kanban');
  const [showAdd, setShowAdd] = useState(false);
  const [editing, setEditing] = useState<ApplicationItem | null>(null);

  const [form, setForm] = useState({
    company_name: '',
    role_title: '',
    application_url: '',
    status: 'Applied',
    resume_version: 'Finance',
    referral_contact: '',
    recruiter_contact: '',
    assessment_deadline: '',
    interview_date: '',
    followup_date: '',
    notes: '',
  });

  const load = async () => {
    const res = await apiFetch<{ items: ApplicationItem[] }>('/api/applications');
    setItems(res.items);
  };

  useEffect(() => {
    load();
  }, []);

  const dueFollowups = items.filter((a) => a.is_followup_due);

  const moveStatus = async (id: number, newStatus: string) => {
    await apiFetch(`/api/applications/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status: newStatus }),
    });
    setItems((prev) => prev.map((a) => (a.id === id ? { ...a, status: newStatus } : a)));
  };

  const handleDelete = async (id: number) => {
    await apiFetch(`/api/applications/${id}`, { method: 'DELETE' });
    setItems((prev) => prev.filter((a) => a.id !== id));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: Record<string, unknown> = {
      company_name: form.company_name,
      role_title: form.role_title,
      application_url: form.application_url,
      status: form.status,
      resume_version: form.resume_version,
      referral_contact: form.referral_contact,
      recruiter_contact: form.recruiter_contact,
      notes: form.notes,
      assessment_deadline: form.assessment_deadline ? `${form.assessment_deadline}T12:00:00` : null,
      interview_date: form.interview_date ? `${form.interview_date}T12:00:00` : null,
      followup_date: form.followup_date ? `${form.followup_date}T09:00:00` : null,
    };
    if (editing) {
      await apiFetch(`/api/applications/${editing.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
    } else {
      await apiFetch('/api/applications', { method: 'POST', body: JSON.stringify(payload) });
    }
    setShowAdd(false);
    setEditing(null);
    setForm({
      company_name: '',
      role_title: '',
      application_url: '',
      status: 'Applied',
      resume_version: 'Finance',
      referral_contact: '',
      recruiter_contact: '',
      assessment_deadline: '',
      interview_date: '',
      followup_date: '',
      notes: '',
    });
    await load();
  };

  const openEdit = (a: ApplicationItem) => {
    setEditing(a);
    setForm({
      company_name: a.company_name,
      role_title: a.role_title,
      application_url: a.application_url,
      status: a.status,
      resume_version: a.resume_version,
      referral_contact: a.referral_contact,
      recruiter_contact: a.recruiter_contact,
      assessment_deadline: a.assessment_deadline ? a.assessment_deadline.slice(0, 10) : '',
      interview_date: a.interview_date ? a.interview_date.slice(0, 10) : '',
      followup_date: a.followup_date ? a.followup_date.slice(0, 10) : '',
      notes: a.notes,
    });
    setShowAdd(true);
  };

  return (
    <div className="space-y-4">
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-white">Application Tracking System</h1>
          <p className="text-xs text-slate-400">
            Track referrals, resume versions, OAs, interviews, and follow-ups ({items.length} tracked).
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex bg-[#090B10] border border-[#1E2534] rounded-lg p-0.5">
            <button
              onClick={() => setViewMode('kanban')}
              className={`px-3 py-1.5 rounded text-xs font-medium flex items-center gap-1.5 ${
                viewMode === 'kanban' ? 'bg-blue-600 text-white' : 'text-slate-400'
              }`}
            >
              <Kanban className="w-3.5 h-3.5" /> Kanban
            </button>
            <button
              onClick={() => setViewMode('table')}
              className={`px-3 py-1.5 rounded text-xs font-medium flex items-center gap-1.5 ${
                viewMode === 'table' ? 'bg-blue-600 text-white' : 'text-slate-400'
              }`}
            >
              <Table className="w-3.5 h-3.5" /> Table
            </button>
          </div>
          <button
            onClick={() => {
              setEditing(null);
              setShowAdd(true);
            }}
            className="flex items-center gap-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg"
          >
            <Plus className="w-3.5 h-3.5" /> Add Application
          </button>
        </div>
      </div>

      {dueFollowups.length > 0 && (
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-4 flex items-center gap-3 text-xs text-amber-200">
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
          <span>
            <strong>{dueFollowups.length} follow-up reminder(s) due:</strong>{' '}
            {dueFollowups.map((d) => `${d.company_name} (${d.role_title})`).join(', ')}
          </span>
        </div>
      )}

      {showAdd && (
        <form onSubmit={handleSubmit} className="bg-[#11141C] border border-blue-500/40 rounded-xl p-5 space-y-3">
          <div className="text-sm font-semibold text-white">{editing ? 'Edit Application' : 'Log New Application'}</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input required value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} placeholder="Company *" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input required value={form.role_title} onChange={(e) => setForm({ ...form, role_title: e.target.value })} placeholder="Role Title *" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input value={form.application_url} onChange={(e) => setForm({ ...form, application_url: e.target.value })} placeholder="Official Application URL" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })} className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white">
              {STATUSES.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <input value={form.resume_version} onChange={(e) => setForm({ ...form, resume_version: e.target.value })} placeholder="Resume Version (Quant/Finance/PM)" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input value={form.referral_contact} onChange={(e) => setForm({ ...form, referral_contact: e.target.value })} placeholder="Referral Contact" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input value={form.recruiter_contact} onChange={(e) => setForm({ ...form, recruiter_contact: e.target.value })} placeholder="Recruiter Contact" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input type="date" value={form.followup_date} onChange={(e) => setForm({ ...form, followup_date: e.target.value })} title="Follow-up Date" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input type="date" value={form.assessment_deadline} onChange={(e) => setForm({ ...form, assessment_deadline: e.target.value })} title="Assessment Deadline" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input type="date" value={form.interview_date} onChange={(e) => setForm({ ...form, interview_date: e.target.value })} title="Interview Date" className="bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
            <input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} placeholder="Notes" className="sm:col-span-2 bg-[#090B10] border border-[#1E2534] rounded px-3 py-2 text-xs text-white" />
          </div>
          <div className="flex gap-2">
            <button type="submit" className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg">
              {editing ? 'Save Changes' : 'Create Application'}
            </button>
            <button type="button" onClick={() => setShowAdd(false)} className="px-4 py-2 bg-[#161B26] text-slate-300 text-xs rounded-lg">
              Cancel
            </button>
          </div>
        </form>
      )}

      {viewMode === 'kanban' ? (
        <div className="flex gap-3 overflow-x-auto pb-4">
          {STATUSES.map((col) => {
            const colItems = items.filter((a) => a.status === col);
            return (
              <div key={col} className="w-64 shrink-0 bg-[#11141C] border border-[#1E2534] rounded-xl flex flex-col max-h-[650px]">
                <div className="px-3.5 py-2.5 border-b border-[#1E2534] flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-200 truncate">{col}</span>
                  <span className="text-[11px] font-mono text-slate-400 bg-[#090B10] px-1.5 py-0.5 rounded">{colItems.length}</span>
                </div>
                <div className="p-2.5 space-y-2.5 overflow-y-auto flex-1">
                  {colItems.map((a) => (
                    <div key={a.id} className="bg-[#090B10] border border-[#1E2534] rounded-lg p-3 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="text-xs font-mono text-blue-400 font-semibold">{a.company_name}</div>
                          <div className="text-xs font-medium text-white mt-0.5">{a.role_title}</div>
                        </div>
                        <button onClick={() => handleDelete(a.id)} className="text-slate-500 hover:text-rose-400">
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                      {a.resume_version && <div className="text-[10px] text-slate-400">Resume: {a.resume_version}</div>}
                      {a.is_followup_due && <div className="text-[10px] text-amber-400 font-mono">⚠ Follow-up due</div>}
                      <select
                        value={a.status}
                        onChange={(e) => moveStatus(a.id, e.target.value)}
                        className="w-full bg-[#11141C] border border-[#1E2534] rounded px-2 py-1 text-[11px] text-slate-200"
                      >
                        {STATUSES.map((s) => (
                          <option key={s} value={s}>{s}</option>
                        ))}
                      </select>
                      <div className="flex items-center justify-between pt-1">
                        <button onClick={() => openEdit(a)} className="text-[11px] text-slate-400 hover:text-white">
                          Edit details
                        </button>
                        {a.application_url && (
                          <a href={a.application_url} target="_blank" rel="noopener noreferrer" className="text-[11px] text-blue-400 flex items-center gap-0.5">
                            URL <ArrowUpRight className="w-3 h-3" />
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="bg-[#11141C] border border-[#1E2534] rounded-xl overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#0C0F16] border-b border-[#1E2534] text-slate-400 font-mono uppercase text-[10px]">
              <tr>
                <th className="px-4 py-3">Company</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Resume</th>
                <th className="px-4 py-3">Referral</th>
                <th className="px-4 py-3">Follow-Up</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E2534]">
              {items.map((a) => (
                <tr key={a.id} className="hover:bg-[#161B26]">
                  <td className="px-4 py-3 font-semibold text-blue-400">{a.company_name}</td>
                  <td className="px-4 py-3 text-white">{a.role_title}</td>
                  <td className="px-4 py-3">
                    <select
                      value={a.status}
                      onChange={(e) => moveStatus(a.id, e.target.value)}
                      className="bg-[#090B10] border border-[#1E2534] rounded px-2 py-1 text-xs text-white"
                    >
                      {STATUSES.map((s) => (
                        <option key={s} value={s}>{s}</option>
                      ))}
                    </select>
                  </td>
                  <td className="px-4 py-3 text-slate-300">{a.resume_version || '—'}</td>
                  <td className="px-4 py-3 text-slate-300">{a.referral_contact || '—'}</td>
                  <td className="px-4 py-3 font-mono text-slate-400">{a.followup_date ? formatShortDate(a.followup_date) : '—'}</td>
                  <td className="px-4 py-3 flex items-center gap-2">
                    <button onClick={() => openEdit(a)} className="text-blue-400 hover:underline">Edit</button>
                    <button onClick={() => handleDelete(a.id)} className="text-rose-400 hover:underline">Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
