import React, { useEffect, useState, useCallback } from 'react';
import { useOutletContext } from 'react-router-dom';
import { Bell, CheckCheck, Eye, MailOpen, Mail } from 'lucide-react';
import api from '../../services/api';
import { useToast } from '../../context/ToastContext';
import StatusBadge from '../../components/common/StatusBadge';
import Button from '../../components/common/Button';
import Modal from '../../components/common/Modal';

export default function PatientNotifications() {
  const { addToast } = useToast();
  const outletCtx = useOutletContext() || {};
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [readFilter, setReadFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [selected, setSelected] = useState(null);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/notifications/my');
      setItems(data || []);
    } catch (err) {
      addToast(err, 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadNotifications();
    const onLive = () => {
      loadNotifications();
    };
    window.addEventListener('mediops:notification', onLive);
    return () => window.removeEventListener('mediops:notification', onLive);
  }, [loadNotifications]);

  const toggleRead = async (notif, nextRead) => {
    try {
      const url = nextRead ? `/notifications/${notif.id}/read` : `/notifications/${notif.id}/unread`;
      await api.patch(url);
      addToast(nextRead ? 'Marked as read.' : 'Marked as unread.', 'success');
      if (selected?.id === notif.id) {
        setSelected((s) => (s ? { ...s, is_read: nextRead } : s));
      }
      loadNotifications();
      outletCtx.refreshNotifications?.();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const openDetail = async (notif) => {
    setSelected(notif);
    if (!notif.is_read) {
      try {
        await api.patch(`/notifications/${notif.id}/read`);
        loadNotifications();
        outletCtx.refreshNotifications?.();
      } catch {
        // ignore background read failure
      }
    }
  };

  const markAllRead = async () => {
    try {
      await api.patch('/notifications/mark-all-read');
      addToast('All notifications marked as read.', 'success');
      loadNotifications();
      outletCtx.refreshNotifications?.();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const unreadCount = items.filter((n) => !n.is_read).length;
  const categories = Array.from(new Set(items.map((n) => n.notification_type).filter(Boolean)));
  const filtered = items.filter((n) => {
    if (readFilter === 'unread' && n.is_read) return false;
    if (readFilter === 'read' && !n.is_read) return false;
    if (categoryFilter !== 'all' && n.notification_type !== categoryFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold text-navy-950">My Hospital Notifications</h1>
            {unreadCount > 0 && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-red-100 text-red-700 border border-red-200">
                {unreadCount} unread
              </span>
            )}
          </div>
          <p className="text-sm text-slate-500">
            Internal hospital updates for your appointments, test reports, admissions, billing, and announcements.
          </p>
        </div>
        <Button variant="primary" icon={CheckCheck} onClick={markAllRead} disabled={unreadCount === 0}>
          Mark All as Read ({unreadCount})
        </Button>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs flex flex-wrap items-center justify-between gap-3">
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
                readFilter === tab.key ? 'bg-navy-900 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="px-3 py-1.5 text-xs bg-white border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
        >
          <option value="all">All Categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden divide-y divide-slate-200">
        {loading ? (
          <p className="p-10 text-center text-sm text-slate-500">Loading your notifications...</p>
        ) : filtered.length === 0 ? (
          <div className="p-12 text-center space-y-2">
            <div className="w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center mx-auto">
              <Bell className="w-6 h-6" />
            </div>
            <p className="text-sm font-semibold text-slate-700">No notifications yet</p>
            <p className="text-xs text-slate-500">You will see updates from MEDIOPS doctors, laboratory, billing, and administration here.</p>
          </div>
        ) : (
          filtered.map((n) => (
            <div
              key={n.id}
              className={`p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-l-4 transition-colors ${
                n.severity === 'critical'
                  ? 'border-l-red-600'
                  : n.severity === 'warning'
                  ? 'border-l-amber-500'
                  : 'border-l-teal-600'
              } ${n.is_read ? 'bg-white' : 'bg-sky-50/50'}`}
            >
              <div
                className="space-y-1 min-w-0 flex-1 cursor-pointer"
                onClick={() => openDetail(n)}
              >
                <div className="flex items-center gap-2 flex-wrap">
                  {!n.is_read && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-teal-600 text-white">
                      <span className="w-1.5 h-1.5 rounded-full bg-white" /> Unread
                    </span>
                  )}
                  <h3 className="text-sm font-bold text-navy-950">{n.title}</h3>
                  <StatusBadge status={n.severity || 'normal'} />
                  <span className="text-[11px] font-medium px-2 py-0.5 rounded-md bg-slate-100 text-slate-600">
                    {n.notification_type}
                  </span>
                </div>
                <p className="text-sm text-slate-600 line-clamp-2">{n.message}</p>
                <p className="text-xs text-slate-400">
                  {n.created_at ? new Date(n.created_at).toLocaleString() : 'Just now'}
                  {n.read_at ? ` • Read ${new Date(n.read_at).toLocaleString()}` : ''}
                </p>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <Button variant="outline" size="xs" icon={Eye} onClick={() => openDetail(n)}>
                  View
                </Button>
                {n.is_read ? (
                  <Button variant="soft" size="xs" icon={Mail} onClick={() => toggleRead(n, false)}>
                    Mark Unread
                  </Button>
                ) : (
                  <Button variant="teal" size="xs" icon={MailOpen} onClick={() => toggleRead(n, true)}>
                    Mark Read
                  </Button>
                )}
              </div>
            </div>
          ))
        )}
      </div>

      <Modal
        isOpen={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected?.title || 'Notification Details'}
        size="md"
      >
        {selected && (
          <div className="space-y-4">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-xs font-semibold">
                {selected.notification_type}
              </span>
              <StatusBadge status={selected.severity || 'normal'} />
              <StatusBadge status={selected.is_read ? 'completed' : 'pending'} label={selected.is_read ? 'Read' : 'Unread'} />
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-700 leading-relaxed whitespace-pre-line">
              {selected.message}
            </div>

            <div className="text-xs text-slate-500 space-y-1">
              <p><strong>Received:</strong> {selected.created_at ? new Date(selected.created_at).toLocaleString() : '—'}</p>
              {selected.reference_id && <p><strong>Reference ID:</strong> {selected.reference_id}</p>}
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <Button
                variant="soft"
                size="sm"
                icon={selected.is_read ? Mail : MailOpen}
                onClick={() => toggleRead(selected, !selected.is_read)}
              >
                {selected.is_read ? 'Mark as Unread' : 'Mark as Read'}
              </Button>
              <Button variant="primary" size="sm" onClick={() => setSelected(null)}>
                Close
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
