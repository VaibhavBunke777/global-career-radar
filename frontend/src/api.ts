import { handleDemoApiFetch } from './demoApi';

export const IS_DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true';

const API_BASE = '';

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  if (IS_DEMO_MODE) {
    return handleDemoApiFetch<T>(path, options);
  }
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers as Record<string, string> | undefined),
  };

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    credentials: 'include',
    headers,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || err.message || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function formatIstDateTime(iso: string | null | undefined): string {
  if (!iso) return 'Not disclosed';
  try {
    const dt = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
    return dt.toLocaleString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }) + ' IST';
  } catch {
    return iso;
  }
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return 'Not verified';
  try {
    const dt = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
    return dt.toLocaleDateString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    });
  } catch {
    return iso;
  }
}

export function scoreBadgeColor(score: number): string {
  if (score >= 85) return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40';
  if (score >= 70) return 'bg-blue-500/15 text-blue-300 border-blue-500/40';
  if (score >= 55) return 'bg-amber-500/15 text-amber-300 border-amber-500/40';
  return 'bg-slate-700/40 text-slate-400 border-slate-600/40';
}

export function eligibilityBadge(status: string): { label: string; cls: string } {
  if (status === 'confirmed_eligible') {
    return { label: 'Confirmed Eligible', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' };
  }
  if (status === 'likely_ineligible') {
    return { label: 'Likely Ineligible', cls: 'bg-rose-500/15 text-rose-300 border-rose-500/30' };
  }
  return { label: 'Verify Eligibility', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' };
}
