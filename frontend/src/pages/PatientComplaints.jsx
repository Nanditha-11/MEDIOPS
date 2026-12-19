import React, { useEffect, useState, useCallback } from 'react';
import { MessageSquareWarning, Plus, CheckCircle2, AlertTriangle } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

export default function PatientComplaints() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [complaints, setComplaints] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({ patient_id: '', department_id: '', subject: '', description: '', severity: 'normal' });

  const canResolve = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);
  const isStaffRecorder = [ROLES.ADMIN, ROLES.RECEPTIONIST].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [cRes, dRes, pRes] = await Promise.all([
        api.get('/complaints'),
        api.get('/system/departments'),
        isStaffRecorder ? api.get('/patients').catch(() => ({ data: [] })) : Promise.resolve({ data: [] }),
      ]);
      setComplaints(cRes.data);
      setDepartments(dRes.data);
      setPatients(pRes.data || []);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load complaints.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast, isStaffRecorder]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post('/complaints', {
        ...form,
        patient_id: form.patient_id ? Number(form.patient_id) : null,
        department_id: form.department_id ? Number(form.department_id) : null,
      });
      addToast(data?.message || 'Complaint registered.', 'success');
      setModalOpen(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to register complaint.', 'error');
    }
  };

  const resolveComplaint = async (id) => {
    try {
      await api.patch(`/complaints/${id}`, { status: 'resolved', resolution_notes: 'Reviewed and resolved by administration' });
      addToast('Complaint marked resolved.', 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to resolve complaint.', 'error');
    }
  };

  const escalateComplaint = async (id) => {
    try {
      const { data } = await api.post(`/complaints/${id}/escalate`);
      addToast(data?.message || 'Complaint escalated to Hospital Manager.', 'warning');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to escalate complaint.', 'error');
    }
  };

  const columns = [
    { key: 'complaint_code', label: 'Ref #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.complaint_code}</span> },
    { key: 'patient_name', label: 'Patient', nowrap: true },
    { key: 'department_name', label: 'Department', nowrap: true },
    {
      key: 'subject',
      label: 'Subject & Details',
      render: (r) => (
        <div className="max-w-md space-y-0.5">
          <p className="font-semibold text-navy-950">{r.subject}</p>
          {r.description && <p className="text-xs text-slate-600">{r.description}</p>}
          {r.resolution_notes && r.status === 'resolved' && (
            <p className="text-[11px] text-emerald-700 font-medium">Resolution: {r.resolution_notes}</p>
          )}
        </div>
      ),
    },
    { key: 'severity', label: 'Severity', nowrap: true, render: (r) => <StatusBadge status={r.severity} /> },
    {
      key: 'status',
      label: 'Status',
      nowrap: true,
      render: (r) => (
        <StatusBadge
          status={r.status === 'resolved' ? 'completed' : r.status === 'escalated' ? 'critical' : 'warning'}
          label={r.status.replace('_', ' ')}
        />
      ),
    },
    {
      key: 'actions',
      label: 'Action',
      nowrap: true,
      render: (r) =>
        r.status !== 'resolved' ? (
          <div className="flex flex-wrap items-center gap-1.5">
            {canResolve && (
              <Button variant="success" size="xs" icon={CheckCircle2} onClick={() => resolveComplaint(r.id)}>
                Resolve
              </Button>
            )}
            {r.status !== 'escalated' && (
              <Button variant="softAmber" size="xs" icon={AlertTriangle} onClick={() => escalateComplaint(r.id)}>
                Escalate
              </Button>
            )}
          </div>
        ) : (
          <span className="text-xs text-emerald-700 font-semibold">Resolved</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
            <MessageSquareWarning className="w-6 h-6 text-amber-600" /> Patient Complaints
          </h1>
          <p className="text-sm text-slate-500">Log service issues, assign responsible departments, and track resolution.</p>
        </div>
        <Button
          variant="primary"
          icon={Plus}
          onClick={() => {
            setForm({
              patient_id: patients[0]?.id || '',
              department_id: departments[0]?.id || '',
              subject: '',
              description: '',
              severity: 'normal',
            });
            setModalOpen(true);
          }}
        >
          Register Complaint
        </Button>
      </div>

      <DataTable columns={columns} data={complaints} loading={loading} searchPlaceholder="Search complaint or department..." />

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="Register Patient Complaint" size="md">
        <form onSubmit={handleCreate} className="space-y-4">
          {isStaffRecorder && patients.length > 0 && (
            <SelectField
              label="Patient (Optional)"
              value={form.patient_id}
              onChange={(e) => setForm({ ...form, patient_id: e.target.value })}
              options={[
                { value: '', label: 'General Hospital Issue' },
                ...patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` })),
              ]}
            />
          )}
          <div className="grid grid-cols-2 gap-3">
            <SelectField label="Department" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} options={departments.map((d) => ({ value: d.id, label: d.name }))} />
            <SelectField
              label="Severity"
              value={form.severity}
              onChange={(e) => setForm({ ...form, severity: e.target.value })}
              options={[
                { value: 'normal', label: 'Normal' },
                { value: 'urgent', label: 'Urgent' },
                { value: 'critical', label: 'Critical' },
              ]}
            />
          </div>
          <InputField label="Subject" required value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} />
          <TextareaField label="Description" required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Submit</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
