import React, { useEffect, useState } from 'react';
import {
  ArrowUpRight,
  Check,
  CheckCircle2,
  Copy,
  Download,
  Eye,
  FileCode2,
  FileText,
  RefreshCw,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { apiFetch, formatIstDateTime } from '../api';
import { ResumeItem } from '../types';

const TRACK_OPTIONS = [
  'Finance',
  'Quant',
  'Consulting',
  'Product',
  'Tech',
  'VC / PE',
  'General',
  'Custom',
];

interface ResumePreviewData {
  id: number;
  name: string;
  track: string;
  filename: string;
  ext: string;
  has_pdf: boolean;
  can_compile_pdf: boolean;
  inline_pdf_url: string;
  download_url: string;
  download_pdf_url: string;
  preview_html: string;
  raw_latex: string;
  extracted_text: string;
  skills: string[];
}

export const ResumesView: React.FC = () => {
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [track, setTrack] = useState('Finance');
  const [customName, setCustomName] = useState('');
  const [uploading, setUploading] = useState(false);
  const [rescoring, setRescoring] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');

  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewData, setPreviewData] = useState<ResumePreviewData | null>(null);
  const [previewTab, setPreviewTab] = useState<'visual' | 'pdf' | 'latex' | 'text'>('visual');
  const [pdfPages, setPdfPages] = useState<string[]>([]);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [pdfError, setPdfError] = useState('');
  const [copiedLatex, setCopiedLatex] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ items: ResumeItem[] }>('/api/resumes');
      setResumes(res.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setStatusMsg('');
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('track', track);
      fd.append('name', customName.trim() || `${track} — ${file.name.replace(/\.[^.]+$/, '')}`);
      const res = await apiFetch<{ resume: ResumeItem; rescored_jobs: number }>('/api/resumes/upload', {
        method: 'POST',
        body: fd,
      });
      setCustomName('');
      setStatusMsg(
        `Uploaded "${res.resume.name}" (${res.resume.skills.length} skills extracted) and re-scored ${res.rescored_jobs.toLocaleString()} active jobs!`
      );
      await load();
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const toggleActive = async (r: ResumeItem) => {
    const res = await apiFetch<{ rescored_jobs: number }>(`/api/resumes/${r.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: !r.is_active }),
    });
    setStatusMsg(
      `${r.is_active ? 'Paused' : 'Activated'} "${r.name}" and re-scored ${res.rescored_jobs.toLocaleString()} jobs.`
    );
    await load();
  };

  const deleteResume = async (r: ResumeItem) => {
    const res = await apiFetch<{ rescored_jobs: number }>(`/api/resumes/${r.id}`, { method: 'DELETE' });
    setStatusMsg(`Removed "${r.name}" and re-scored ${res.rescored_jobs.toLocaleString()} jobs.`);
    if (previewData?.id === r.id) setPreviewData(null);
    await load();
  };

  const rescoreAll = async () => {
    setRescoring(true);
    try {
      const res = await apiFetch<{ rescored_jobs: number }>('/api/profile/rescore', { method: 'POST' });
      setStatusMsg(`Re-scored all ${res.rescored_jobs.toLocaleString()} active jobs against your active resumes.`);
      await load();
    } finally {
      setRescoring(false);
    }
  };

  const loadPdfPages = async (resumeId: number) => {
    setPdfLoading(true);
    setPdfError('');
    try {
      const res = await apiFetch<{ pages: string[] }>(`/api/resumes/${resumeId}/pdf-pages`);
      setPdfPages(res.pages || []);
    } catch (err: unknown) {
      setPdfError(err instanceof Error ? err.message : 'Could not render PDF preview');
    } finally {
      setPdfLoading(false);
    }
  };

  const openPreview = async (r: ResumeItem, initialTab?: 'visual' | 'pdf' | 'latex' | 'text') => {
    setPreviewLoading(true);
    setStatusMsg('');
    setPdfPages([]);
    setPdfError('');
    try {
      const data = await apiFetch<ResumePreviewData>(`/api/resumes/${r.id}/preview`);
      setPreviewData(data);
      const nextTab = initialTab ?? (data.has_pdf || data.can_compile_pdf ? 'pdf' : 'visual');
      setPreviewTab(nextTab);
      if (nextTab === 'pdf' || data.has_pdf) {
        void loadPdfPages(r.id);
      }
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : 'Could not load resume preview');
    } finally {
      setPreviewLoading(false);
    }
  };

  const switchPreviewTab = (tab: 'visual' | 'pdf' | 'latex' | 'text') => {
    setPreviewTab(tab);
    if (tab === 'pdf' && previewData && pdfPages.length === 0 && !pdfLoading) {
      void loadPdfPages(previewData.id);
    }
  };

  const copyPreviewLatex = async () => {
    if (!previewData?.raw_latex) return;
    await navigator.clipboard.writeText(previewData.raw_latex);
    setCopiedLatex(true);
    setTimeout(() => setCopiedLatex(false), 1800);
  };

  return (
    <div className="space-y-5">
      {/* Header & Multi-Resume Upload Box */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold text-white flex items-center gap-2">
              <FileText className="w-5 h-5 text-blue-400" /> My Resumes &amp; Role-Track Matching Hub
            </h1>
            <p className="text-xs text-slate-400 mt-0.5">
              Upload multiple tailored resumes (Finance, Quant, Consulting, Product, Tech, VC/PE). Preview any resume
              visually or as compiled PDF, download in original or PDF format, and power TF-IDF job matching.
            </p>
          </div>
          <button
            onClick={rescoreAll}
            disabled={rescoring}
            className="flex items-center gap-1.5 px-3.5 py-2 bg-[#161B26] hover:bg-[#1E2534] border border-[#273145] text-xs font-medium text-white rounded-lg shrink-0"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${rescoring ? 'animate-spin' : ''}`} />
            {rescoring ? 'Re-scoring...' : 'Re-score All Jobs'}
          </button>
        </div>

        <div className="bg-[#090B10] border border-dashed border-[#2C374E] rounded-xl p-4 grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
          <div>
            <label className="block text-[11px] font-mono text-slate-400 mb-1">Target Track</label>
            <select
              value={track}
              onChange={(e) => setTrack(e.target.value)}
              className="w-full bg-[#11141C] border border-[#1E2534] rounded-lg px-3 py-2 text-xs text-white"
            >
              {TRACK_OPTIONS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="block text-[11px] font-mono text-slate-400 mb-1">Resume Label (Optional)</label>
            <input
              value={customName}
              onChange={(e) => setCustomName(e.target.value)}
              placeholder="e.g. IB & Corporate Finance v3 (Nov 2026)"
              className="w-full bg-[#11141C] border border-[#1E2534] rounded-lg px-3 py-2 text-xs text-white placeholder-slate-500"
            />
          </div>
          <div>
            <label className="w-full cursor-pointer flex items-center justify-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg transition">
              <Upload className="w-3.5 h-3.5" />
              {uploading ? 'Uploading...' : 'Upload PDF / DOCX / TEX'}
              <input type="file" accept=".pdf,.docx,.tex,.txt" onChange={handleUpload} className="hidden" />
            </label>
          </div>
        </div>

        {statusMsg && (
          <div className="bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-mono px-4 py-2.5 rounded-lg">
            {statusMsg}
          </div>
        )}
      </div>

      {/* Resumes Grid */}
      {loading ? (
        <div className="p-10 text-center text-sm text-slate-400">Loading your resume library...</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {resumes.map((r) => {
            const isTex = r.filename.toLowerCase().endsWith('.tex');
            return (
              <div
                key={r.id}
                className={`bg-[#11141C] border rounded-xl p-5 space-y-3 transition ${
                  r.is_active ? 'border-[#253047]' : 'border-[#1E2534] opacity-65'
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2 py-0.5 text-[10px] font-mono font-semibold uppercase rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
                        {r.track}
                      </span>
                      <span
                        className={`px-2 py-0.5 text-[10px] font-mono rounded border ${
                          r.is_active
                            ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                            : 'bg-slate-800 text-slate-400 border-slate-700'
                        }`}
                      >
                        {r.is_active ? 'Active in Matcher' : 'Paused'}
                      </span>
                      <span className="text-[11px] font-mono text-slate-400">
                        {r.matched_jobs_count.toLocaleString()} best-matched jobs
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-white mt-1.5 truncate">{r.name}</h3>
                    <div className="text-[11px] font-mono text-slate-500 mt-0.5">
                      {r.filename} • {(r.file_size_bytes / 1024).toFixed(1)} KB • {r.characters_count.toLocaleString()}{' '}
                      chars • {formatIstDateTime(r.uploaded_at)}
                    </div>
                  </div>

                  <button
                    onClick={() => toggleActive(r)}
                    title={r.is_active ? 'Pause resume in matching' : 'Activate resume in matching'}
                    className={`p-1.5 rounded-lg border transition ${
                      r.is_active
                        ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                        : 'bg-[#090B10] border-[#1E2534] text-slate-500 hover:text-white'
                    }`}
                  >
                    <CheckCircle2 className="w-4 h-4" />
                  </button>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {r.skills.slice(0, 12).map((sk) => (
                    <span
                      key={sk}
                      className="px-2 py-0.5 text-[10px] rounded bg-[#090B10] border border-[#1E2534] text-slate-300"
                    >
                      {sk}
                    </span>
                  ))}
                  {r.skills.length > 12 && (
                    <span className="text-[10px] font-mono text-slate-500 self-center">+{r.skills.length - 12} more</span>
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-[#1E2534]">
                  <button
                    onClick={() => openPreview(r)}
                    disabled={previewLoading}
                    className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 rounded-lg text-xs font-semibold text-blue-300 transition"
                  >
                    <Eye className="w-3.5 h-3.5" /> Preview Resume
                  </button>
                  <div className="flex flex-wrap items-center gap-2">
                    <a
                      href={`/api/resumes/${r.id}/download`}
                      target="_blank"
                      rel="noopener noreferrer"
                      download={r.filename}
                      className="flex items-center gap-1 px-2.5 py-1.5 bg-[#161B26] hover:bg-[#1E2534] border border-[#273145] rounded-lg text-xs font-medium text-slate-200 hover:text-white transition"
                    >
                      <Download className="w-3.5 h-3.5 text-emerald-400" /> Download {isTex ? '.TEX' : ''}
                    </a>
                    {isTex && (
                      <a
                        href={`/api/resumes/${r.id}/download?as_pdf=true`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex items-center gap-1 px-2.5 py-1.5 bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 rounded-lg text-xs font-medium text-emerald-300 transition"
                      >
                        <FileText className="w-3.5 h-3.5" /> PDF
                      </a>
                    )}
                    <button
                      onClick={() => deleteResume(r)}
                      className="flex items-center gap-1 px-2.5 py-1.5 bg-[#161B26] border border-[#1E2534] rounded-lg text-xs text-rose-400 hover:bg-rose-500/10"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Delete
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Full Resume Preview Modal */}
      {previewData && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-6">
          <div className="bg-[#0C0F16] border border-[#273145] rounded-xl w-full max-w-5xl max-h-[92vh] flex flex-col overflow-hidden shadow-2xl">
            {/* Modal Header */}
            <div className="px-5 py-3.5 bg-[#11141C] border-b border-[#1E2534] flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 text-[10px] font-mono uppercase rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
                    {previewData.track}
                  </span>
                  <h2 className="text-sm sm:text-base font-bold text-white truncate">{previewData.name}</h2>
                </div>
                <div className="text-[11px] font-mono text-slate-400 truncate mt-0.5">{previewData.filename}</div>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <a
                  href={previewData.download_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  download={previewData.filename}
                  className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg transition"
                >
                  <Download className="w-3.5 h-3.5" /> Download ({previewData.ext.toUpperCase()})
                </a>
                {(!previewData.has_pdf && previewData.can_compile_pdf) && (
                  <a
                    href={previewData.download_pdf_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg transition"
                  >
                    <Download className="w-3.5 h-3.5" /> Download Compiled PDF
                  </a>
                )}
                <button
                  onClick={() => setPreviewData(null)}
                  className="p-1.5 rounded-lg bg-[#161B26] hover:bg-[#1E2534] border border-[#273145] text-slate-300 hover:text-white"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Modal Tabs */}
            <div className="px-5 py-2.5 bg-[#090B10] border-b border-[#1E2534] flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5 text-xs">
                {(previewData.has_pdf || previewData.can_compile_pdf) && (
                  <button
                    onClick={() => switchPreviewTab('pdf')}
                    className={`px-3 py-1.5 rounded-lg font-medium transition ${
                      previewTab === 'pdf'
                        ? 'bg-emerald-600 text-white'
                        : 'bg-[#11141C] text-slate-400 hover:text-white border border-[#1E2534]'
                    }`}
                  >
                    {previewData.has_pdf ? 'PDF Preview' : 'Compiled PDF'}
                  </button>
                )}
                <button
                  onClick={() => switchPreviewTab('visual')}
                  className={`px-3 py-1.5 rounded-lg font-medium transition ${
                    previewTab === 'visual'
                      ? 'bg-blue-600 text-white'
                      : 'bg-[#11141C] text-slate-400 hover:text-white border border-[#1E2534]'
                  }`}
                >
                  Visual Preview
                </button>
                {previewData.raw_latex && (
                  <button
                    onClick={() => switchPreviewTab('latex')}
                    className={`flex items-center gap-1 px-3 py-1.5 rounded-lg font-medium transition ${
                      previewTab === 'latex'
                        ? 'bg-amber-600 text-white'
                        : 'bg-[#11141C] text-slate-400 hover:text-white border border-[#1E2534]'
                    }`}
                  >
                    <FileCode2 className="w-3.5 h-3.5" /> LaTeX (.tex)
                  </button>
                )}
                <button
                  onClick={() => switchPreviewTab('text')}
                  className={`px-3 py-1.5 rounded-lg font-medium transition ${
                    previewTab === 'text'
                      ? 'bg-slate-700 text-white'
                      : 'bg-[#11141C] text-slate-400 hover:text-white border border-[#1E2534]'
                  }`}
                >
                  ATS Extracted Text
                </button>
              </div>

              {previewTab === 'latex' && previewData.raw_latex && (
                <button
                  onClick={copyPreviewLatex}
                  className="flex items-center gap-1 px-2.5 py-1 rounded bg-[#11141C] border border-[#273145] text-xs text-slate-200 hover:border-blue-500/40"
                >
                  {copiedLatex ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5 text-amber-300" />}
                  {copiedLatex ? 'Copied LaTeX' : 'Copy LaTeX'}
                </button>
              )}
              {previewTab === 'pdf' && (
                <a
                  href={previewData.inline_pdf_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 px-2.5 py-1 rounded bg-[#11141C] border border-[#273145] text-xs text-emerald-300 hover:border-emerald-500/40"
                >
                  Open PDF in Browser <ArrowUpRight className="w-3.5 h-3.5" />
                </a>
              )}
            </div>

            {/* Modal Content */}
            <div className="flex-1 overflow-auto bg-[#090B10] p-4 sm:p-6">
              {previewTab === 'visual' && (
                <div
                  className="bg-white rounded-lg shadow-xl p-6 sm:p-8 mx-auto max-w-[800px]"
                  dangerouslySetInnerHTML={{ __html: previewData.preview_html }}
                />
              )}

              {previewTab === 'pdf' && (
                <div className="space-y-4">
                  {pdfLoading ? (
                    <div className="p-12 text-center text-sm text-slate-400 flex items-center justify-center gap-2">
                      <RefreshCw className="w-4 h-4 animate-spin text-emerald-400" />
                      Rendering crisp PDF pages...
                    </div>
                  ) : pdfError ? (
                    <div className="p-6 bg-rose-500/10 border border-rose-500/30 rounded-lg text-xs text-rose-300 space-y-2">
                      <div>Could not render inline PDF preview: {pdfError}</div>
                      <a
                        href={previewData.inline_pdf_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 underline text-white"
                      >
                        Open PDF in Browser <ArrowUpRight className="w-3.5 h-3.5" />
                      </a>
                    </div>
                  ) : (
                    pdfPages.map((pgUrl, idx) => (
                      <div key={pgUrl} className="space-y-1.5">
                        <div className="text-center text-[11px] font-mono text-slate-500">
                          Page {idx + 1} of {pdfPages.length}
                        </div>
                        <img
                          src={pgUrl}
                          alt={`${previewData.name} — Page ${idx + 1}`}
                          className="w-full max-w-[820px] mx-auto rounded-lg shadow-2xl border border-[#273145] bg-white"
                        />
                      </div>
                    ))
                  )}
                </div>
              )}

              {previewTab === 'latex' && (
                <pre className="p-4 bg-[#11141C] border border-[#1E2534] rounded-lg text-xs font-mono text-emerald-200 overflow-auto whitespace-pre-wrap leading-relaxed">
                  {previewData.raw_latex}
                </pre>
              )}

              {previewTab === 'text' && (
                <pre className="p-4 bg-[#11141C] border border-[#1E2534] rounded-lg text-xs font-mono text-slate-300 overflow-auto whitespace-pre-wrap leading-relaxed">
                  {previewData.extracted_text}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
