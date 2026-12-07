import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  FileCheck2,
  FileCode2,
  FileText,
  Layers,
  RefreshCw,
  Save,
  Sparkles,
  Upload,
  Wand2,
} from 'lucide-react';
import { apiFetch } from '../api';
import { AtsOptimizationResult, ResumeItem } from '../types';

interface Props {
  initialJd?: string;
  initialTrack?: string;
  onResumesUpdated?: () => void;
}

const STUDIO_TRACKS = [
  'Finance',
  'Quant',
  'Consulting',
  'Product',
  'Tech',
  'AI & Business',
  'Foreign Remote & AI',
];

const DIMENSION_LABELS: Record<string, { label: string; max: number }> = {
  layout_structure: { label: 'ATS Single-Column & Parser Safety', max: 15 },
  contact_header: { label: 'Contact Header & Links', max: 10 },
  section_taxonomy: { label: 'Standard ATS Section Taxonomy', max: 15 },
  date_parseability: { label: 'Chronology & Date Parseability', max: 10 },
  jd_keyword_alignment: { label: 'Cross-JD Keyword Alignment', max: 20 },
  action_verbs_bullets: { label: 'Action Verbs & Bullet Clarity', max: 12 },
  quantified_metrics: { label: 'Quantified Impact Metrics', max: 10 },
  readability_density: { label: '1-Page Visual Density', max: 8 },
};

export const AtsResumeStudioView: React.FC<Props> = ({
  initialJd = '',
  initialTrack = 'Finance',
  onResumesUpdated,
}) => {
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [selectedResumeId, setSelectedResumeId] = useState<number | ''>('');
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [track, setTrack] = useState(initialTrack || 'Finance');
  const [customJd, setCustomJd] = useState(initialJd || '');
  const [maxIterations, setMaxIterations] = useState(5);

  const [email, setEmail] = useState('vaibhavbunke@iitb.ac.in');
  const [location, setLocation] = useState('Mumbai, India');
  const [phone, setPhone] = useState('');
  const [github, setGithub] = useState('https://github.com/VaibhavBunke777');
  const [linkedin, setLinkedin] = useState('');

  const [jdBench, setJdBench] = useState<{
    sample_size: number;
    top_keywords: { keyword: string; count: number; pct: number }[];
  } | null>(null);

  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [compilingLatex, setCompilingLatex] = useState(false);
  const [copiedLatex, setCopiedLatex] = useState(false);
  const [result, setResult] = useState<AtsOptimizationResult | null>(null);
  const [editableLatex, setEditableLatex] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [expandedIter, setExpandedIter] = useState<Record<number, boolean>>({ 1: true, 2: true });
  const [viewTab, setViewTab] = useState<'latex' | 'pdf' | 'preview'>('latex');

  useEffect(() => {
    if (initialJd) setCustomJd(initialJd);
    if (initialTrack) setTrack(initialTrack);
  }, [initialJd, initialTrack]);

  useEffect(() => {
    apiFetch<{ items: ResumeItem[] }>('/api/resumes')
      .then((res) => {
        setResumes(res.items);
        if (res.items.length > 0 && selectedResumeId === '') {
          setSelectedResumeId(res.items[0].id);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const params = new URLSearchParams({ track });
    if (customJd.trim()) params.set('custom_jd', customJd.trim());
    apiFetch<{ sample_size: number; top_keywords: { keyword: string; count: number; pct: number }[] }>(
      `/api/ats-studio/jd-benchmarks?${params.toString()}`
    )
      .then(setJdBench)
      .catch(() => {});
  }, [track]);

  const handleRunOptimization = async () => {
    if (!uploadedFile && !selectedResumeId) {
      setErrorMsg('Upload a resume (.pdf, .docx, .tex, .txt) or pick one from My Resumes first.');
      return;
    }
    setRunning(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const fd = new FormData();
      if (uploadedFile) {
        fd.append('file', uploadedFile);
      } else if (selectedResumeId) {
        fd.append('resume_id', String(selectedResumeId));
      }
      fd.append('track', track);
      fd.append('custom_jd', customJd);
      fd.append('target_score', '95');
      fd.append('max_iterations', String(maxIterations));
      fd.append('email', email);
      fd.append('phone', phone);
      fd.append('location', location);
      fd.append('linkedin', linkedin);
      fd.append('github', github);

      const res = await apiFetch<AtsOptimizationResult>('/api/ats-studio/optimize', {
        method: 'POST',
        body: fd,
      });
      setResult(res);
      setEditableLatex(res.latex_source || '');
      const nextExp: Record<number, boolean> = {};
      res.iterations.forEach((it) => {
        nextExp[it.iteration] = true;
      });
      setExpandedIter(nextExp);
      setStatusMsg(
        `Completed ${res.iterations.length} iterative refinement passes: ATS score improved from ${res.baseline.total_score}/100 to ${res.final.total_score}/100!`
      );
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Optimization failed');
    } finally {
      setRunning(false);
    }
  };

  const handleSaveToLibrary = async () => {
    if (!result) return;
    setSaving(true);
    setErrorMsg('');
    try {
      const res = await apiFetch<{ ok: boolean; resume: ResumeItem; rescored_jobs: number }>(
        `/api/ats-studio/save-to-library/${result.run_id}`,
        { method: 'POST' }
      );
      setStatusMsg(
        `Saved "${res.resume.name}" to My Resumes and re-scored ${res.rescored_jobs.toLocaleString()} live jobs!`
      );
      onResumesUpdated?.();
      const updated = await apiFetch<{ items: ResumeItem[] }>('/api/resumes');
      setResumes(updated.items);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to save to My Resumes');
    } finally {
      setSaving(false);
    }
  };

  const handleCopyLatex = async () => {
    if (!editableLatex) return;
    await navigator.clipboard.writeText(editableLatex);
    setCopiedLatex(true);
    setTimeout(() => setCopiedLatex(false), 1800);
  };

  const handleCompileLatex = async () => {
    if (!result || !editableLatex.trim()) return;
    setCompilingLatex(true);
    setErrorMsg('');
    try {
      const comp = await apiFetch<{
        ok: boolean;
        latex_filename: string;
        saved_latex_path: string;
        latex_source: string;
        one_page_verified?: boolean;
        pdf_available: boolean;
        pdf_pages: number;
        pdf_parse_verified: boolean;
        pdf_compile_log?: string;
        pdf_page_urls?: string[];
        download_urls: { pdf: string | null; docx: string; tex: string };
      }>('/api/ats-studio/compile-latex', {
        method: 'POST',
        body: JSON.stringify({ run_id: result.run_id, latex_source: editableLatex }),
      });
      setResult((prev) =>
        prev
          ? {
              ...prev,
              latex_filename: comp.latex_filename,
              saved_latex_path: comp.saved_latex_path,
              latex_source: comp.latex_source,
              one_page_verified: comp.one_page_verified,
              pdf_available: comp.pdf_available,
              pdf_pages: comp.pdf_pages,
              pdf_parse_verified: comp.pdf_parse_verified,
              pdf_compile_log: comp.pdf_compile_log,
              pdf_page_urls: comp.pdf_page_urls,
              download_urls: comp.download_urls,
            }
          : prev
      );
      setStatusMsg(
        comp.pdf_available
          ? `Saved ${comp.latex_filename} and compiled ${comp.pdf_pages}-page ATS PDF successfully!`
          : 'Updated LaTeX (.tex) saved, but pdflatex reported an error — check LaTeX syntax.'
      );
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'LaTeX compile failed');
    } finally {
      setCompilingLatex(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Studio Header & Controls */}
      <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-6 space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-widest text-emerald-400 mb-1">
              <Wand2 className="w-3.5 h-3.5" /> Cross-JD Iterative ATS Resume Optimizer (95+ Target)
            </div>
            <h1 className="text-xl font-bold text-white">ATS Resume Studio — Iterative Refinement &amp; Layout Engine</h1>
            <p className="text-xs text-slate-400 mt-1 max-w-3xl">
              <strong className="text-emerald-300">Priority #1: Strict 1-Page Fit</strong> •{' '}
              <strong className="text-blue-300">Priority #2: 95+ ATS Score</strong>. Benchmarks keywords across{' '}
              <span className="text-emerald-300 font-semibold">{jdBench?.sample_size ?? '80'} live JDs</span>, strips
              ATS parser hazards (tables, minipages, logos, DOB), and automatically converges layout + lowest-value
              overflow onto a verified 1-page LaTeX PDF.
            </p>
          </div>
          <button
            onClick={handleRunOptimization}
            disabled={running}
            className="flex items-center justify-center gap-2 px-5 py-2.5 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-bold rounded-lg shadow transition shrink-0"
          >
            {running ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            {running ? 'Running Iterative Passes...' : 'Optimize to 95+ ATS (Iterative)'}
          </button>
        </div>

        {/* Row 1: Source Resume + Track + Iterations */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 bg-[#090B10] border border-[#1E2534] rounded-xl p-4">
          <div className="lg:col-span-4 space-y-1.5">
            <label className="block text-[11px] font-mono text-slate-400">1A. Upload Resume File (.pdf / .docx / .tex)</label>
            <label className="flex items-center justify-between gap-2 px-3 py-2 bg-[#11141C] hover:bg-[#161B26] border border-dashed border-[#2C374E] rounded-lg cursor-pointer text-xs text-slate-200 transition">
              <span className="flex items-center gap-2 truncate">
                <Upload className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                <span className="truncate">{uploadedFile ? uploadedFile.name : 'Choose file to upload...'}</span>
              </span>
              {uploadedFile && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    setUploadedFile(null);
                  }}
                  className="text-[10px] text-rose-400 hover:underline shrink-0"
                >
                  Clear
                </button>
              )}
              <input
                type="file"
                accept=".pdf,.docx,.tex,.txt"
                onChange={(e) => {
                  const f = e.target.files?.[0] || null;
                  setUploadedFile(f);
                  e.target.value = '';
                }}
                className="hidden"
              />
            </label>
          </div>

          <div className="lg:col-span-4 space-y-1.5">
            <label className="block text-[11px] font-mono text-slate-400">1B. Or Pick From My Resumes</label>
            <select
              value={selectedResumeId}
              onChange={(e) => {
                setSelectedResumeId(e.target.value ? Number(e.target.value) : '');
                setUploadedFile(null);
              }}
              className="w-full bg-[#11141C] border border-[#1E2534] rounded-lg px-3 py-2 text-xs text-white"
            >
              <option value="">-- Select from saved library --</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>
                  [{r.track}] {r.name} ({r.filename})
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2 space-y-1.5">
            <label className="block text-[11px] font-mono text-slate-400">2. Target Track (Cross-JD)</label>
            <select
              value={track}
              onChange={(e) => setTrack(e.target.value)}
              className="w-full bg-[#11141C] border border-[#1E2534] rounded-lg px-3 py-2 text-xs text-white"
            >
              {STUDIO_TRACKS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2 space-y-1.5">
            <label className="block text-[11px] font-mono text-slate-400">3. Refinement Passes</label>
            <select
              value={maxIterations}
              onChange={(e) => setMaxIterations(Number(e.target.value))}
              className="w-full bg-[#11141C] border border-[#1E2534] rounded-lg px-3 py-2 text-xs text-white"
            >
              <option value={3}>3 Passes (Fast)</option>
              <option value={4}>4 Passes</option>
              <option value={5}>5 Passes (95+ Full)</option>
            </select>
          </div>
        </div>

        {/* Row 2: Clean Header Contacts + Optional Specific JD */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
          <div className="lg:col-span-6 bg-[#090B10] border border-[#1E2534] rounded-xl p-4 space-y-2.5">
            <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
              Clean ATS Single-Column Contact Header
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <input
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Email (e.g. vaibhavbunke@iitb.ac.in)"
                className="bg-[#11141C] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
              />
              <input
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="Location (e.g. Mumbai, India)"
                className="bg-[#11141C] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
              />
              <input
                value={github}
                onChange={(e) => setGithub(e.target.value)}
                placeholder="GitHub URL"
                className="bg-[#11141C] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
              />
              <input
                value={linkedin}
                onChange={(e) => setLinkedin(e.target.value)}
                placeholder="LinkedIn URL (optional)"
                className="bg-[#11141C] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
              />
              <input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="Phone (optional)"
                className="sm:col-span-2 bg-[#11141C] border border-[#1E2534] rounded px-2.5 py-1.5 text-xs text-white"
              />
            </div>
          </div>

          <div className="lg:col-span-6 bg-[#090B10] border border-[#1E2534] rounded-xl p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
                Optional Target JD (Combined with {jdBench?.sample_size ?? 80} Live Portal JDs)
              </span>
              {customJd && (
                <button onClick={() => setCustomJd('')} className="text-[11px] text-slate-400 hover:text-white">
                  Clear JD
                </button>
              )}
            </div>
            <textarea
              rows={4}
              value={customJd}
              onChange={(e) => setCustomJd(e.target.value)}
              placeholder="Paste a specific Job Description here (or leave blank to optimize against all top JDs in the selected track)..."
              className="w-full bg-[#11141C] border border-[#1E2534] rounded-lg p-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>
        </div>

        {/* Live Cross-JD Keyword Preview Strip */}
        {jdBench && jdBench.top_keywords.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="text-[10px] font-mono uppercase text-slate-500 mr-1">
              Top {track} ATS Signals ({jdBench.sample_size} JDs):
            </span>
            {jdBench.top_keywords.slice(0, 14).map((k) => (
              <span
                key={k.keyword}
                className="px-2 py-0.5 rounded bg-[#090B10] border border-[#1E2534] text-slate-300 font-mono"
              >
                {k.keyword} <span className="text-slate-500">{k.pct}%</span>
              </span>
            ))}
          </div>
        )}

        {errorMsg && (
          <div className="bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs font-mono px-4 py-2.5 rounded-lg">
            {errorMsg}
          </div>
        )}
        {statusMsg && (
          <div className="bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-mono px-4 py-2.5 rounded-lg">
            {statusMsg}
          </div>
        )}
      </div>

      {/* Optimization Output Workspace */}
      {result && (
        <>
          {/* Score Progression Trajectory + Export Actions */}
          <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-5 flex flex-col xl:flex-row xl:items-center justify-between gap-4">
            <div className="space-y-2">
              <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
                Iterative ATS Score Trajectory
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="px-3 py-1.5 rounded-lg bg-[#090B10] border border-amber-500/30 text-amber-300 font-mono text-xs">
                  Baseline: <strong>{result.baseline.total_score}/100</strong>
                </div>
                {result.iterations.map((it) => (
                  <React.Fragment key={it.iteration}>
                    <ArrowRight className="w-3.5 h-3.5 text-slate-600" />
                    <div
                      className={`px-3 py-1.5 rounded-lg border font-mono text-xs ${
                        it.score_after >= 95
                          ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                          : 'bg-blue-500/15 border-blue-500/35 text-blue-300'
                      }`}
                    >
                      Pass {it.iteration}: <strong>{it.score_after}/100</strong>
                    </div>
                  </React.Fragment>
                ))}
                <span className="ml-2 text-xs text-slate-400 font-mono">
                  • {result.final.word_count} words •{' '}
                  {result.pdf_pages === 1 ? (
                    <span className="text-emerald-400 font-semibold">1-Page Verified ✓ ({result.density_used || 'normal'})</span>
                  ) : result.pdf_available ? (
                    <span className="text-rose-400 font-semibold">{result.pdf_pages} Pages (Trim LaTeX)</span>
                  ) : (
                    'LaTeX Ready'
                  )}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <a
                href={result.download_urls.tex}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold transition"
              >
                <FileCode2 className="w-3.5 h-3.5" /> Download .TEX (LaTeX)
              </a>
              {result.download_urls.pdf && (
                <a
                  href={result.download_urls.pdf}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition"
                >
                  <Download className="w-3.5 h-3.5" /> Download Compiled PDF
                </a>
              )}
              <a
                href={result.download_urls.docx}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#161B26] hover:bg-[#1E2534] border border-[#273145] text-slate-200 text-xs font-medium transition"
              >
                <FileText className="w-3.5 h-3.5 text-cyan-400" /> Download DOCX
              </a>
              <button
                onClick={handleSaveToLibrary}
                disabled={saving}
                className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-xs font-semibold transition"
              >
                <Save className="w-3.5 h-3.5" />
                {saving ? 'Saving .TEX...' : 'Save .TEX to My Resumes'}
              </button>
            </div>
          </div>

          {/* Two-Column Split: Left Iterations & Audit | Right Visual Resume Look Preview */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
            {/* Left 5 cols: Iteration Log + 8-Dimension Rubric + Keywords */}
            <div className="xl:col-span-5 space-y-4">
              {/* 8-Dimension Breakdown */}
              <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <h2 className="text-xs font-mono uppercase tracking-wider text-slate-300 font-semibold flex items-center gap-1.5">
                    <FileCheck2 className="w-4 h-4 text-emerald-400" /> 8-Dimension ATS Scorecard
                  </h2>
                  <span className="text-sm font-mono font-bold text-emerald-400">{result.final.total_score}/100</span>
                </div>
                {Object.entries(DIMENSION_LABELS).map(([key, meta]) => {
                  const val = result.final.dimensions[key] ?? 0;
                  const pct = Math.min(100, Math.round((val / meta.max) * 100));
                  return (
                    <div key={key} className="space-y-1">
                      <div className="flex justify-between text-[11px]">
                        <span className="text-slate-300">{meta.label}</span>
                        <span className="font-mono text-white">
                          {val}/{meta.max}
                        </span>
                      </div>
                      <div className="h-1.5 bg-[#090B10] rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full ${pct >= 90 ? 'bg-emerald-500' : 'bg-blue-500'}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Step-by-Step Iterative Changes */}
              <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 space-y-2.5">
                <h2 className="text-xs font-mono uppercase tracking-wider text-slate-300 font-semibold flex items-center gap-1.5">
                  <Layers className="w-4 h-4 text-blue-400" /> Repetitive Refinement Passes
                </h2>
                <div className="space-y-2">
                  {result.iterations.map((it) => {
                    const isOpen = Boolean(expandedIter[it.iteration]);
                    return (
                      <div key={it.iteration} className="bg-[#090B10] border border-[#1E2534] rounded-lg overflow-hidden">
                        <button
                          onClick={() =>
                            setExpandedIter((prev) => ({ ...prev, [it.iteration]: !prev[it.iteration] }))
                          }
                          className="w-full px-3 py-2 flex items-center justify-between text-left hover:bg-[#141925]"
                        >
                          <div className="flex items-center gap-2 text-xs font-medium text-white">
                            {isOpen ? (
                              <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                            ) : (
                              <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                            )}
                            <span>
                              Pass {it.iteration}: {it.title}
                            </span>
                          </div>
                          <span className="text-[11px] font-mono text-emerald-400 shrink-0">
                            {it.score_before} → {it.score_after}
                          </span>
                        </button>
                        {isOpen && (
                          <div className="px-3 pb-2.5 pt-1 border-t border-[#1E2534]/70 space-y-1 text-[11px] text-slate-300">
                            {it.changes.map((c, idx) => (
                              <div key={idx} className="flex items-start gap-1.5">
                                <CheckCircle2 className="w-3 h-3 text-emerald-400 shrink-0 mt-0.5" />
                                <span>{c}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Matched vs Unverified JD Gaps (Zero Fabrication Guard) */}
              <div className="bg-[#11141C] border border-[#1E2534] rounded-xl p-4 space-y-3">
                <div>
                  <h3 className="text-xs font-mono uppercase tracking-wider text-emerald-400 font-semibold mb-1.5">
                    Verified Matched JD Keywords ({result.final.matched_jd_keywords.length})
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    {result.final.matched_jd_keywords.map((kw) => (
                      <span
                        key={kw}
                        className="px-2 py-0.5 text-[11px] rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                      >
                        ✓ {kw}
                      </span>
                    ))}
                  </div>
                </div>

                {result.final.unverified_jd_gaps.length > 0 && (
                  <div className="pt-2 border-t border-[#1E2534]">
                    <h3 className="text-xs font-mono uppercase tracking-wider text-amber-400 font-semibold flex items-center gap-1.5 mb-1">
                      <AlertTriangle className="w-3.5 h-3.5" /> Unverified JD Gaps (Not Auto-Inserted)
                    </h3>
                    <p className="text-[11px] text-slate-400 mb-1.5">
                      Appeared in portal JDs but not confirmed in your resume/profile — add only if you genuinely know them:
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {result.final.unverified_jd_gaps.map((kw) => (
                        <span
                          key={kw}
                          className="px-2 py-0.5 text-[11px] rounded bg-amber-500/10 text-amber-300 border border-amber-500/30"
                        >
                          {kw}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Right 7 cols: LaTeX (.tex) Primary Output & Visual Look Preview */}
            <div className="xl:col-span-7 bg-[#11141C] border border-[#1E2534] rounded-xl overflow-hidden flex flex-col">
              <div className="px-4 py-3 border-b border-[#1E2534] flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <span className="text-xs font-semibold text-white">
                    ATS LaTeX Resume (.tex) &amp; Visual Preview
                  </span>
                  {result.latex_filename && (
                    <div className="text-[10px] font-mono text-emerald-400 truncate">
                      Saved inside space: data/latex_resumes/{result.latex_filename}
                    </div>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {viewTab === 'latex' && (
                    <>
                      <button
                        onClick={handleCopyLatex}
                        className="flex items-center gap-1 px-2.5 py-1 rounded bg-[#090B10] border border-[#273145] hover:border-blue-500/40 text-xs text-slate-200"
                      >
                        {copiedLatex ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3 text-amber-300" />}
                        {copiedLatex ? 'Copied' : 'Copy LaTeX'}
                      </button>
                      <button
                        onClick={handleCompileLatex}
                        disabled={compilingLatex}
                        className="flex items-center gap-1 px-2.5 py-1 rounded bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-xs font-semibold text-white"
                      >
                        <RefreshCw className={`w-3 h-3 ${compilingLatex ? 'animate-spin' : ''}`} />
                        {compilingLatex ? 'Compiling...' : 'Compile LaTeX → PDF'}
                      </button>
                    </>
                  )}
                  <div className="flex bg-[#090B10] border border-[#1E2534] rounded-lg p-0.5 text-xs">
                    <button
                      onClick={() => setViewTab('latex')}
                      className={`px-2.5 py-1 rounded ${
                        viewTab === 'latex' ? 'bg-emerald-600 text-white font-medium' : 'text-slate-400'
                      }`}
                    >
                      LaTeX (.tex)
                    </button>
                    {result.pdf_page_urls && result.pdf_page_urls.length > 0 && (
                      <button
                        onClick={() => setViewTab('pdf')}
                        className={`px-2.5 py-1 rounded ${
                          viewTab === 'pdf' ? 'bg-blue-600 text-white font-medium' : 'text-slate-400'
                        }`}
                      >
                        Compiled 1-Page PDF
                      </button>
                    )}
                    <button
                      onClick={() => setViewTab('preview')}
                      className={`px-2.5 py-1 rounded ${
                        viewTab === 'preview' ? 'bg-indigo-600 text-white font-medium' : 'text-slate-400'
                      }`}
                    >
                      Visual Look
                    </button>
                  </div>
                </div>
              </div>

              {viewTab === 'latex' ? (
                <textarea
                  value={editableLatex}
                  onChange={(e) => setEditableLatex(e.target.value)}
                  spellCheck={false}
                  className="w-full h-[780px] p-4 bg-[#090B10] text-xs font-mono text-emerald-200 focus:outline-none resize-y leading-relaxed"
                />
              ) : viewTab === 'pdf' && result.pdf_page_urls && result.pdf_page_urls.length > 0 ? (
                <div className="p-4 sm:p-6 bg-[#090B10] overflow-y-auto max-h-[880px] space-y-3">
                  {result.pdf_page_urls.map((pgUrl, idx) => (
                    <div key={pgUrl} className="space-y-1">
                      <div className="text-center text-[11px] font-mono text-slate-500">
                        Compiled PDF — Page {idx + 1} of {result.pdf_page_urls?.length}
                      </div>
                      <img
                        src={pgUrl}
                        alt={`Compiled Resume Page ${idx + 1}`}
                        className="w-full max-w-[780px] mx-auto rounded-lg shadow-2xl border border-[#273145] bg-white"
                      />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-4 sm:p-6 bg-[#090B10] overflow-y-auto max-h-[880px]">
                  <div
                    className="bg-white rounded shadow-xl p-6 sm:p-8 mx-auto max-w-[780px]"
                    dangerouslySetInnerHTML={{ __html: result.preview_html }}
                  />
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
