import React, { useEffect, useState, useCallback } from 'react';
import { ClipboardCheck, AlertTriangle, Edit3, FileText, Upload, Download } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function PatientIntake() {
  const { addToast } = useToast();
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editRow, setEditRow] = useState(null);
  const [docModalRow, setDocModalRow] = useState(null);
  const [docs, setDocs] = useState([]);
  const [docForm, setDocForm] = useState({ title: '', category: 'Lab Report', file: null });
  const [uploadingDoc, setUploadingDoc] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/intake');
      setRows(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load intake records.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      await api.put(`/intake/${editRow.visit_id}`, {
        arrival_mode: editRow.arrival_mode,
        allergies: editRow.allergies,
        medical_history_notes: editRow.medical_history_notes,
        current_medications: editRow.current_medications,
      });
      addToast('Patient intake updated.', 'success');
      setEditRow(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  const openDocuments = async (row) => {
    setDocModalRow(row);
    setDocForm({ title: '', category: 'Lab Report', file: null });
    try {
      const { data } = await api.get(`/patients/${row.patient_id}/documents`);
      setDocs(data || []);
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const handleUploadDoc = async (e) => {
    e.preventDefault();
    if (!docForm.file) {
      addToast('Please select a file to upload.', 'warning');
      return;
    }
    setUploadingDoc(true);
    try {
      const fd = new FormData();
      fd.append('title', docForm.title);
      fd.append('category', docForm.category);
      if (docModalRow.visit_id) fd.append('visit_id', String(docModalRow.visit_id));
      fd.append('file', docForm.file);
      await api.post(`/patients/${docModalRow.patient_id}/documents`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      addToast('Medical document uploaded & versioned.', 'success');
      await openDocuments(docModalRow);
    } catch (err) {
      addToast(err, 'error');
    } finally {
      setUploadingDoc(false);
    }
  };

  const handleDownloadDoc = async (doc) => {
    try {
      const res = await api.get(`/patients/documents/${doc.id}/download`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = doc.filename;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const incompleteCount = rows.filter((r) => !r.intake_complete).length;

  const columns = [
    { key: 'visit_code', label: 'Visit #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.visit_code}</span> },
    { key: 'patient_name', label: 'Patient', nowrap: true, render: (r) => <span className="font-semibold text-navy-950">{r.patient_name}</span> },
    { key: 'chief_complaint', label: 'Chief Complaint' },
    { key: 'arrival_mode', label: 'Arrival', nowrap: true, render: (r) => <span className="capitalize">{r.arrival_mode.replace('_', ' ')}</span> },
    {
      key: 'missing_fields',
      label: 'Intake Agent Check',
      render: (r) =>
        r.missing_fields?.length ? (
          <span className="text-xs font-semibold text-amber-700">Missing: {r.missing_fields.join(', ')}</span>
        ) : (
          <span className="text-xs font-semibold text-emerald-700">All fields complete</span>
        ),
    },
    { key: 'intake_complete', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.intake_complete ? 'completed' : 'pending'} label={r.intake_complete ? 'Complete' : 'Incomplete'} /> },
    {
      key: 'actions',
      label: 'Action',
      nowrap: true,
      render: (r) => (
        <div className="flex items-center gap-1.5">
          <Button variant="soft" size="xs" icon={Edit3} onClick={() => setEditRow({ ...r })}>
            Update Intake
          </Button>
          <Button variant="outline" size="xs" icon={FileText} onClick={() => openDocuments(r)}>
            Documents
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
          <ClipboardCheck className="w-6 h-6 text-teal-600" /> Patient Intake & Completeness
        </h1>
        <p className="text-sm text-slate-500">Organize patient visit intake details and resolve missing intake alerts flagged by the Patient Intake Agent.</p>
      </div>

      {incompleteCount > 0 && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex items-center gap-3 text-xs text-amber-900 font-medium">
          <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
          <span><strong>Patient Intake Agent:</strong> {incompleteCount} visit(s) have incomplete allergy, history, or medication fields.</span>
        </div>
      )}

      <DataTable columns={columns} data={rows} loading={loading} searchPlaceholder="Search visit or patient..." />

      <Modal isOpen={Boolean(editRow)} onClose={() => setEditRow(null)} title={`Update Intake — ${editRow?.patient_name || ''}`} size="md">
        {editRow && (
          <form onSubmit={handleSave} className="space-y-4">
            <SelectField
              label="Arrival Mode"
              value={editRow.arrival_mode}
              onChange={(e) => setEditRow({ ...editRow, arrival_mode: e.target.value })}
              options={[
                { value: 'walk_in', label: 'Walk-in' },
                { value: 'ambulance', label: 'Ambulance' },
                { value: 'referral', label: 'Referral' },
              ]}
            />
            <InputField label="Allergies" value={editRow.allergies || ''} onChange={(e) => setEditRow({ ...editRow, allergies: e.target.value })} placeholder="None known, Penicillin..." />
            <InputField label="Current Medications" value={editRow.current_medications || ''} onChange={(e) => setEditRow({ ...editRow, current_medications: e.target.value })} />
            <InputField label="Medical History Notes" value={editRow.medical_history_notes || ''} onChange={(e) => setEditRow({ ...editRow, medical_history_notes: e.target.value })} />
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button variant="outline" size="sm" onClick={() => setEditRow(null)}>Cancel</Button>
              <Button type="submit" variant="primary" size="sm">Save Intake</Button>
            </div>
          </form>
        )}
      </Modal>

      <Modal isOpen={Boolean(docModalRow)} onClose={() => setDocModalRow(null)} title={`Medical Documents — ${docModalRow?.patient_name || ''}`} size="lg">
        <div className="space-y-4">
          <form onSubmit={handleUploadDoc} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <InputField label="Document Title" required value={docForm.title} onChange={(e) => setDocForm({ ...docForm, title: e.target.value })} placeholder="e.g. Prior ECG Report" />
              <SelectField
                label="Category"
                value={docForm.category}
                onChange={(e) => setDocForm({ ...docForm, category: e.target.value })}
                options={[
                  { value: 'Lab Report', label: 'Lab Report' },
                  { value: 'Referral', label: 'Referral' },
                  { value: 'Prescription', label: 'Prescription' },
                  { value: 'ID / Insurance', label: 'ID / Insurance' },
                  { value: 'Clinical Note', label: 'Clinical Note' },
                ]}
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <input type="file" onChange={(e) => setDocForm({ ...docForm, file: e.target.files?.[0] || null })} className="text-xs text-slate-600" />
              <Button type="submit" variant="teal" size="xs" icon={Upload} loading={uploadingDoc}>
                Upload Document
              </Button>
            </div>
          </form>

          <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl">
            {docs.length === 0 ? (
              <p className="p-6 text-center text-xs text-slate-500">No intake documents uploaded for this patient yet.</p>
            ) : (
              docs.map((d) => (
                <div key={d.id} className="p-3 flex items-center justify-between gap-3 text-xs">
                  <div>
                    <p className="font-bold text-navy-950">{d.title} <span className="font-mono text-teal-700">v{d.version}</span></p>
                    <p className="text-slate-500">{d.category} • {d.filename}</p>
                  </div>
                  <Button variant="outline" size="xs" icon={Download} onClick={() => handleDownloadDoc(d)}>
                    Download
                  </Button>
                </div>
              ))
            )}
          </div>
        </div>
      </Modal>
    </div>
  );
}
