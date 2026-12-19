import React, { useEffect, useState, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { BookOpenCheck, Send, Upload, FileText, ShieldCheck } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function KnowledgeSearch() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [searchParams] = useSearchParams();

  const [docs, setDocs] = useState([]);
  const [query, setQuery] = useState(searchParams.get('q') || '');
  const [messages, setMessages] = useState([]);
  const [searching, setSearching] = useState(false);

  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadForm, setUploadForm] = useState({ title: '', category: 'SOP', allowed_roles: 'Admin,Doctor,Nurse,Pharmacist,Lab Staff,Receptionist,Hospital Manager', file: null });
  const [uploading, setUploading] = useState(false);

  const canUpload = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadDocs = useCallback(async () => {
    try {
      const { data } = await api.get('/knowledge/documents');
      setDocs(data);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  const runSearch = async (text) => {
    const q = (text ?? query).trim();
    if (!q) return;
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setQuery('');
    setSearching(true);
    try {
      const { data } = await api.post('/knowledge/search', { query: q, top_k: 4 });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: data.answer,
          sources: data.sources || [],
          ai_mode: data.ai_mode,
        },
      ]);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Knowledge search failed.', 'error');
    } finally {
      setSearching(false);
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!uploadForm.file) {
      addToast('Please select a PDF file.', 'warning');
      return;
    }
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append('title', uploadForm.title);
      fd.append('category', uploadForm.category);
      fd.append('allowed_roles', uploadForm.allowed_roles);
      fd.append('file', uploadForm.file);
      const { data } = await api.post('/knowledge/documents/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      addToast(`Uploaded & indexed ${data.chunks_indexed} chunks.`, 'success');
      setUploadOpen(false);
      loadDocs();
    } catch (err) {
      addToast(err.response?.data?.detail || 'PDF upload failed.', 'error');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Hospital Knowledge Search (RAG)</h1>
          <p className="text-sm text-slate-500">
            Role-restricted semantic search over approved hospital SOP PDFs using PyPDF, Sentence Transformers & pgvector.
          </p>
        </div>
        {canUpload && (
          <Button variant="primary" icon={Upload} onClick={() => setUploadOpen(true)}>
            Upload Approved PDF
          </Button>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3 h-fit">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
              <FileText className="w-4 h-4 text-teal-600" /> Authorized SOPs ({docs.length})
            </h3>
            <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700 font-semibold">
              <ShieldCheck className="w-3.5 h-3.5" /> Role Filtered
            </span>
          </div>
          <div className="space-y-2">
            {docs.map((d) => (
              <div key={d.id} className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1">
                <p className="font-bold text-navy-950">{d.title}</p>
                <div className="flex items-center justify-between text-slate-500">
                  <span>{d.category}</span>
                  <span>{d.total_pages} page(s) • {d.chunk_count} chunks</span>
                </div>
                <p className="text-[11px] text-slate-400 truncate">{d.filename}</p>
              </div>
            ))}
          </div>
          <div className="pt-3 border-t border-slate-100">
            <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-2">Suggested Queries</p>
            <div className="flex flex-col gap-2">
              {[
                'What is the emergency bed overflow protocol?',
                'What are the pharmacy near-expiry and FEFO rules?',
                'Can AI independently assign clinical triage priority?',
              ].map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => runSearch(q)}
                  className="text-left text-xs font-medium text-teal-800 bg-teal-50/70 hover:bg-teal-100 px-3 py-2 rounded-xl border border-teal-200 transition-colors"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 shadow-xs flex flex-col min-h-[520px]">
          <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between rounded-t-2xl">
            <div className="flex items-center gap-2">
              <BookOpenCheck className="w-5 h-5 text-teal-600" />
              <span className="text-sm font-bold text-navy-950">Policy & SOP Assistant</span>
            </div>
            <span className="text-xs font-semibold text-slate-500">Role: {user?.role}</span>
          </div>

          <div className="flex-1 p-5 space-y-4 overflow-y-auto max-h-[520px]">
            {messages.length === 0 ? (
              <div className="text-center py-16 text-slate-400 text-sm">
                Ask a question about hospital SOPs, emergency bed escalation, or pharmacy policies.
              </div>
            ) : (
              messages.map((m, idx) => (
                <div key={idx} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div
                    className={`max-w-[85%] rounded-2xl p-4 text-sm ${
                      m.role === 'user'
                        ? 'bg-navy-900 text-white'
                        : 'bg-slate-50 border border-slate-200 text-slate-800 space-y-3'
                    }`}
                  >
                    {m.ai_mode && (
                      <div className="flex items-center gap-2">
                        <StatusBadge status={m.ai_mode} label={m.ai_mode === 'ollama' ? 'Ollama RAG' : 'Simulated RAG'} />
                      </div>
                    )}
                    <p className="whitespace-pre-wrap text-xs sm:text-sm leading-relaxed">{m.text}</p>
                    {m.sources && m.sources.length > 0 && (
                      <div className="pt-2 border-t border-slate-200 space-y-1.5">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                          Source Document References
                        </p>
                        {m.sources.map((s, si) => (
                          <div key={si} className="bg-white p-2.5 rounded-xl border border-slate-200 text-xs">
                            <div className="flex items-center justify-between font-bold text-navy-900">
                              <span>{s.document_title} (Page {s.page_number})</span>
                              <span className="text-teal-700">Score: {s.score}</span>
                            </div>
                            <p className="text-slate-600 mt-1 text-[11px]">{s.excerpt}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
            {searching && <p className="text-xs text-slate-400">Retrieving authorized SOP sections...</p>}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              runSearch();
            }}
            className="p-4 border-t border-slate-200 flex items-center gap-2.5"
          >
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about hospital SOPs or clinical operation policies..."
              className="flex-1 px-4 py-2.5 text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <Button type="submit" variant="teal" icon={Send} loading={searching} disabled={!query.trim()}>
              Ask
            </Button>
          </form>
        </div>
      </div>

      <Modal isOpen={uploadOpen} onClose={() => setUploadOpen(false)} title="Upload Approved Hospital PDF" size="md">
        <form onSubmit={handleUpload} className="space-y-4">
          <InputField label="Document Title" required value={uploadForm.title} onChange={(e) => setUploadForm({ ...uploadForm, title: e.target.value })} />
          <SelectField
            label="Category"
            value={uploadForm.category}
            onChange={(e) => setUploadForm({ ...uploadForm, category: e.target.value })}
            options={[
              { value: 'SOP', label: 'Standard Operating Procedure (SOP)' },
              { value: 'Emergency Protocol', label: 'Emergency Protocol' },
              { value: 'Pharmacy Policy', label: 'Pharmacy Policy' },
              { value: 'Nursing Guide', label: 'Nursing Guide' },
            ]}
          />
          <InputField
            label="Allowed Roles (comma-separated)"
            value={uploadForm.allowed_roles}
            onChange={(e) => setUploadForm({ ...uploadForm, allowed_roles: e.target.value })}
          />
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">PDF File *</label>
            <input
              type="file"
              accept=".pdf"
              required
              onChange={(e) => setUploadForm({ ...uploadForm, file: e.target.files?.[0] || null })}
              className="w-full text-sm text-slate-600"
            />
          </div>
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setUploadOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm" loading={uploading}>Upload & Index</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
