import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import {
  BedDouble, Stethoscope, FlaskConical, Pill, Receipt, CalendarClock, ShieldCheck, ArrowRight,
  Bell, CheckCheck, MailOpen, Mail,
} from 'lucide-react';
import api from '../../services/api';
import { usePatientPortal } from '../../hooks/usePatientPortal';
import { useToast } from '../../context/ToastContext';
import StatCard from '../../components/common/StatCard';
import StatusBadge from '../../components/common/StatusBadge';
import Button from '../../components/common/Button';
import Modal from '../../components/common/Modal';

export default function PatientPortalOverview() {
  const { record, loading, error } = usePatientPortal();
  const { addToast } = useToast();
  const outletCtx = useOutletContext() || {};
  const navigate = useNavigate();

  const [notifications, setNotifications] = useState([]);
  const [selectedNotif, setSelectedNotif] = useState(null);

  const loadNotifications = useCallback(async () => {
    try {
      const { data } = await api.get('/notifications/my');
      setNotifications(data || []);
    } catch {
      // keep dashboard smooth if notifications fetch transiently fails
    }
  }, []);

  useEffect(() => {
    loadNotifications();
    const onLive = () => loadNotifications();
    window.addEventListener('mediops:notification', onLive);
    return () => window.removeEventListener('mediops:notification', onLive);
  }, [loadNotifications]);

  const handleToggleRead = async (notif, nextRead) => {
    try {
      await api.patch(`/notifications/${notif.id}/${nextRead ? 'read' : 'unread'}`);
      loadNotifications();
      outletCtx.refreshNotifications?.();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await api.patch('/notifications/mark-all-read');
      addToast('All notifications marked as read.', 'success');
      loadNotifications();
      outletCtx.refreshNotifications?.();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  if (loading) {
    return <p className="p-12 text-center text-sm text-slate-500">Loading your hospital health summary...</p>;
  }
  if (error || !record) {
    return (
      <div className="bg-white rounded-2xl border border-red-200 p-8 text-center text-sm text-red-700">
        {error || 'Patient record not found.'}
      </div>
    );
  }

  const { patient, visits, tests, medicines, bills } = record;
  const activeVisit = visits[0];
  const primaryDoctor = activeVisit?.consulted_doctors?.[0];
  const unpaidTotal = bills
    .filter((b) => b.payment_status !== 'paid')
    .reduce((sum, b) => sum + Number(b.total_amount || 0), 0);

  return (
    <div className="space-y-6">
      {/* Greeting & Demographics */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-2xl font-bold text-navy-950">Welcome, {patient.full_name}</h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-teal-50 text-teal-800 border border-teal-200">
              {patient.patient_code}
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Age {patient.age} • {patient.gender} • Blood Group: <strong>{patient.blood_group || '—'}</strong> • Insurance: <strong>{patient.insurance_provider || 'Self-Pay'}</strong>
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 px-3.5 py-2 rounded-xl font-semibold">
          <ShieldCheck className="w-4 h-4 text-emerald-600" /> Verified Patient Health Record
        </div>
      </div>

      {/* Summary KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Admission Status"
          value={activeVisit ? activeVisit.status.toUpperCase() : 'NO VISIT'}
          subtitle={activeVisit?.admitted_at ? `Admitted: ${new Date(activeVisit.admitted_at).toLocaleDateString()}` : 'No admission on file'}
          icon={CalendarClock}
          tone="navy"
          onClick={() => navigate('/portal/visits')}
        />
        <StatCard
          title="Assigned Ward & Bed"
          value={activeVisit?.bed_allocation ? activeVisit.bed_allocation.bed_number : 'Outpatient'}
          subtitle={activeVisit?.bed_allocation ? `${activeVisit.bed_allocation.ward_name} (${activeVisit.bed_allocation.floor})` : 'No inpatient bed'}
          icon={BedDouble}
          tone="teal"
          onClick={() => navigate('/portal/visits')}
        />
        <StatCard
          title="Diagnostic Tests"
          value={tests.length}
          subtitle={`${tests.filter((t) => t.status === 'completed').length} report(s) ready`}
          icon={FlaskConical}
          tone="green"
          onClick={() => navigate('/portal/tests')}
        />
        <StatCard
          title="Outstanding Bill"
          value={`₹${unpaidTotal.toFixed(2)}`}
          subtitle={`${bills.length} total invoice(s)`}
          icon={Receipt}
          tone={unpaidTotal > 0 ? 'amber' : 'green'}
          onClick={() => navigate('/portal/bills')}
        />
      </div>

      {/* Current Admission & Consulted Doctor Card */}
      {activeVisit && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
            <div>
              <h2 className="text-base font-bold text-navy-950">Current Hospital Stay & Care Summary</h2>
              <p className="text-xs text-slate-500">
                Visit {activeVisit.visit_code} • {activeVisit.department} ({activeVisit.visit_type})
              </p>
            </div>
            <StatusBadge status={activeVisit.status} />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500">Condition / Disease</p>
              <p className="font-bold text-navy-950">{activeVisit.diagnosis_summary}</p>
              <p className="text-xs text-slate-600">Chief Complaint: {activeVisit.chief_complaint}</p>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <Stethoscope className="w-3.5 h-3.5 text-teal-600" /> Consulted Doctor
              </p>
              {primaryDoctor ? (
                <>
                  <p className="font-bold text-navy-950">{primaryDoctor.doctor_name}</p>
                  <p className="text-xs text-teal-700 font-semibold">{primaryDoctor.specialization}</p>
                  <p className="text-xs text-slate-500">{primaryDoctor.qualification}</p>
                </>
              ) : (
                <p className="text-xs text-slate-500">Doctor assignment pending</p>
              )}
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500">Admission & Medicines</p>
              <p className="text-xs text-slate-700">
                <strong>Admitted:</strong> {activeVisit.admitted_at ? new Date(activeVisit.admitted_at).toLocaleString() : '—'}
              </p>
              <p className="text-xs text-slate-700">
                <strong>Active Medicines:</strong> {medicines.length} prescribed / recorded
              </p>
              <p className="text-xs text-slate-700">
                <strong>Allergies:</strong> {activeVisit.allergies || 'None recorded'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2.5 pt-2">
            <Button variant="primary" size="sm" onClick={() => navigate('/portal/visits')}>
              View Full Doctor & Admission History <ArrowRight className="w-3.5 h-3.5" />
            </Button>
            <Button variant="teal" size="sm" icon={FlaskConical} onClick={() => navigate('/portal/tests')}>
              View Test Reports ({tests.length})
            </Button>
            <Button variant="soft" size="sm" icon={Pill} onClick={() => navigate('/portal/medicines')}>
              View Medicines ({medicines.length})
            </Button>
            <Button variant="outline" size="sm" icon={Receipt} onClick={() => navigate('/portal/bills')}>
              View Bills & Receipts ({bills.length})
            </Button>
          </div>
        </div>
      )}

      {/* Patient Notifications Dashboard Section */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Bell className="w-5 h-5 text-teal-600" />
            <h2 className="text-base font-bold text-navy-950">Hospital Notifications</h2>
            {notifications.filter((n) => !n.is_read).length > 0 && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-red-100 text-red-700 border border-red-200">
                {notifications.filter((n) => !n.is_read).length} unread
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {notifications.some((n) => !n.is_read) && (
              <Button variant="soft" size="xs" icon={CheckCheck} onClick={handleMarkAllRead}>
                Mark All Read
              </Button>
            )}
            <Button variant="outline" size="xs" onClick={() => navigate('/portal/notifications')}>
              View All ({notifications.length})
            </Button>
          </div>
        </div>

        <div className="divide-y divide-slate-100">
          {notifications.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-500">
              No hospital notifications right now. Appointment updates, test alerts, and announcements will appear here.
            </div>
          ) : (
            notifications.slice(0, 5).map((n) => (
              <div
                key={n.id}
                className={`p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                  n.is_read ? 'bg-white' : 'bg-sky-50/40'
                }`}
              >
                <div
                  className="space-y-1 min-w-0 cursor-pointer flex-1"
                  onClick={() => {
                    setSelectedNotif(n);
                    if (!n.is_read) handleToggleRead(n, true);
                  }}
                >
                  <div className="flex items-center gap-2 flex-wrap">
                    {!n.is_read && <span className="w-2 h-2 rounded-full bg-teal-600 shrink-0" />}
                    <span className="text-sm font-bold text-navy-950">{n.title}</span>
                    <span className="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium">
                      {n.notification_type}
                    </span>
                    <StatusBadge status={n.severity || 'normal'} />
                  </div>
                  <p className="text-xs text-slate-600 line-clamp-2">{n.message}</p>
                  <p className="text-[11px] text-slate-400">
                    {n.created_at ? new Date(n.created_at).toLocaleString() : 'Just now'}
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <Button
                    variant="outline"
                    size="xs"
                    icon={n.is_read ? Mail : MailOpen}
                    onClick={() => handleToggleRead(n, !n.is_read)}
                  >
                    {n.is_read ? 'Mark Unread' : 'Mark Read'}
                  </Button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      <Modal
        isOpen={Boolean(selectedNotif)}
        onClose={() => setSelectedNotif(null)}
        title={selectedNotif?.title || 'Notification Details'}
        size="md"
      >
        {selectedNotif && (
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-xs font-semibold">
                {selectedNotif.notification_type}
              </span>
              <StatusBadge status={selectedNotif.severity || 'normal'} />
            </div>
            <p className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-700 whitespace-pre-line">
              {selectedNotif.message}
            </p>
            <p className="text-xs text-slate-400">
              Received: {selectedNotif.created_at ? new Date(selectedNotif.created_at).toLocaleString() : '—'}
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
