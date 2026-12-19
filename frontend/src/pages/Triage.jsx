import React, { useEffect, useState, useCallback } from 'react';
import { CheckCircle2, ShieldAlert, Plus } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import ConfirmDialog from '../components/common/ConfirmDialog';
import Button from '../components/common/Button';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

export default function Triage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [queue, setQueue] = useState([]);
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({
    visit_id: '',
    temperature_c: '37.0',
    blood_pressure: '120/80',
    heart_rate: '80',
    spo2: '98',
    respiratory_rate: '16',
    observations: '',
    staff_priority: 'standard',
  });
  const [confirmTarget, setConfirmTarget] = useState(null);

  const canConfirm = [ROLES.ADMIN, ROLES.DOCTOR].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tRes, pRes] = await Promise.all([api.get('/triage'), api.get('/patients')]);
      setQueue(tRes.data);
      setPatients(pRes.data.filter((p) => p.latest_visit_id));
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load triage queue.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!form.visit_id || !form.observations.trim()) {
      addToast('Select a patient visit and enter clinical observations.', 'warning');
      return;
    }
    try {
      await api.post('/triage', {
        visit_id: Number(form.visit_id),
        temperature_c: form.temperature_c,
        blood_pressure: form.blood_pressure,
        heart_rate: form.heart_rate ? Number(form.heart_rate) : null,
        spo2: form.spo2 ? Number(form.spo2) : null,
        respiratory_rate: form.respiratory_rate ? Number(form.respiratory_rate) : null,
        observations: form.observations,
        staff_priority: form.staff_priority,
      });
      addToast('Triage observations recorded.', 'success');
      setModalOpen(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to save triage record.', 'error');
    }
  };

  const handleConfirm = async () => {
    if (!confirmTarget) return;
    try {
      const { data } = await api.post(`/triage/${confirmTarget.id}/confirm`, { staff_priority: confirmTarget.staff_priority });
      addToast(
        data?.message || 'Triage priority confirmed and patient notified.',
        data?.patient_notified === false ? 'warning' : 'success',
      );
      setConfirmTarget(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Confirmation failed.', 'error');
    }
  };

  const handleRetryPatientNotification = async (triageId) => {
    try {
      const { data } = await api.post(`/triage/${triageId}/notify-patient`);
      addToast(data?.message || 'Patient notification sent.', 'success');
    } catch (err) {
      addToast(err.response?.data?.detail || 'Notification retry failed.', 'error');
    }
  };

  const columns = [
    {
      key: 'patient_name',
      label: 'Patient / Visit',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.patient_name}</p>
          <p className="text-xs text-slate-500">{r.patient_code} • {r.visit_code}</p>
        </div>
      ),
    },
    {
      key: 'vitals',
      label: 'Vitals',
      render: (r) => (
        <span className="text-xs text-slate-700">
          Temp {r.temperature_c || '-'}°C • BP {r.blood_pressure || '-'} • HR {r.heart_rate || '-'} • SpO2 {r.spo2 || '-'}%
        </span>
      ),
    },
    { key: 'observations', label: 'Staff Observations' },
    {
      key: 'staff_priority',
      label: 'Staff Priority',
      render: (r) => <StatusBadge status={r.staff_priority} />,
    },
    {
      key: 'assessment_status',
      label: 'Confirmation',
      render: (r) => (
        <div>
          <StatusBadge status={r.assessment_status} />
          {r.confirmed_by_name && <p className="text-[11px] text-slate-500 mt-0.5">By {r.confirmed_by_name}</p>}
        </div>
      ),
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) =>
        r.assessment_status === 'pending' && canConfirm ? (
          <Button variant="success" size="xs" icon={CheckCircle2} onClick={() => setConfirmTarget(r)}>
            Confirm Priority
          </Button>
        ) : canConfirm ? (
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-slate-400">Confirmed</span>
            <Button variant="outline" size="xs" onClick={() => handleRetryPatientNotification(r.id)}>
              Resend Alert
            </Button>
          </div>
        ) : (
          <span className="text-xs text-slate-400">Confirmed</span>
        ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Triage Support Queue</h1>
          <p className="text-sm text-slate-500">
            Record patient observations, staff-assigned priorities, and medical confirmation status.
          </p>
        </div>
        <Button
          variant="primary"
          icon={Plus}
          onClick={() => {
            setForm((f) => ({ ...f, visit_id: patients[0]?.latest_visit_id || '', observations: '' }));
            setModalOpen(true);
          }}
        >
          Record Triage Assessment
        </Button>
      </div>

      <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex items-center gap-3 text-xs text-amber-900">
        <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0" />
        <span>
          <strong>Clinical Safety Guardrail:</strong> Priority levels are strictly assigned and confirmed by authorized medical staff. AI never makes independent clinical triage decisions.
        </span>
      </div>

      <DataTable columns={columns} data={queue} loading={loading} searchPlaceholder="Search triage queue..." />

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="Record Patient Triage Observations" size="lg">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <SelectField
              label="Active Patient Visit"
              required
              value={form.visit_id}
              onChange={(e) => setForm({ ...form, visit_id: e.target.value })}
              options={patients.map((p) => ({
                value: p.latest_visit_id,
                label: `${p.full_name} (${p.patient_code})`,
              }))}
            />
            <SelectField
              label="Staff-Assigned Priority"
              required
              value={form.staff_priority}
              onChange={(e) => setForm({ ...form, staff_priority: e.target.value })}
              options={[
                { value: 'critical', label: 'Critical (Immediate)' },
                { value: 'urgent', label: 'Urgent' },
                { value: 'routine', label: 'Routine' },
                { value: 'standard', label: 'Standard' },
                { value: 'non_urgent', label: 'Non-Urgent' },
              ]}
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <InputField label="Temp (°C)" value={form.temperature_c} onChange={(e) => setForm({ ...form, temperature_c: e.target.value })} />
            <InputField label="Blood Pressure" value={form.blood_pressure} onChange={(e) => setForm({ ...form, blood_pressure: e.target.value })} />
            <InputField label="Heart Rate" type="number" value={form.heart_rate} onChange={(e) => setForm({ ...form, heart_rate: e.target.value })} />
            <InputField label="SpO2 (%)" type="number" value={form.spo2} onChange={(e) => setForm({ ...form, spo2: e.target.value })} />
            <InputField label="Resp Rate" type="number" value={form.respiratory_rate} onChange={(e) => setForm({ ...form, respiratory_rate: e.target.value })} />
          </div>

          <TextareaField
            label="Clinical Observations"
            required
            value={form.observations}
            onChange={(e) => setForm({ ...form, observations: e.target.value })}
            placeholder="Document observed symptoms and vitals..."
          />

          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Submit Assessment</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        isOpen={Boolean(confirmTarget)}
        onClose={() => setConfirmTarget(null)}
        onConfirm={handleConfirm}
        title="Confirm Triage Priority"
        message={`Confirm staff-assigned priority (${confirmTarget?.staff_priority}) for ${confirmTarget?.patient_name}?`}
        confirmLabel="Confirm Priority"
        variant="teal"
      />
    </div>
  );
}
