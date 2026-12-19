import React, { useEffect, useState, useCallback } from 'react';
import { ClipboardList, Plus, CheckCircle2, UserCog } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import { formatApiError } from '../utils/errors';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

export default function NursingManagement() {
  const { addToast } = useToast();
  const [tasks, setTasks] = useState([]);
  const [patients, setPatients] = useState([]);
  const [nurses, setNurses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({
    patient_id: '',
    assigned_nurse_id: '',
    task_title: '',
    nursing_notes: '',
    priority: 'routine',
  });
  const [reassignTask, setReassignTask] = useState(null);
  const [reassignNurseId, setReassignNurseId] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tRes, pRes, nRes] = await Promise.all([
        api.get('/nursing'),
        api.get('/patients').catch(() => ({ data: [] })),
        api.get('/nursing/nurses').catch(() => ({ data: [] })),
      ]);
      setTasks(tRes.data);
      setPatients(pRes.data);
      setNurses(nRes.data || []);
    } catch (err) {
      addToast(formatApiError(err, 'Failed to load nursing tasks.'), 'error');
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
      const { data } = await api.post('/nursing', {
        ...form,
        patient_id: Number(form.patient_id),
        assigned_nurse_id: form.assigned_nurse_id ? Number(form.assigned_nurse_id) : null,
      });
      addToast(data?.message || 'Nursing task added.', 'success');
      setModalOpen(false);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Could not add task.'), 'error');
    }
  };

  const handleReassign = async (e) => {
    e.preventDefault();
    if (!reassignTask || !reassignNurseId) return;
    try {
      await api.patch(`/nursing/${reassignTask.id}`, { assigned_nurse_id: Number(reassignNurseId) });
      addToast('Nursing task reassigned & nurse notified.', 'success');
      setReassignTask(null);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Could not reassign nursing task.'), 'error');
    }
  };

  const markComplete = async (id) => {
    try {
      await api.patch(`/nursing/${id}`, { status: 'completed' });
      addToast('Nursing task completed.', 'success');
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Update failed.'), 'error');
    }
  };

  const columns = [
    { key: 'patient_name', label: 'Patient', nowrap: true, render: (r) => <span className="font-semibold text-navy-950">{r.patient_name}</span> },
    { key: 'task_title', label: 'Care Task' },
    { key: 'nursing_notes', label: 'Notes' },
    {
      key: 'nurse_name',
      label: 'Assigned Nurse',
      nowrap: true,
      render: (r) => <span className="font-semibold text-teal-800">{r.nurse_name}</span>,
    },
    { key: 'priority', label: 'Priority', nowrap: true, render: (r) => <StatusBadge status={r.priority} /> },
    { key: 'status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Action',
      nowrap: true,
      render: (r) =>
        r.status !== 'completed' ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              variant="outline"
              size="xs"
              icon={UserCog}
              onClick={() => {
                setReassignNurseId(r.assigned_nurse_id || nurses[0]?.id || '');
                setReassignTask(r);
              }}
            >
              Reassign
            </Button>
            <Button variant="success" size="xs" icon={CheckCircle2} onClick={() => markComplete(r.id)}>
              Mark Done
            </Button>
          </div>
        ) : (
          <span className="text-xs text-slate-400">Completed</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
            <ClipboardList className="w-6 h-6 text-teal-600" /> Nursing Management
          </h1>
          <p className="text-sm text-slate-500">Assign bedside care tasks to active nurses by name &amp; staff ID and track vitals completion.</p>
        </div>
        <Button
          variant="primary"
          icon={Plus}
          onClick={() => {
            setForm({
              patient_id: patients[0]?.id || '',
              assigned_nurse_id: nurses[0]?.id || '',
              task_title: '',
              nursing_notes: '',
              priority: 'routine',
            });
            setModalOpen(true);
          }}
        >
          Add Nursing Task
        </Button>
      </div>

      <DataTable columns={columns} data={tasks} loading={loading} searchPlaceholder="Search patient, nurse, or nursing task..." />

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="Create Nursing Care Task" size="sm">
        <form onSubmit={handleCreate} className="space-y-4">
          <SelectField
            label="Patient"
            required
            value={form.patient_id}
            onChange={(e) => setForm({ ...form, patient_id: e.target.value })}
            options={patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` }))}
          />
          <SelectField
            label="Assign Nurse"
            required
            value={form.assigned_nurse_id}
            onChange={(e) => setForm({ ...form, assigned_nurse_id: e.target.value })}
            options={
              nurses.length > 0
                ? nurses.map((n) => ({
                    value: n.id,
                    label: `${n.full_name} (${n.staff_code}) — ${n.effective_label}`,
                  }))
                : [{ value: '', label: 'No active nurses available' }]
            }
          />
          <InputField label="Task Title" required value={form.task_title} onChange={(e) => setForm({ ...form, task_title: e.target.value })} placeholder="IV check, vital signs q2h..." />
          <SelectField
            label="Priority"
            value={form.priority}
            onChange={(e) => setForm({ ...form, priority: e.target.value })}
            options={[
              { value: 'routine', label: 'Routine' },
              { value: 'urgent', label: 'Urgent' },
              { value: 'critical', label: 'Critical' },
            ]}
          />
          <TextareaField label="Nursing Notes" value={form.nursing_notes} onChange={(e) => setForm({ ...form, nursing_notes: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Save Task</Button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={Boolean(reassignTask)}
        onClose={() => setReassignTask(null)}
        title={`Reassign Nurse — ${reassignTask?.task_title || ''}`}
        size="sm"
      >
        <form onSubmit={handleReassign} className="space-y-4">
          <SelectField
            label="Select Nurse"
            required
            value={reassignNurseId}
            onChange={(e) => setReassignNurseId(e.target.value)}
            options={nurses.map((n) => ({
              value: n.id,
              label: `${n.full_name} (${n.staff_code}) — ${n.effective_label}`,
            }))}
          />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setReassignTask(null)}>Cancel</Button>
            <Button type="submit" variant="teal" size="sm">Confirm Reassignment</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
