import React, { useEffect, useState, useCallback } from 'react';
import { Bot, CalendarCheck } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function ShiftSchedule() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [data, setData] = useState({ staff: [], shifts: [] });
  const [suggestions, setSuggestions] = useState(null);
  const [loading, setLoading] = useState(true);
  const [shiftModal, setShiftModal] = useState(false);
  const [shiftForm, setShiftForm] = useState({
    staff_id: '',
    shift_date: new Date().toISOString().slice(0, 10),
    shift_type: 'morning',
    start_time: '08:00',
    end_time: '16:00',
    notes: '',
  });

  const canSchedule = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/staff');
      setData(res.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load shift schedule.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 30000);
    return () => clearInterval(timer);
  }, [loadData]);

  const SHIFT_PRESETS = {
    morning: { start_time: '08:00', end_time: '16:00' },
    evening: { start_time: '14:00', end_time: '22:00' },
    night: { start_time: '22:00', end_time: '06:00' },
  };

  const handleScheduleShift = async (e) => {
    e.preventDefault();
    try {
      await api.post('/staff/shifts', { ...shiftForm, staff_id: Number(shiftForm.staff_id) });
      addToast('Shift scheduled.', 'success');
      setShiftModal(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Shift scheduling failed.', 'error');
    }
  };

  const updateAttendance = async (id, attendance_status) => {
    try {
      await api.patch(`/staff/shifts/${id}`, { attendance_status });
      addToast(`Attendance updated to ${attendance_status}.`, 'success');
      window.dispatchEvent(new CustomEvent('mediops:notification'));
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  const fetchSuggestions = async () => {
    try {
      const { data: sug } = await api.get('/staff/suggestions');
      setSuggestions(sug);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not load shift suggestions.', 'error');
    }
  };

  const applyReplacement = async (rep) => {
    try {
      await api.post(`/staff/shifts/${rep.shift_id}/replace`, {
        replacement_staff_id: rep.replacement_staff_id,
        reason: 'Approved via AI Staff Coverage Check',
      });
      addToast(`Shift reassigned to ${rep.replacement_staff_name}.`, 'success');
      await loadData();
      await fetchSuggestions();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const applyRedistribution = async (w) => {
    try {
      const { data: res } = await api.post('/staff/workload/redistribute', {
        from_staff_id: w.from_staff_id,
        to_staff_id: w.to_staff_id,
        max_tasks: 2,
      });
      addToast(res.message, 'success');
      await fetchSuggestions();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const shiftCols = [
    { key: 'staff_name', label: 'Staff Member', render: (r) => <span className="font-semibold text-navy-950">{r.staff_name}</span> },
    { key: 'designation', label: 'Role' },
    { key: 'shift_date', label: 'Date' },
    { key: 'shift_type', label: 'Shift Window', render: (r) => <span className="capitalize">{r.shift_type} ({r.start_time}–{r.end_time})</span> },
    { key: 'shift_state', label: 'Schedule State', render: (r) => <StatusBadge status={r.shift_state === 'active' ? 'on_shift' : (r.shift_state === 'upcoming' ? 'scheduled_upcoming' : r.shift_state)} label={r.shift_state} /> },
    { key: 'attendance_status', label: 'Attendance', render: (r) => <StatusBadge status={r.attendance_status} /> },
    {
      key: 'actions',
      label: 'Mark Attendance',
      render: (r) => (
        <select
          value={r.attendance_status}
          onChange={(e) => updateAttendance(r.id, e.target.value)}
          className="text-xs font-medium border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white text-slate-700"
        >
          <option value="scheduled">Scheduled</option>
          <option value="present">Present</option>
          <option value="absent">Absent</option>
          <option value="completed">Completed</option>
        </select>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Shift Scheduling & Attendance</h1>
          <p className="text-sm text-slate-500">Schedule hospital shifts with automatic double-booking detection and attendance tracking.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="soft" icon={Bot} onClick={fetchSuggestions}>
            AI Coverage Check
          </Button>
          {canSchedule && (
            <Button
              variant="primary"
              icon={CalendarCheck}
              onClick={() => {
                setShiftForm((f) => ({ ...f, staff_id: data.staff[0]?.id || '' }));
                setShiftModal(true);
              }}
            >
              Schedule Shift
            </Button>
          )}
        </div>
      </div>

      {suggestions && (
        <div className="bg-teal-50 border border-teal-200 rounded-2xl p-4 text-xs space-y-1.5">
          <div className="flex justify-between items-center">
            <strong className="text-navy-950 text-sm">Staff Scheduling Agent Report ({suggestions.shift_date})</strong>
            <Button variant="ghost" size="xs" onClick={() => setSuggestions(null)}>Dismiss</Button>
          </div>
          <p>On-duty staff: {suggestions.on_duty_count} • Nursing on-duty: {suggestions.nursing_on_duty?.length || 0} • Conflicts: {suggestions.conflicts?.length || 0}</p>
          {suggestions.conflicts?.map((c, idx) => (
            <p key={idx} className="text-amber-800 font-semibold">⚠ {c}</p>
          ))}
          {suggestions.replacement_suggestions?.length > 0 && (
            <div className="pt-2 space-y-1.5 border-t border-teal-200">
              <p className="font-bold text-navy-900">Recommended Shift Replacements:</p>
              {suggestions.replacement_suggestions.map((rep) => (
                <div key={rep.shift_id} className="flex flex-wrap items-center justify-between gap-2 bg-white p-2.5 rounded-xl border border-teal-100">
                  <span>
                    Replace absent <strong>{rep.absent_staff_name}</strong> ({rep.shift_type}) with <strong>{rep.replacement_staff_name}</strong> (load: {rep.replacement_load})
                  </span>
                  {canSchedule && (
                    <Button variant="teal" size="xs" onClick={() => applyReplacement(rep)}>
                      Apply Replacement
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
          {suggestions.workload_redistribution?.length > 0 && (
            <div className="pt-2 space-y-1.5 border-t border-teal-200">
              <p className="font-bold text-navy-900">Workload Redistribution Suggestions:</p>
              {suggestions.workload_redistribution.map((w, idx) => (
                <div key={idx} className="flex flex-wrap items-center justify-between gap-2 bg-white p-2.5 rounded-xl border border-teal-100">
                  <span>
                    Move tasks from <strong>{w.from_staff_name}</strong> ({w.from_tasks}) → <strong>{w.to_staff_name}</strong> ({w.to_tasks})
                  </span>
                  {canSchedule && (
                    <Button variant="primary" size="xs" onClick={() => applyRedistribution(w)}>
                      Redistribute Tasks
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <DataTable columns={shiftCols} data={data.shifts} loading={loading} searchPlaceholder="Search shifts..." />

      <Modal isOpen={shiftModal} onClose={() => setShiftModal(false)} title="Schedule Staff Shift" size="sm">
        <form onSubmit={handleScheduleShift} className="space-y-4">
          <SelectField
            label="Staff Member"
            value={shiftForm.staff_id}
            onChange={(e) => setShiftForm({ ...shiftForm, staff_id: e.target.value })}
            options={data.staff.map((s) => ({
              value: s.id,
              label: `${s.full_name} (${s.designation}) — ${s.effective_label || s.availability_status}`,
            }))}
          />
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Date" type="date" required value={shiftForm.shift_date} onChange={(e) => setShiftForm({ ...shiftForm, shift_date: e.target.value })} />
            <SelectField
              label="Shift Type"
              value={shiftForm.shift_type}
              onChange={(e) => {
                const st = e.target.value;
                const preset = SHIFT_PRESETS[st];
                setShiftForm({
                  ...shiftForm,
                  shift_type: st,
                  ...(preset ? preset : {}),
                });
              }}
              options={[
                { value: 'morning', label: 'Morning (08:00-16:00)' },
                { value: 'evening', label: 'Evening (14:00-22:00)' },
                { value: 'night', label: 'Night (22:00-06:00)' },
                { value: 'custom', label: 'Custom Hours' },
              ]}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <InputField
              label="Start Time"
              type="time"
              required
              value={shiftForm.start_time}
              onChange={(e) => setShiftForm({ ...shiftForm, start_time: e.target.value })}
            />
            <InputField
              label="End Time"
              type="time"
              required
              value={shiftForm.end_time}
              onChange={(e) => setShiftForm({ ...shiftForm, end_time: e.target.value })}
            />
          </div>
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setShiftModal(false)}>Cancel</Button>
            <Button type="submit" variant="teal" size="sm">Schedule Shift</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
