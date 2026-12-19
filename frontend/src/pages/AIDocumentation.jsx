import React, { useEffect, useState, useCallback } from 'react';
import { FileText, Sparkles, CheckCircle2, XCircle, Edit3, ShieldAlert } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

export default function AIDocumentation() {
  const { addToast } = useToast();
  const [docs, setDocs] = useState([]);
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);

  const [genForm, setGenForm] = useState({ doc_type: 'patient_summary', patient_id: '', custom_focus: '' });
  const [editDoc, setEditDoc] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [dRes, pRes] = await Promise.all([
        api.get('/ai-docs'),
        api.get('/patients').catch(() => ({ data: [] })),
      ]);
      setDocs(dRes.data);
      setPatients(pRes.data);
      if (pRes.data.length && !genForm.patient_id) {
        setGenForm((f) => ({ ...f, patient_id: pRes.data[0].id }));
      }
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load AI documents.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleGenerate = async (e) => {
    e.preventDefault();
    setGenerating(true);
    try {
      const { data } = await api.post('/ai-docs/generate', {
        doc_type: genForm.doc_type,
        patient_id: genForm.doc_type === 'operational_summary' ? null : Number(genForm.patient_id),
        custom_focus: genForm.custom_focus || null,
      });
      addToast(`Draft generated (${data.ai_mode} mode). Review required before approval.`, 'success');
      setGenForm((f) => ({ ...f, custom_focus: '' }));
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Draft generation failed.', 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    try {
      await api.put(`/ai-docs/${editDoc.id}`, { title: editDoc.title, content: editDoc.content });
      addToast('Draft updated.', 'success');
      setEditDoc(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to save edit.', 'error');
    }
  };

  const handleReview = async (id, approval_status) => {
    try {
      await api.post(`/ai-docs/${id}/review`, { approval_status });
      addToast(`Document marked ${approval_status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Review failed.', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950">AI Documentation Assistant</h1>
        <p className="text-sm text-slate-500">
          Generate draft patient summaries, shift handover notes, and operational summaries strictly from verified records.
        </p>
      </div>

      <div className="p-4 rounded-2xl bg-teal-50 border border-teal-200 flex items-center gap-3 text-xs text-teal-900">
        <ShieldAlert className="w-5 h-5 text-teal-700 shrink-0" />
        <span>
          <strong>Factuality Guardrail:</strong> Drafts use only authorized database records and require explicit staff review & approval. No unverified clinical facts are generated.
        </span>
      </div>

      <form onSubmit={handleGenerate} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-teal-600" /> Generate New Draft Document
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <SelectField
            label="Document Type"
            value={genForm.doc_type}
            onChange={(e) => setGenForm({ ...genForm, doc_type: e.target.value })}
            options={[
              { value: 'patient_summary', label: 'Patient Summary Draft' },
              { value: 'handover_note', label: 'Shift Handover Note' },
              { value: 'operational_summary', label: 'Operational Summary' },
            ]}
          />
          {genForm.doc_type !== 'operational_summary' && (
            <SelectField
              label="Authorized Patient"
              value={genForm.patient_id}
              onChange={(e) => setGenForm({ ...genForm, patient_id: e.target.value })}
              options={patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` }))}
            />
          )}
          <InputField
            label="Staff Focus Note (Optional)"
            value={genForm.custom_focus}
            onChange={(e) => setGenForm({ ...genForm, custom_focus: e.target.value })}
            placeholder="e.g. Night shift vitals handover"
          />
        </div>
        <div className="flex justify-end">
          <Button type="submit" variant="primary" icon={Sparkles} loading={generating}>
            Generate Draft
          </Button>
        </div>
      </form>

      <div className="space-y-4">
        {loading ? (
          <p className="text-sm text-slate-500 text-center py-8">Loading drafts...</p>
        ) : docs.length === 0 ? (
          <p className="text-sm text-slate-500 text-center py-8">No AI documents generated yet.</p>
        ) : (
          docs.map((doc) => (
            <div key={doc.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <FileText className="w-4 h-4 text-navy-800" />
                    <h4 className="text-base font-bold text-navy-950">{doc.title}</h4>
                    <StatusBadge status={doc.approval_status} />
                    <StatusBadge status={doc.ai_mode} label={doc.ai_mode === 'ollama' ? 'Ollama Live' : 'Simulated AI'} />
                  </div>
                  <p className="text-xs text-slate-400 mt-1">
                    {doc.doc_type.replace('_', ' ')} • {doc.created_at ? new Date(doc.created_at).toLocaleString() : ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="xs" icon={Edit3} onClick={() => setEditDoc({ ...doc })}>
                    Edit Draft
                  </Button>
                  {doc.approval_status === 'draft' && (
                    <>
                      <Button variant="success" size="xs" icon={CheckCircle2} onClick={() => handleReview(doc.id, 'approved')}>
                        Approve
                      </Button>
                      <Button variant="softDanger" size="xs" icon={XCircle} onClick={() => handleReview(doc.id, 'rejected')}>
                        Reject
                      </Button>
                    </>
                  )}
                </div>
              </div>
              <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-xl p-4 leading-relaxed">
                {doc.content}
              </pre>
            </div>
          ))
        )}
      </div>

      <Modal isOpen={Boolean(editDoc)} onClose={() => setEditDoc(null)} title="Edit AI Draft Document" size="lg">
        {editDoc && (
          <form onSubmit={handleSaveEdit} className="space-y-4">
            <InputField label="Title" value={editDoc.title} onChange={(e) => setEditDoc({ ...editDoc, title: e.target.value })} />
            <TextareaField
              label="Document Content"
              rows={10}
              value={editDoc.content}
              onChange={(e) => setEditDoc({ ...editDoc, content: e.target.value })}
            />
            <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
              <Button variant="outline" size="sm" onClick={() => setEditDoc(null)}>Cancel</Button>
              <Button type="submit" variant="primary" size="sm">Save Changes</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
