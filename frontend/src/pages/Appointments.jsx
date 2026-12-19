import React, { useEffect, useState, useCallback } from 'react';
import { CalendarClock, Plus, AlertTriangle, Check, XCircle } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import ConfirmDialog from '../components/common/ConfirmDialog';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function Appointments() {
  const { addToast } = useToast();
  const [appointments, setAppointments] = useState([]);
  const [patients, setPatients] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [loading, setLoading] = useState(true);

  const [bookModal, setBookModal] = useState(false);
  const [form, setForm] = useState({
    patient_id: '',
    doctor_id: '',
    scheduled_at: '',
    duration_minutes: 30,
    reason: '',
  });
  const [conflictSlots, setConflictSlots] = useState([]);
  const [conflictMessage, setConflictMessage] = useState('');
  const [cancelTarget, setCancelTarget] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [aRes, pRes, dRes] = await Promise.all([
        api.get('/appointments'),
        api.get('/patients').catch(() => ({ data: [] })),
        api.get('/doctors'),
      ]);
      setAppointments(aRes.data);
      setPatients(pRes.data);
      setDoctors(dRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load appointments.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleBook = async (e) => {
    e.preventDefault();
    setConflictSlots([]);
    setConflictMessage('');
    try {
      await api.post('/appointments', {
        patient_id: Number(form.patient_id),
        doctor_id: Number(form.doctor_id),
        scheduled_at: new Date(form.scheduled_at).toISOString(),
        duration_minutes: Number(form.duration_minutes),
        reason: form.reason,
      });
      addToast('Appointment booked successfully.', 'success');
      setBookModal(false);
      loadData();
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (err.response?.status === 409 && typeof detail === 'object') {
        setConflictMessage(detail.message || 'Scheduling conflict detected.');
        setConflictSlots(detail.suggested_slots || []);
      } else {
        addToast(typeof detail === 'string' ? detail : 'Booking failed.', 'error');
      }
    }
  };

  const updateStatus = async (id, status) => {
    try {
      await api.patch(`/appointments/${id}`, { status });
      addToast(`Appointment marked ${status}.`, 'success');
      setCancelTarget(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  const toLocalInput = (isoStr) => {
    const d = new Date(isoStr);
    const pad = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };

  const columns = [
    { key: 'appointment_code', label: 'Code', render: (r) => <span className="font-mono font-bold text-navy-900">{r.appointment_code}</span> },
    { key: 'patient_name', label: 'Patient' },
    {
      key: 'doctor_name',
      label: 'Doctor & Dept',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.doctor_name}</p>
          <p className="text-xs text-slate-500">{r.department_name}</p>
        </div>
      ),
    },
    {
      key: 'scheduled_at',
      label: 'Date & Time',
      render: (r) => (r.scheduled_at ? new Date(r.scheduled_at).toLocaleString() : '—'),
    },
    { key: 'reason', label: 'Reason' },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) =>
        r.status === 'scheduled' ? (
          <div className="flex items-center gap-1.5">
            <Button variant="success" size="xs" icon={Check} onClick={() => updateStatus(r.id, 'completed')}>
              Complete
            </Button>
            <Button variant="softDanger" size="xs" icon={XCircle} onClick={() => setCancelTarget(r)}>
              Cancel
            </Button>
          </div>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
  ];

  const upcoming = appointments.filter((a) => a.status === 'scheduled');

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Appointment Management</h1>
          <p className="text-sm text-slate-500">Schedule visits, detect doctor slot conflicts, and view alternative slots.</p>
        </div>
        <Button
          variant="primary"
          icon={Plus}
          onClick={() => {
            const defaultTime = new Date(Date.now() + 3600000);
            setForm({
              patient_id: patients[0]?.id || '',
              doctor_id: doctors[0]?.id || '',
              scheduled_at: toLocalInput(defaultTime.toISOString()),
              duration_minutes: 30,
              reason: '',
            });
            setConflictMessage('');
            setConflictSlots([]);
            setBookModal(true);
          }}
        >
          Book Appointment
        </Button>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
        <h3 className="text-sm font-bold text-navy-950 mb-3 flex items-center gap-2">
          <CalendarClock className="w-4 h-4 text-teal-600" /> Upcoming Calendar Queue ({upcoming.length})
        </h3>
        {upcoming.length === 0 ? (
          <p className="text-xs text-slate-500">No upcoming scheduled appointments.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {upcoming.slice(0, 6).map((a) => (
              <div key={a.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-navy-900">{a.appointment_code}</span>
                  <StatusBadge status={a.status} />
                </div>
                <p className="font-bold text-slate-800 mt-1.5">{a.patient_name}</p>
                <p className="text-slate-600">{a.doctor_name} • {a.department_name}</p>
                <p className="text-teal-700 font-semibold mt-1.5">
                  {new Date(a.scheduled_at).toLocaleString()} ({a.duration_minutes}m)
                </p>
              </div>
            ))}
          </div>
        )}
      </div>

      <DataTable columns={columns} data={appointments} loading={loading} searchPlaceholder="Search appointments..." />

      <Modal isOpen={bookModal} onClose={() => setBookModal(false)} title="Book Appointment" size="md">
        <form onSubmit={handleBook} className="space-y-4">
          {conflictMessage && (
            <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-2">
              <div className="flex items-center gap-2 font-bold">
                <AlertTriangle className="w-4 h-4 text-amber-600" /> {conflictMessage}
              </div>
              {conflictSlots.length > 0 && (
                <div>
                  <p className="mb-1.5">Suggested available slots (click to apply):</p>
                  <div className="flex flex-wrap gap-1.5">
                    {conflictSlots.map((slot) => (
                      <button
                        key={slot}
                        type="button"
                        onClick={() => setForm({ ...form, scheduled_at: toLocalInput(slot) })}
                        className="px-2.5 py-1 rounded-lg bg-white border border-amber-300 text-navy-900 font-semibold hover:bg-amber-100"
                      >
                        {new Date(slot).toLocaleString()}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          <SelectField
            label="Patient"
            required
            value={form.patient_id}
            onChange={(e) => setForm({ ...form, patient_id: e.target.value })}
            options={patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` }))}
          />
          <SelectField
            label="Doctor"
            required
            value={form.doctor_id}
            onChange={(e) => setForm({ ...form, doctor_id: e.target.value })}
            options={doctors.map((d) => ({ value: d.id, label: `${d.full_name} — ${d.specialization}` }))}
          />
          <div className="grid grid-cols-2 gap-3">
            <InputField
              label="Date & Time"
              type="datetime-local"
              required
              value={form.scheduled_at}
              onChange={(e) => setForm({ ...form, scheduled_at: e.target.value })}
            />
            <InputField
              label="Duration (mins)"
              type="number"
              value={form.duration_minutes}
              onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })}
            />
          </div>
          <InputField
            label="Reason for Visit"
            required
            value={form.reason}
            onChange={(e) => setForm({ ...form, reason: e.target.value })}
            placeholder="Follow-up consult, cardiac review..."
          />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setBookModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Book Slot</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        isOpen={Boolean(cancelTarget)}
        onClose={() => setCancelTarget(null)}
        onConfirm={() => updateStatus(cancelTarget.id, 'cancelled')}
        title="Cancel Appointment"
        message={`Cancel appointment ${cancelTarget?.appointment_code} for ${cancelTarget?.patient_name}?`}
        confirmLabel="Cancel Appointment"
        variant="danger"
      />
    </div>
  );
}
