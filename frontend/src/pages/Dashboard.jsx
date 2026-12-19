import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users, CalendarClock, Stethoscope, BedDouble, FlaskConical,
  Pill, Ambulance, Bot, AlertTriangle, Clock, ArrowRight, ShieldCheck,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { canAccessRoute } from '../utils/roles';
import StatCard from '../components/common/StatCard';
import StatusBadge from '../components/common/StatusBadge';
import Button from '../components/common/Button';
import { BarChartCard, DonutChartCard } from '../components/charts/Charts';

export default function Dashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const loadSummary = () => {
      api
        .get('/dashboard/summary')
        .then((res) => {
          if (active) setData(res.data);
        })
        .catch(() => {})
        .finally(() => {
          if (active) setLoading(false);
        });
    };
    loadSummary();
    const timer = setInterval(loadSummary, 30000);
    const onRefresh = () => loadSummary();
    window.addEventListener('mediops:notification', onRefresh);
    window.addEventListener('focus', onRefresh);
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener('mediops:notification', onRefresh);
      window.removeEventListener('focus', onRefresh);
    };
  }, []);

  if (loading) {
    return (
      <div className="p-12 text-center text-sm text-slate-500">
        <div className="w-7 h-7 border-2 border-teal-600 border-t-transparent rounded-full animate-spin mx-auto mb-2" />
        Loading hospital operations dashboard...
      </div>
    );
  }

  const stats = data?.summary || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-xl sm:text-2xl font-bold text-navy-950">Hospital Operations Overview</h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
              Synthetic Sample Data
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Signed in as <strong className="text-navy-900">{user?.full_name}</strong> ({user?.role})
          </p>
        </div>
        {canAccessRoute(user?.role, 'ai-supervisor') && (
          <Button
            variant="teal"
            icon={Bot}
            onClick={() => navigate('/ai-supervisor')}
          >
            Launch AI Supervisor
            <ArrowRight className="w-4 h-4" />
          </Button>
        )}
      </div>

      {/* Primary KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Patients"
          value={stats.total_patients ?? 0}
          subtitle={`${stats.active_patients ?? 0} active • ${stats.admitted_patients ?? 0} admitted`}
          icon={Users}
          tone="navy"
          onClick={canAccessRoute(user?.role, 'patients') ? () => navigate('/patients') : undefined}
        />
        <StatCard
          title="Today's Appointments"
          value={stats.todays_appointments ?? 0}
          subtitle={`${stats.pending_follow_ups ?? 0} follow-ups scheduled`}
          icon={CalendarClock}
          tone="teal"
          onClick={canAccessRoute(user?.role, 'appointments') ? () => navigate('/appointments') : undefined}
        />
        <StatCard
          title="Available Doctors"
          value={stats.available_doctors ?? 0}
          subtitle="Consultants on duty"
          icon={Stethoscope}
          tone="green"
          onClick={canAccessRoute(user?.role, 'doctors') ? () => navigate('/doctors') : undefined}
        />
        <StatCard
          title="Available Staff"
          value={stats.available_staff ?? 0}
          subtitle={`${stats.total_active_staff ?? 0} total • ${stats.unavailable_staff ?? 0} unavailable`}
          icon={Users}
          tone="green"
          onClick={canAccessRoute(user?.role, 'staff') ? () => navigate('/staff') : undefined}
        />
        <StatCard
          title="Available Beds & ICU"
          value={stats.available_beds ?? 0}
          subtitle={`${stats.icu_available ?? 0} ICU free • ${stats.occupied_beds ?? 0} occupied`}
          icon={BedDouble}
          tone="teal"
          onClick={canAccessRoute(user?.role, 'beds') ? () => navigate('/beds') : undefined}
        />
        <StatCard
          title="Pending Lab Queue"
          value={stats.pending_lab_requests ?? 0}
          subtitle={`${stats.equipment_alerts ?? 0} equipment alert(s)`}
          icon={FlaskConical}
          tone="amber"
          onClick={canAccessRoute(user?.role, 'laboratory') ? () => navigate('/laboratory') : undefined}
        />
        <StatCard
          title="Low Stock Medicines"
          value={stats.low_stock_medicines ?? 0}
          subtitle="Below reorder threshold"
          icon={Pill}
          tone="red"
          onClick={canAccessRoute(user?.role, 'pharmacy') ? () => navigate('/pharmacy') : undefined}
        />
        <StatCard
          title="Pending Discharges"
          value={stats.pending_discharges ?? 0}
          subtitle={`${stats.ready_for_discharge_count ?? 0} doctor approved • ${stats.discharge_pending_approval_count ?? 0} awaiting doctor`}
          icon={BedDouble}
          tone="navy"
          onClick={canAccessRoute(user?.role, 'discharge') ? () => navigate('/discharge') : undefined}
        />
        <StatCard
          title="AI Approvals & Fleet"
          value={stats.pending_ai_approvals ?? 0}
          subtitle={`${stats.available_ambulances ?? 0} ambulances ready`}
          icon={Ambulance}
          tone="green"
          onClick={canAccessRoute(user?.role, 'ai-supervisor') ? () => navigate('/ai-supervisor') : undefined}
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <BarChartCard
          title="Patient Admissions by Department"
          subtitle="Active & recent synthetic visit distribution"
          data={data?.admission_chart || []}
        />
        <BarChartCard
          title="Appointment Overview"
          subtitle="Appointments grouped by status"
          data={data?.appointment_overview || []}
          barColor="#0d9488"
          accentColor="#0f2942"
        />
        <DonutChartCard
          title="Bed Occupancy Breakdown"
          subtitle="Real-time capacity across hospital wards"
          segments={[
            { label: 'Occupied', value: stats.occupied_beds ?? 0, color: '#0f2942' },
            { label: 'Available', value: stats.available_beds ?? 0, color: '#0d9488' },
            { label: 'Maintenance', value: stats.maintenance_beds ?? 0, color: '#d97706' },
          ]}
        />
      </div>

      {/* Alerts & Pharmacy Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Bot className="w-5 h-5 text-teal-600" />
              <h3 className="text-sm font-bold text-navy-950">AI Operational Alerts & Pending Approvals</h3>
            </div>
            {canAccessRoute(user?.role, 'ai-supervisor') && (
              <Button variant="soft" size="xs" onClick={() => navigate('/ai-supervisor')}>
                Open Supervisor
              </Button>
            )}
          </div>
          <div className="divide-y divide-slate-100">
            {(data?.ai_alerts || []).length === 0 ? (
              <p className="p-6 text-xs text-slate-500 text-center">No active AI operational alerts.</p>
            ) : (
              data.ai_alerts.map((alert, i) => (
                <div key={i} className="p-4 flex items-start justify-between gap-3 hover:bg-slate-50/60">
                  <div className="flex items-start gap-2.5">
                    <ShieldCheck className="w-4 h-4 text-teal-600 mt-0.5 shrink-0" />
                    <div>
                      <p className="text-sm font-semibold text-navy-950">{alert.title}</p>
                      <p className="text-xs text-slate-600 mt-0.5">{alert.description}</p>
                    </div>
                  </div>
                  <StatusBadge status={alert.status || 'pending'} />
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-amber-600" />
              <h3 className="text-sm font-bold text-navy-950">Pharmacy Stock & Expiry Alerts</h3>
            </div>
            {canAccessRoute(user?.role, 'pharmacy') && (
              <Button variant="outline" size="xs" onClick={() => navigate('/pharmacy')}>
                Manage Inventory
              </Button>
            )}
          </div>
          <div className="divide-y divide-slate-100">
            {(data?.pharmacy_alerts || []).length === 0 ? (
              <p className="p-6 text-xs text-slate-500 text-center">All pharmacy batches are within healthy levels.</p>
            ) : (
              data.pharmacy_alerts.map((item, i) => (
                <div key={i} className="p-4 flex items-center justify-between gap-3 hover:bg-slate-50/60">
                  <div>
                    <p className="text-sm font-semibold text-navy-950">{item.medicine_name}</p>
                    <p className="text-xs text-slate-500">
                      Batch {item.batch_number} • Qty: {item.quantity} • Exp: {item.expiry_date}
                    </p>
                  </div>
                  <StatusBadge status={item.alert_type} />
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Recent Activities */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 bg-slate-50/70 flex items-center gap-2">
          <Clock className="w-5 h-5 text-navy-800" />
          <h3 className="text-sm font-bold text-navy-950">Recent Hospital Activities</h3>
        </div>
        <div className="divide-y divide-slate-100">
          {(data?.recent_activities || []).length === 0 ? (
            <p className="p-6 text-xs text-slate-500 text-center">No recent audit activities recorded.</p>
          ) : (
            data.recent_activities.map((act, i) => (
              <div key={i} className="px-5 py-3.5 flex items-center justify-between gap-4 text-xs hover:bg-slate-50/60">
                <div>
                  <span className="font-bold text-navy-900">{act.action}</span>{' '}
                  <span className="text-slate-600">— {act.details}</span>
                </div>
                <span className="text-slate-400 shrink-0">
                  {act.created_at ? new Date(act.created_at).toLocaleString() : ''}
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
