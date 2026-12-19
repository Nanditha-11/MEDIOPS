import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { Bell, CheckCheck, Send, Stethoscope } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import NotificationPanel from '../components/common/NotificationPanel';
import FilterControls from '../components/common/FilterControls';
import Button from '../components/common/Button';

export default function Notifications() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const outletCtx = useOutletContext() || {};
  const [items, setItems] = useState([]);
  const [category, setCategory] = useState('all');
  const [readFilter, setReadFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const canSendPatientNotifs = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/notifications');
      setItems(data);
    } catch {
      addToast('Failed to load notifications.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
    const onLive = () => loadData();
    window.addEventListener('mediops:notification', onLive);
    return () => window.removeEventListener('mediops:notification', onLive);
  }, [loadData]);

  const markRead = async (id) => {
    try {
      await api.patch(`/notifications/${id}/read`);
      addToast('Notification marked as read.', 'success');
      loadData();
      outletCtx.refreshNotifications?.();
    } catch {
      addToast('Could not mark notification read.', 'error');
    }
  };

  const markAllRead = async () => {
    try {
      await api.patch('/notifications/mark-all-read');
      addToast('All notifications marked as read.', 'success');
      loadData();
      outletCtx.refreshNotifications?.();
    } catch {
      addToast('Failed to mark all as read.', 'error');
    }
  };

  const unreadCount = items.filter((n) => !n.is_read).length;
  const filtered = items.filter((n) => {
    if (category !== 'all' && n.category !== category) return false;
    if (readFilter === 'unread' && n.is_read) return false;
    if (readFilter === 'read' && !n.is_read) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Notifications & Operational Alerts</h1>
          <p className="text-sm text-slate-500">
            Clear real-time visibility into appointment reminders, bed/doctor alerts, lab delays, pharmacy stock, and AI approvals.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {user?.role === ROLES.ADMIN && (
            <Button variant="soft" icon={Stethoscope} onClick={() => navigate('/staff')}>
              Review Staff &amp; Doctor Approvals
            </Button>
          )}
          {[ROLES.ADMIN, ROLES.HOSPITAL_MANAGER, ROLES.RECEPTIONIST].includes(user?.role) && (
            <Button variant="softAmber" onClick={() => navigate('/complaints')}>
              Patient Complaints
            </Button>
          )}
          {canSendPatientNotifs && (
            <Button variant="teal" icon={Send} onClick={() => navigate('/admin-notifications')}>
              Send Patient Notifications
            </Button>
          )}
          <Button
            variant="primary"
            icon={CheckCheck}
            onClick={markAllRead}
            disabled={unreadCount === 0}
          >
            Mark All Read ({unreadCount})
          </Button>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          {[
            { key: 'all', label: `All (${items.length})` },
            { key: 'unread', label: `Unread (${unreadCount})` },
            { key: 'read', label: `Read (${items.length - unreadCount})` },
          ].map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setReadFilter(tab.key)}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
                readFilter === tab.key
                  ? 'bg-navy-900 text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-3">
          <FilterControls
            filters={[
              {
                key: 'category',
                label: 'Category',
                value: category,
                onChange: setCategory,
                options: [
                  { value: 'all', label: 'All Categories' },
                  { value: 'ai_approval', label: 'AI Approvals' },
                  { value: 'pharmacy', label: 'Pharmacy' },
                  { value: 'laboratory', label: 'Laboratory' },
                  { value: 'complaint', label: 'Patient Complaints' },
                  { value: 'triage', label: 'Triage' },
                  { value: 'bed', label: 'Beds' },
                  { value: 'doctor', label: 'Doctors' },
                  { value: 'appointment', label: 'Appointments' },
                  { value: 'ambulance', label: 'Ambulance' },
                ],
              },
            ]}
          />
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-500">Loading notifications...</p>
        ) : (
          <NotificationPanel notifications={filtered} onMarkRead={markRead} />
        )}
      </div>
    </div>
  );
}
