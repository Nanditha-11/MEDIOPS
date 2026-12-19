import React, { useEffect, useState, useCallback } from 'react';
import {
  Send, Users, UserCheck, Megaphone, Search, Eye, Archive, Trash2,
  CheckCircle2, Clock, Bell, X, Filter, RotateCcw,
} from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import { useAuth } from '../context/AuthContext';
import { ROLES } from '../utils/roles';
import StatCard from '../components/common/StatCard';
import StatusBadge from '../components/common/StatusBadge';
import Button from '../components/common/Button';
import Modal from '../components/common/Modal';
import ConfirmDialog from '../components/common/ConfirmDialog';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

const CATEGORIES = [
  'General Announcement',
  'Appointment',
  'Diagnostic Report',
  'Admission',
  'Bed Allocation',
  'Pharmacy',
  'Billing',
  'Discharge',
  'Follow-up',
  'Hospital Emergency',
];

const INITIAL_FORM = {
  title: '',
  message: '',
  notification_type: 'General Announcement',
  severity: 'normal',
};

export default function AdminNotifications() {
  const { user } = useAuth();
  const { addToast } = useToast();

  const [recipientMode, setRecipientMode] = useState('single'); // single | multiple | all
  const [patientQuery, setPatientQuery] = useState('');
  const [patients, setPatients] = useState([]);
  const [selectedPatientIds, setSelectedPatientIds] = useState([]);
  const [form, setForm] = useState(INITIAL_FORM);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [sending, setSending] = useState(false);

  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [filters, setFilters] = useState({
    search: '',
    category: 'all',
    date_from: '',
    date_to: '',
    include_archived: false,
  });
  const [confirmAction, setConfirmAction] = useState(null); // { type: 'delete' | 'archive', item }

  const canManage = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadPatients = useCallback(async (search = '') => {
    try {
      const { data } = await api.get('/notifications/admin/patients', {
        params: search ? { search } : undefined,
      });
      setPatients(data || []);
    } catch (err) {
      addToast(err, 'error');
    }
  }, [addToast]);

  const loadHistory = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const params = {};
      if (filters.search.trim()) params.search = filters.search.trim();
      if (filters.category !== 'all') params.category = filters.category;
      if (filters.date_from) params.date_from = filters.date_from;
      if (filters.date_to) params.date_to = filters.date_to;
      if (filters.include_archived) params.include_archived = true;
      const { data } = await api.get('/notifications/admin', { params });
      setHistory(data || []);
    } catch (err) {
      addToast(err, 'error');
    } finally {
      setLoadingHistory(false);
    }
  }, [filters, addToast]);

  useEffect(() => {
    loadPatients('');
  }, [loadPatients]);

  useEffect(() => {
    const t = setTimeout(() => {
      loadPatients(patientQuery);
    }, 250);
    return () => clearTimeout(t);
  }, [patientQuery, loadPatients]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const togglePatientSelection = (id) => {
    if (recipientMode === 'single') {
      setSelectedPatientIds([id]);
    } else {
      setSelectedPatientIds((prev) =>
        prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
      );
    }
  };

  const handleModeChange = (mode) => {
    setRecipientMode(mode);
    if (mode === 'single' && selectedPatientIds.length > 1) {
      setSelectedPatientIds([selectedPatientIds[0]]);
    }
  };

  const resetForm = () => {
    setForm(INITIAL_FORM);
    setSelectedPatientIds([]);
    setPreviewOpen(false);
  };

  const validateComposer = () => {
    if (!form.title.trim() || form.title.trim().length < 2) {
      addToast('Notification title must be at least 2 characters.', 'error');
      return false;
    }
    if (!form.message.trim() || form.message.trim().length < 3) {
      addToast('Notification message must be at least 3 characters.', 'error');
      return false;
    }
    if (recipientMode !== 'all' && selectedPatientIds.length === 0) {
      addToast('Please select at least one recipient patient.', 'error');
      return false;
    }
    return true;
  };

  const handleOpenPreview = (e) => {
    e.preventDefault();
    if (!validateComposer()) return;
    setPreviewOpen(true);
  };

  const handleSend = async (e) => {
    if (e) e.preventDefault();
    if (!validateComposer()) return;

    setSending(true);
    try {
      if (recipientMode === 'single') {
        await api.post('/notifications/send', {
          patient_id: selectedPatientIds[0],
          ...form,
          title: form.title.trim(),
          message: form.message.trim(),
        });
        addToast('Internal notification delivered to patient.', 'success');
      } else {
        const { data } = await api.post('/notifications/send-bulk', {
          patient_ids: recipientMode === 'all' ? [] : selectedPatientIds,
          send_to_all: recipientMode === 'all',
          ...form,
          title: form.title.trim(),
          message: form.message.trim(),
        });
        addToast(data.message || 'Notifications sent.', 'success');
      }
      resetForm();
      loadHistory();
    } catch (err) {
      addToast(err, 'error');
    } finally {
      setSending(false);
    }
  };

  const executeConfirmAction = async () => {
    if (!confirmAction) return;
    const { type, item } = confirmAction;
    try {
      if (type === 'delete') {
        await api.delete(`/notifications/${item.id}`);
        addToast('Notification deleted.', 'success');
      } else {
        await api.patch(`/notifications/${item.id}/archive`);
        addToast('Notification archived.', 'success');
      }
      setConfirmAction(null);
      loadHistory();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  if (!canManage) {
    return (
      <div className="bg-white rounded-2xl border border-red-200 p-8 text-center text-sm text-red-700">
        Access restricted to Hospital Administrators and Hospital Managers.
      </div>
    );
  }

  const selectedPatientsInfo = patients.filter((p) => selectedPatientIds.includes(p.id));
  const readCount = history.filter((h) => h.is_read).length;
  const unreadCount = history.filter((h) => !h.is_read).length;
  const announcementCount = history.filter(
    (h) => h.notification_type === 'General Announcement' || h.source_module === 'admin_announcement'
  ).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Admin Patient Notification Management</h1>
          <p className="text-sm text-slate-500">
            Compose and deliver internal MEDIOPS portal notifications to individual patients, selected groups, or all patients.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard title="Sent Notifications" value={history.length} subtitle="Matching current filters" icon={Bell} tone="navy" />
        <StatCard title="Delivered (Unread)" value={unreadCount} subtitle="Awaiting patient review" icon={Clock} tone="amber" />
        <StatCard title="Read by Patients" value={readCount} subtitle="Confirmed portal reads" icon={CheckCircle2} tone="green" />
        <StatCard title="Announcements" value={announcementCount} subtitle="Hospital-wide notices" icon={Megaphone} tone="teal" />
      </div>

      {/* Composer Card */}
      <form onSubmit={handleSend} className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Send className="w-5 h-5 text-teal-600" />
            <h2 className="text-base font-bold text-navy-950">Create Internal Patient Notification</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {[
              { key: 'single', label: 'Single Patient', icon: UserCheck },
              { key: 'multiple', label: 'Multiple Patients', icon: Users },
              { key: 'all', label: 'All Patients (Announcement)', icon: Megaphone },
            ].map((m) => {
              const Icon = m.icon;
              return (
                <button
                  key={m.key}
                  type="button"
                  onClick={() => handleModeChange(m.key)}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold border transition-colors ${
                    recipientMode === m.key
                      ? 'bg-navy-900 text-white border-navy-900'
                      : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" /> {m.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Recipient Selection */}
          <div className="lg:col-span-5 space-y-3">
            <label className="block text-xs font-bold uppercase tracking-wider text-slate-600">
              Recipient Selection
            </label>

            {recipientMode === 'all' ? (
              <div className="p-5 rounded-xl bg-teal-50 border border-teal-200 space-y-2">
                <p className="text-sm font-bold text-teal-900 flex items-center gap-2">
                  <Megaphone className="w-4 h-4" /> General Announcement Mode
                </p>
                <p className="text-xs text-teal-800 leading-relaxed">
                  This message will be delivered internally to all active patient accounts ({patients.length} registered patient record(s)). Avoid including individual clinical facts in general announcements.
                </p>
              </div>
            ) : (
              <div className="space-y-2.5">
                <div className="relative">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={patientQuery}
                    onChange={(e) => setPatientQuery(e.target.value)}
                    placeholder="Search patient ID (PAT-...), name, or 10-digit mobile..."
                    className="w-full pl-9 pr-3 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl focus:outline-none focus:bg-white focus:ring-2 focus:ring-teal-500"
                  />
                </div>

                {selectedPatientsInfo.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {selectedPatientsInfo.map((p) => (
                      <span
                        key={p.id}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-teal-50 text-teal-800 border border-teal-200"
                      >
                        {p.patient_code} • {p.full_name}
                        <button
                          type="button"
                          onClick={() => togglePatientSelection(p.id)}
                          className="hover:text-red-600"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <div className="max-h-64 overflow-y-auto border border-slate-200 rounded-xl divide-y divide-slate-100">
                  {patients.length === 0 ? (
                    <p className="p-4 text-center text-xs text-slate-500">No patients match your search.</p>
                  ) : (
                    patients.map((p) => {
                      const checked = selectedPatientIds.includes(p.id);
                      return (
                        <label
                          key={p.id}
                          className={`flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs cursor-pointer transition-colors ${
                            checked ? 'bg-teal-50/70' : 'hover:bg-slate-50'
                          }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <input
                              type={recipientMode === 'single' ? 'radio' : 'checkbox'}
                              name="patient_recipient"
                              checked={checked}
                              onChange={() => togglePatientSelection(p.id)}
                              className="text-teal-600 border-slate-300"
                            />
                            <div className="min-w-0">
                              <p className="font-semibold text-navy-950 truncate">
                                <span className="font-mono text-teal-700 mr-1.5">{p.patient_code}</span>
                                {p.full_name}
                              </p>
                              <p className="text-[11px] text-slate-500">
                                Mobile: {p.contact_number} {p.has_portal_account ? '• Portal Active' : '• Record Linked'}
                              </p>
                            </div>
                          </div>
                        </label>
                      );
                    })
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Notification Content */}
          <div className="lg:col-span-7 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <SelectField
                label="Notification Category"
                required
                value={form.notification_type}
                onChange={(e) => setForm({ ...form, notification_type: e.target.value })}
                options={CATEGORIES.map((c) => ({ value: c, label: c }))}
              />
              <SelectField
                label="Priority / Severity"
                value={form.severity}
                onChange={(e) => setForm({ ...form, severity: e.target.value })}
                options={[
                  { value: 'normal', label: 'Normal' },
                  { value: 'warning', label: 'Important / Warning' },
                  { value: 'critical', label: 'Urgent / Critical' },
                ]}
              />
            </div>

            <InputField
              label="Notification Title"
              required
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="e.g. Lab Report Ready for Review / Outpatient Desk Update"
            />

            <TextareaField
              label="Notification Message"
              required
              rows={4}
              value={form.message}
              onChange={(e) => setForm({ ...form, message: e.target.value })}
              placeholder="Write clear instructions or update for the patient's MEDIOPS portal..."
            />

            <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2 border-t border-slate-100">
              <Button type="button" variant="outline" icon={RotateCcw} onClick={resetForm}>
                Cancel
              </Button>
              <Button type="button" variant="soft" icon={Eye} onClick={handleOpenPreview}>
                Preview Notification
              </Button>
              <Button type="submit" variant="primary" icon={Send} loading={sending}>
                Send Notification
              </Button>
            </div>
          </div>
        </div>
      </form>

      {/* History & Filters */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50/70 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h2 className="text-base font-bold text-navy-950 flex items-center gap-2">
              <Filter className="w-4 h-4 text-teal-600" /> Sent Patient Notification History
            </h2>
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-600 cursor-pointer">
              <input
                type="checkbox"
                checked={filters.include_archived}
                onChange={(e) => setFilters({ ...filters, include_archived: e.target.checked })}
                className="rounded border-slate-300 text-teal-600"
              />
              Show Archived
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              type="text"
              value={filters.search}
              onChange={(e) => setFilters({ ...filters, search: e.target.value })}
              placeholder="Filter by recipient, ID, phone, or title..."
              className="px-3 py-2 text-xs bg-white border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <select
              value={filters.category}
              onChange={(e) => setFilters({ ...filters, category: e.target.value })}
              className="px-3 py-2 text-xs bg-white border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="all">All Categories</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <input
              type="date"
              value={filters.date_from}
              onChange={(e) => setFilters({ ...filters, date_from: e.target.value })}
              className="px-3 py-2 text-xs bg-white border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              title="From date"
            />
            <input
              type="date"
              value={filters.date_to}
              onChange={(e) => setFilters({ ...filters, date_to: e.target.value })}
              className="px-3 py-2 text-xs bg-white border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              title="To date"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          {loadingHistory ? (
            <p className="p-8 text-center text-sm text-slate-500">Loading sent notification history...</p>
          ) : history.length === 0 ? (
            <p className="p-10 text-center text-sm text-slate-500">No sent patient notifications match the current filters.</p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-500 uppercase">
                  <th className="py-3 px-4">Recipient</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Title & Message</th>
                  <th className="py-3 px-4">Delivery Status</th>
                  <th className="py-3 px-4">Sent By & Date</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.map((item) => (
                  <tr key={item.id} className={item.is_archived ? 'bg-slate-50/70 opacity-75' : 'hover:bg-slate-50'}>
                    <td className="py-3 px-4">
                      <p className="font-mono font-bold text-teal-700">{item.patient_code || '—'}</p>
                      <p className="font-semibold text-navy-950">{item.patient_name || 'Unknown'}</p>
                      <p className="text-[11px] text-slate-500">{item.patient_phone}</p>
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-block px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-semibold">
                        {item.notification_type}
                      </span>
                      <div className="mt-1">
                        <StatusBadge status={item.severity} />
                      </div>
                    </td>
                    <td className="py-3 px-4 max-w-xs">
                      <p className="font-bold text-navy-950">{item.title}</p>
                      <p className="text-slate-600 line-clamp-2 mt-0.5">{item.message}</p>
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={item.is_read ? 'completed' : 'pending'} label={item.is_read ? 'Read' : 'Delivered (Unread)'} />
                      {item.read_at && (
                        <p className="text-[11px] text-slate-400 mt-1">
                          Read: {new Date(item.read_at).toLocaleString()}
                        </p>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-600">
                      <p className="font-medium text-navy-900">{item.sender_name}</p>
                      <p className="text-[11px] text-slate-400">
                        {item.created_at ? new Date(item.created_at).toLocaleString() : '—'}
                      </p>
                    </td>
                    <td className="py-3 px-4 text-right space-x-1.5 whitespace-nowrap">
                      {!item.is_archived && (
                        <Button
                          variant="outline"
                          size="xs"
                          icon={Archive}
                          onClick={() => setConfirmAction({ type: 'archive', item })}
                        >
                          Archive
                        </Button>
                      )}
                      <Button
                        variant="softDanger"
                        size="xs"
                        icon={Trash2}
                        onClick={() => setConfirmAction({ type: 'delete', item })}
                      >
                        Delete
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Preview Modal */}
      <Modal isOpen={previewOpen} onClose={() => setPreviewOpen(false)} title="Preview Patient Notification" size="md">
        <div className="space-y-4">
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1.5">
            <p>
              <strong>Target:</strong>{' '}
              {recipientMode === 'all'
                ? `All Active Patients (${patients.length})`
                : `${selectedPatientsInfo.length} Selected Patient(s): ${selectedPatientsInfo.map((p) => `${p.full_name} (${p.patient_code})`).join(', ')}`}
            </p>
            <p><strong>Category:</strong> {form.notification_type}</p>
            <p><strong>Severity:</strong> {form.severity}</p>
          </div>

          <div className="p-5 rounded-2xl border-l-4 border-l-teal-600 border border-slate-200 bg-white shadow-xs space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-bold text-navy-950">{form.title}</span>
              <StatusBadge status={form.severity} />
            </div>
            <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-line">{form.message}</p>
            <p className="text-[11px] text-slate-400">MEDIOPS Internal Patient Portal Notification</p>
          </div>

          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setPreviewOpen(false)}>Edit</Button>
            <Button variant="primary" size="sm" icon={Send} loading={sending} onClick={() => handleSend()}>
              Confirm & Send
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        isOpen={Boolean(confirmAction)}
        onClose={() => setConfirmAction(null)}
        onConfirm={executeConfirmAction}
        title={confirmAction?.type === 'delete' ? 'Delete Notification?' : 'Archive Notification?'}
        message={
          confirmAction?.type === 'delete'
            ? `Permanently delete "${confirmAction?.item?.title}"? This action is recorded in the audit log.`
            : `Archive "${confirmAction?.item?.title}" so it no longer appears in the active patient inbox?`
        }
        confirmText={confirmAction?.type === 'delete' ? 'Delete' : 'Archive'}
        variant={confirmAction?.type === 'delete' ? 'danger' : 'primary'}
      />
    </div>
  );
}
