import React, { useEffect, useState, useCallback } from 'react';
import { CalendarCheck, CheckCircle2, Plus } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function FollowUpManagement() {
  const { addToast } = useToast();
  const [followUps, setFollowUps] = useState([]);
  const [patients, setPatients] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({ patient_id: '', doctor_id: '', follow_up_date: '', notes: '' });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [fRes, pRes, dRes] = await Promise.all([
        api.get('/follow-ups'),
        api.get('/patients').catch(() => ({ data: [] })),
        api.get('/doctors').catch(() => ({ data: [] })),
      ]);
      setFollowUps(fRes.data);
      setPatients(pRes.data);
      setDoctors(dRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load follow-up appointments.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post('/follow-ups', {
        patient_id: Number(form.patient_id),
        doctor_id: form.doctor_id ? Number(form.doctor_id) : null,
        follow_up_date: form.follow_up_date,
        notes: form.notes,
      });
      addToast('Follow-up scheduled with reminder.', 'success');
      setModalOpen(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not schedule follow-up.', 'error');
    }
  };

  const markStatus = async (id, status) => {
    try {
      await api.patch(`/follow-ups/${id}`, { status });
      addToast(`Follow-up marked ${status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  const columns = [
    { key: 'patient_name', label: 'Patient', nowrap: true, render: (r) => <span className="font-semibold text-navy-950">{r.patient_name}</span> },
    { key: 'doctor_name', label: 'Doctor', nowrap: true },
    { key: 'follow_up_date', label: 'Follow-Up Date', nowrap: true },
    { key: 'notes', label: 'Instructions' },
    { key: 'reminder_sent', label: 'Reminder', nowrap: true, render: (r) => <StatusBadge status={r.reminder_sent ? 'completed' : 'pending'} label={r.reminder_sent ? 'Sent' : 'Queued'} /> },
    { key: 'status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Action',
      nowrap: true,
      render: (r) =>
        r.status === 'scheduled' ? (
          <Button variant="success" size="xs" icon={CheckCircle2} onClick={() => markStatus(r.id, 'completed')}>
            Mark Completed
          </Button>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
            <CalendarCheck className="w-6 h-6 text-teal-600" /> Post-Discharge Follow-up Management
          </h1>
          <p className="text-sm text-slate-500">Track post-discharge review schedules and automated patient reminders.</p>
        </div>
        <Button
          variant="primary"
          icon={Plus}
          onClick={() => {
            setForm({ patient_id: patients[0]?.id || '', doctor_id: doctors[0]?.id || '', follow_up_date: '', notes: '' });
            setModalOpen(true);
          }}
        >
          Schedule Follow-Up
        </Button>
      </div>

      <DataTable columns={columns} data={followUps} loading={loading} searchPlaceholder="Search patient or doctor..." />

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="Schedule Follow-Up Appointment" size="sm">
        <form onSubmit={handleCreate} className="space-y-4">
          <SelectField label="Patient" value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })} options={patients.map((p) => ({ value: p.id, label: p.full_name }))} />
          <SelectField label="Doctor" value={form.doctor_id} onChange={(e) => setForm({ ...form, doctor_id: e.target.value })} options={doctors.map((d) => ({ value: d.id, label: d.full_name }))} />
          <InputField label="Follow-Up Date" type="date" required value={form.follow_up_date} onChange={(e) => setForm({ ...form, follow_up_date: e.target.value })} />
          <InputField label="Notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Schedule</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
