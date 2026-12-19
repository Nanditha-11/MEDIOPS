import React, { useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard, Users, Activity, Stethoscope, CalendarClock, BedDouble,
  FlaskConical, Pill, Ambulance, UserCog, FileText, BookOpenCheck,
  Receipt, BarChart3, Bot, Bell, Settings, X, ShieldCheck, UserCheck,
  History, ArrowUpDown, Navigation, CalendarCheck, Cpu, ChevronDown, HeartPulse,
  ClipboardCheck, GitBranch, Ticket, ClipboardList, LogOut,
  Droplets, Wrench, ShoppingCart, MessageSquareWarning, Star, Send, HelpCircle,
} from 'lucide-react';
import { canAccessRoute, ROLES } from '../../utils/roles';

export const NAV_ITEMS = [
  // Patient Portal Routes
  { key: 'portal-overview', label: 'My Health Summary', path: '/portal', icon: HeartPulse, group: 'Patient Portal' },
  { key: 'portal-visits', label: 'Admissions & Doctors', path: '/portal/visits', icon: Stethoscope, group: 'Patient Portal' },
  { key: 'portal-tests', label: 'Lab Tests & Reports', path: '/portal/tests', icon: FlaskConical, group: 'Patient Portal' },
  { key: 'portal-medicines', label: 'Medicines', path: '/portal/medicines', icon: Pill, group: 'Patient Portal' },
  { key: 'portal-bills', label: 'Bills & Receipts', path: '/portal/bills', icon: Receipt, group: 'Patient Portal' },
  { key: 'portal-notifications', label: 'Notifications', path: '/portal/notifications', icon: Bell, group: 'Patient Portal' },
  { key: 'portal-feedback', label: 'Follow-Ups & Feedback', path: '/portal/feedback', icon: Star, group: 'Patient Portal' },

  // Staff & Operations Routes (1 process = 1 page)
  { key: 'dashboard', label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard, group: 'Overview' },

  { key: 'patients', label: 'Patients', path: '/patients', icon: Users, group: 'Patient Journey' },
  { key: 'patient-intake', label: 'Patient Intake', path: '/patient-intake', icon: ClipboardCheck, group: 'Patient Journey' },
  { key: 'triage', label: 'Triage Queue', path: '/triage', icon: Activity, group: 'Patient Journey' },
  { key: 'department-routing', label: 'Department Routing', path: '/department-routing', icon: GitBranch, group: 'Patient Journey' },
  { key: 'doctors', label: 'Doctors Directory', path: '/doctors', icon: Stethoscope, group: 'Patient Journey' },
  { key: 'doctor-assignments', label: 'Doctor Assignments', path: '/doctor-assignments', icon: UserCheck, group: 'Patient Journey' },
  { key: 'appointments', label: 'Appointments', path: '/appointments', icon: CalendarClock, group: 'Patient Journey' },
  { key: 'opd-queue', label: 'OPD Queue & Tokens', path: '/opd-queue', icon: Ticket, group: 'Patient Journey' },

  { key: 'beds', label: 'Beds & Wards', path: '/beds', icon: BedDouble, group: 'Clinical & Wards' },
  { key: 'bed-history', label: 'Bed History', path: '/bed-history', icon: History, group: 'Clinical & Wards' },
  { key: 'nursing', label: 'Nursing Tasks', path: '/nursing', icon: ClipboardList, group: 'Clinical & Wards' },
  { key: 'laboratory', label: 'Diagnostics & Lab', path: '/laboratory', icon: FlaskConical, group: 'Clinical & Wards' },
  { key: 'discharge', label: 'Discharge Mgmt', path: '/discharge', icon: LogOut, group: 'Clinical & Wards' },
  { key: 'follow-ups', label: 'Follow-up Mgmt', path: '/follow-ups', icon: CalendarCheck, group: 'Clinical & Wards' },

  { key: 'pharmacy', label: 'Medicine Catalogue', path: '/pharmacy', icon: Pill, group: 'Resources & Logistics' },
  { key: 'pharmacy-transactions', label: 'Stock Transactions', path: '/pharmacy-transactions', icon: ArrowUpDown, group: 'Resources & Logistics' },
  { key: 'blood-bank', label: 'Blood Bank', path: '/blood-bank', icon: Droplets, group: 'Resources & Logistics' },
  { key: 'equipment', label: 'Equipment & Maint.', path: '/equipment', icon: Wrench, group: 'Resources & Logistics' },
  { key: 'procurement', label: 'Procurement', path: '/procurement', icon: ShoppingCart, group: 'Resources & Logistics' },
  { key: 'ambulance', label: 'Ambulance Fleet', path: '/ambulance', icon: Ambulance, group: 'Resources & Logistics' },
  { key: 'ambulance-requests', label: 'Transport Requests', path: '/ambulance-requests', icon: Navigation, group: 'Resources & Logistics' },
  { key: 'billing', label: 'Billing & Insurance', path: '/billing', icon: Receipt, group: 'Resources & Logistics' },
  { key: 'staff', label: 'Staff Directory', path: '/staff', icon: UserCog, group: 'Resources & Logistics' },
  { key: 'shifts', label: 'Shift Schedule', path: '/shifts', icon: CalendarCheck, group: 'Resources & Logistics' },

  { key: 'ai-supervisor', label: 'AI Supervisor', path: '/ai-supervisor', icon: Bot, group: 'Agentic AI', highlight: true },
  { key: 'ai-agents', label: 'AI Agent Fleet', path: '/ai-agents', icon: Cpu, group: 'Agentic AI' },
  { key: 'ai-docs', label: 'AI Documentation', path: '/ai-documentation', icon: FileText, group: 'Agentic AI' },
  { key: 'knowledge', label: 'Knowledge Search', path: '/knowledge-search', icon: BookOpenCheck, group: 'Agentic AI' },

  { key: 'complaints', label: 'Patient Complaints', path: '/complaints', icon: MessageSquareWarning, group: 'Governance' },
  { key: 'reports', label: 'Reports & Analytics', path: '/reports', icon: BarChart3, group: 'Governance' },
  { key: 'admin-notifications', label: 'Patient Notifications', path: '/admin-notifications', icon: Send, group: 'Governance' },
  { key: 'notifications', label: 'Notifications', path: '/notifications', icon: Bell, group: 'Governance' },
  { key: 'help-guide', label: 'Help & Role Guide', path: '/help-guide', icon: HelpCircle, group: 'Governance' },
  { key: 'audit-logs', label: 'Audit Logs', path: '/audit-logs', icon: History, group: 'Governance' },
  { key: 'settings', label: 'Settings', path: '/settings', icon: Settings, group: 'Governance' },
];

const STAFF_GROUPS = ['Overview', 'Patient Journey', 'Clinical & Wards', 'Resources & Logistics', 'Agentic AI', 'Governance'];
const PATIENT_GROUPS = ['Patient Portal', 'Governance'];

export default function Sidebar({ role, open, onClose, unreadCount = 0 }) {
  const visibleItems = NAV_ITEMS.filter((item) => canAccessRoute(role, item.key));
  const groups = role === ROLES.PATIENT ? PATIENT_GROUPS : STAFF_GROUPS;
  const [collapsed, setCollapsed] = useState({});

  const toggleGroup = (g) => {
    setCollapsed((prev) => ({ ...prev, [g]: !prev[g] }));
  };

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 backdrop-blur-[1px] lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        className={`fixed top-0 left-0 z-50 h-screen w-64 bg-navy-900 text-slate-100 flex flex-col border-r border-navy-800 shadow-xl transition-transform duration-200 lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-navy-800 shrink-0 bg-navy-950/40">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-teal-500 flex items-center justify-center text-white shadow-sm">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <span className="text-base font-bold tracking-tight text-white block leading-none">
                MEDIOPS
              </span>
              <span className="text-[10px] text-teal-300 font-semibold tracking-wider uppercase mt-0.5 block">
                {role === ROLES.PATIENT ? 'Patient Portal' : 'Hospital AI OS'}
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="lg:hidden text-slate-300 hover:text-white p-1.5 rounded-lg hover:bg-navy-800"
            aria-label="Close sidebar"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-3">
          {groups.map((groupName) => {
            const items = visibleItems.filter((i) => i.group === groupName);
            if (!items.length) return null;
            const isCollapsed = Boolean(collapsed[groupName]);
            return (
              <div key={groupName} className="space-y-1">
                <button
                  type="button"
                  onClick={() => toggleGroup(groupName)}
                  className="w-full px-3 py-1 flex items-center justify-between text-[10px] font-bold uppercase tracking-widest text-navy-300 hover:text-white"
                >
                  <span>{groupName}</span>
                  <ChevronDown className={`w-3.5 h-3.5 transition-transform ${isCollapsed ? '-rotate-90' : ''}`} />
                </button>
                {!isCollapsed && (
                  <div className="space-y-0.5">
                    {items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <NavLink
                          key={item.key}
                          to={item.path}
                          end={item.path === '/dashboard' || item.path === '/portal'}
                          onClick={onClose}
                          className={({ isActive }) =>
                            `flex items-center justify-between px-3 py-2 rounded-xl text-[13px] font-medium transition-all ${
                              isActive
                                ? 'bg-teal-600 text-white shadow-sm'
                                : item.highlight
                                ? 'text-teal-300 hover:bg-navy-800 hover:text-white'
                                : 'text-slate-200 hover:bg-navy-800/80 hover:text-white'
                            }`
                          }
                        >
                          <span className="flex items-center gap-2.5 truncate">
                            <Icon className="w-4 h-4 shrink-0" />
                            <span className="truncate">{item.label}</span>
                          </span>
                          {(item.key === 'notifications' || item.key === 'portal-notifications') && unreadCount > 0 && (
                            <span className="ml-2 px-2 py-0.5 text-[10px] font-bold rounded-full bg-red-500 text-white">
                              {unreadCount}
                            </span>
                          )}
                        </NavLink>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </nav>

        <div className="p-3.5 border-t border-navy-800 bg-navy-950/40 text-[11px]">
          <div className="flex items-center justify-between text-slate-300">
            <span className="font-medium">Access Control</span>
            <span className="inline-flex items-center gap-1 text-emerald-400 font-semibold">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> {role}
            </span>
          </div>
          <p className="mt-0.5 text-[10px] text-navy-300">
            {role === ROLES.PATIENT ? 'Private health record session' : 'Human approval enforced'}
          </p>
        </div>
      </aside>
    </>
  );
}
