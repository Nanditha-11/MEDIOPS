import React, { useEffect, useState, useCallback } from 'react';
import { Ticket, Plus, Play, CheckCircle2 } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { SelectField } from '../components/common/FormFields';

export default function OPDQueue() {
  const { addToast } = useToast();
  const [queue, setQueue] = useState([]);
  const [patients, setPatients] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({ patient_id: '', doctor_id: '', department_id: '', priority: 'routine' });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [qRes, pRes, dRes, depRes] = await Promise.all([
        api.get('/opd-queue'),
        api.get('/patients').catch(() => ({ data: [] })),
        api.get('/doctors').catch(() => ({ data: [] })),
        api.get('/system/departments'),
      ]);
      setQueue(qRes.data);
      setPatients(pRes.data);
      setDoctors(dRes.data);
      setDepartments(depRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load OPD queue.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleIssue = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post('/opd-queue', {
        patient_id: Number(form.patient_id),
        doctor_id: form.doctor_id ? Number(form.doctor_id) : null,
        department_id: form.department_id ? Number(form.department_id) : null,
        priority: form.priority,
      });
      addToast(`Issued token ${data.token_number}`, 'success');
      setModalOpen(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to issue token.', 'error');
    }
  };

  const updateStatus = async (id, status) => {
    try {
      await api.patch(`/opd-queue/${id}`, { status });
      addToast(`Token marked ${status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  const columns = [
    { key: 'token_number', label: 'Token', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.token_number}</span> },
    { key: 'patient_name', label: 'Patient', nowrap: true, render: (r) => <span className="font-semibold text-navy-950">{r.patient_name}</span> },
    { key: 'department_name', label: 'Department', nowrap: true },
    { key: 'doctor_name', label: 'Doctor', nowrap: true },
    { key: 'priority', label: 'Priority', nowrap: true, render: (r) => <StatusBadge status={r.priority} /> },
    { key: 'status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Actions',
      nowrap: true,
      render: (r) => (
        <div className="flex items-center gap-1.5">
          {r.status === 'waiting' && (
            <Button variant="teal" size="xs" icon={Play} onClick={() => updateStatus(r.id, 'consulting')}>
              Call Next
            </Button>
          )}
          {r.status === 'consulting' && (
            <Button variant="success" size="xs" icon={CheckCircle2} onClick={() => updateStatus(r.id, 'completed')}>
              Complete
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
            <Ticket className="w-6 h-6 text-teal-600" /> OPD Queue & Tokens
          </h1>
          <p className="text-sm text-slate-500">Issue outpatient consultation tokens and manage live waiting room queues.</p>
        </div>
        <Button
          variant="primary"
          icon={Plus}
          onClick={() => {
            setForm({
              patient_id: patients[0]?.id || '',
              doctor_id: doctors[0]?.id || '',
              department_id: departments[0]?.id || '',
              priority: 'routine',
            });
            setModalOpen(true);
          }}
        >
          Issue OPD Token
        </Button>
      </div>

      <DataTable columns={columns} data={queue} loading={loading} searchPlaceholder="Search token, patient, or doctor..." />

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="Issue OPD Consultation Token" size="sm">
        <form onSubmit={handleIssue} className="space-y-4">
          <SelectField label="Patient" value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })} options={patients.map((p) => ({ value: p.id, label: p.full_name }))} />
          <SelectField label="Department" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} options={departments.map((d) => ({ value: d.id, label: d.name }))} />
          <SelectField label="Doctor" value={form.doctor_id} onChange={(e) => setForm({ ...form, doctor_id: e.target.value })} options={doctors.map((d) => ({ value: d.id, label: d.full_name }))} />
          <SelectField
            label="Priority"
            value={form.priority}
            onChange={(e) => setForm({ ...form, priority: e.target.value })}
            options={[
              { value: 'routine', label: 'Routine' },
              { value: 'urgent', label: 'Urgent' },
              { value: 'emergency', label: 'Emergency' },
            ]}
          />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Issue Token</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
