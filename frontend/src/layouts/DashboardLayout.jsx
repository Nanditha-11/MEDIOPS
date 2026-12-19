import React, { useEffect, useState, useCallback } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import Sidebar, { NAV_ITEMS } from '../components/layout/Sidebar';
import Navbar from '../components/layout/Navbar';
import ErrorBoundary from '../components/common/ErrorBoundary';
import RoleChatbotWidget from '../components/common/RoleChatbotWidget';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import api from '../services/api';

export default function DashboardLayout() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [recentNotifications, setRecentNotifications] = useState([]);
  const location = useLocation();
  const isPatient = user?.role === ROLES.PATIENT;

  const currentItem =
    NAV_ITEMS.find((i) => i.path === location.pathname) ||
    NAV_ITEMS.find((i) => i.path !== '/dashboard' && i.path !== '/portal' && location.pathname.startsWith(i.path));
  const pageTitle = currentItem?.label || 'MEDIOPS';

  const fetchNotifications = useCallback(async () => {
    try {
      const listEndpoint = isPatient ? '/notifications/my' : '/notifications';
      const [cntRes, listRes] = await Promise.all([
        api.get('/notifications/unread-count'),
        api.get(listEndpoint),
      ]);
      setUnreadCount(cntRes.data.unread_count || 0);
      setRecentNotifications(listRes.data || []);
    } catch {
      // ignore transient network errors
    }
  }, [isPatient]);

  useEffect(() => {
    fetchNotifications();
    const timer = setInterval(fetchNotifications, 20000);
    return () => clearInterval(timer);
  }, [fetchNotifications, location.pathname]);

  useEffect(() => {
    const token = localStorage.getItem('mediops_token') || sessionStorage.getItem('mediops_token');
    if (!token) return undefined;

    let ws;
    let reconnectTimer;
    let closed = false;

    const connectWs = () => {
      if (closed) return;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${proto}//${window.location.host}/api/ws/notifications?token=${encodeURIComponent(token)}`;
      try {
        ws = new WebSocket(wsUrl);
        ws.onmessage = (event) => {
          try {
            const payload = JSON.parse(event.data);
            if (payload?.event === 'new_notification' && payload.notification) {
              fetchNotifications();
              addToast(`${payload.notification.title}: ${payload.notification.message}`, 'info', 5500);
              window.dispatchEvent(new CustomEvent('mediops:notification', { detail: payload.notification }));
            }
          } catch {
            // ignore malformed socket frame
          }
        };
        ws.onclose = () => {
          if (!closed) {
            reconnectTimer = setTimeout(connectWs, 5000);
          }
        };
      } catch {
        // fallback polling remains active
      }
    };

    connectWs();
    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws && ws.readyState <= 1) ws.close();
    };
  }, [fetchNotifications, addToast]);

  const handleMarkRead = async (id) => {
    try {
      await api.patch(`/notifications/${id}/read`);
      fetchNotifications();
      window.dispatchEvent(new CustomEvent('mediops:notification'));
    } catch {
      // ignore
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await api.patch('/notifications/mark-all-read');
      fetchNotifications();
      window.dispatchEvent(new CustomEvent('mediops:notification'));
    } catch {
      // ignore
    }
  };

  return (
    <div className="min-h-screen bg-[#F1F5F9] flex">
      <Sidebar
        role={user?.role}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        unreadCount={unreadCount}
      />

      <div className="flex-1 lg:pl-64 flex flex-col min-w-0">
        <Navbar
          onMenuClick={() => setSidebarOpen(true)}
          pageTitle={pageTitle}
          unreadCount={unreadCount}
          recentNotifications={recentNotifications}
          onMarkRead={handleMarkRead}
          onMarkAllRead={handleMarkAllRead}
        />

        <main className="flex-1 p-5 lg:p-7 max-w-[1600px] w-full mx-auto">
          <ErrorBoundary>
            <Outlet context={{ refreshNotifications: fetchNotifications }} />
          </ErrorBoundary>
        </main>
      </div>
      <RoleChatbotWidget />
    </div>
  );
}
