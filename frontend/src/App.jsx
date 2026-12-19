import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import ProtectedRoute from './routes/ProtectedRoute';
import DashboardLayout from './layouts/DashboardLayout';
import ErrorBoundary from './components/common/ErrorBoundary';
import { getHomeRouteForRole } from './utils/roles';
import Home from './pages/Home';
import Login from './pages/Login';
import Register from './pages/Register';
import Dashboard from './pages/Dashboard';
import Patients from './pages/Patients';
import PatientIntake from './pages/PatientIntake';
import Triage from './pages/Triage';
import DepartmentRouting from './pages/DepartmentRouting';
import Doctors from './pages/Doctors';
import DoctorAssignments from './pages/DoctorAssignments';
import Appointments from './pages/Appointments';
import OPDQueue from './pages/OPDQueue';
import BedsWards from './pages/BedsWards';
import BedHistory from './pages/BedHistory';
import Laboratory from './pages/Laboratory';
import NursingManagement from './pages/NursingManagement';
import DischargeManagement from './pages/DischargeManagement';
import FollowUpManagement from './pages/FollowUpManagement';
import Pharmacy from './pages/Pharmacy';
import PharmacyTransactions from './pages/PharmacyTransactions';
import BloodBank from './pages/BloodBank';
import EquipmentManagement from './pages/EquipmentManagement';
import Procurement from './pages/Procurement';
import PatientComplaints from './pages/PatientComplaints';
import Ambulance from './pages/Ambulance';
import AmbulanceRequests from './pages/AmbulanceRequests';
import StaffShifts from './pages/StaffShifts';
import ShiftSchedule from './pages/ShiftSchedule';
import AIDocumentation from './pages/AIDocumentation';
import KnowledgeSearch from './pages/KnowledgeSearch';
import Billing from './pages/Billing';
import BillA4View from './pages/BillA4View';
import ReportsAnalytics from './pages/ReportsAnalytics';
import AISupervisor from './pages/AISupervisor';
import AIAgentFleet from './pages/AIAgentFleet';
import Notifications from './pages/Notifications';
import AdminNotifications from './pages/AdminNotifications';
import Settings from './pages/Settings';
import AuditLogs from './pages/AuditLogs';
import HelpGuide from './pages/HelpGuide';
import PatientPortalOverview from './pages/patient/PatientPortalOverview';
import PatientPortalVisits from './pages/patient/PatientPortalVisits';
import PatientPortalTests from './pages/patient/PatientPortalTests';
import PatientPortalMedicines from './pages/patient/PatientPortalMedicines';
import PatientPortalBills from './pages/patient/PatientPortalBills';
import PatientNotifications from './pages/patient/PatientNotifications';
import PatientPortalFeedback from './pages/patient/PatientPortalFeedback';

function FallbackRedirect() {
  const { user } = useAuth();
  return <Navigate to={user ? getHomeRouteForRole(user.role) : '/'} replace />;
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <ErrorBoundary>
            <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/login" element={<Login />} />
            <Route path="/login/:roleSlug" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route
              path="/billing/:billId/bill"
              element={
                <ProtectedRoute routeKey="bill-a4">
                  <BillA4View />
                </ProtectedRoute>
              }
            />

            <Route
              element={
                <ProtectedRoute>
                  <DashboardLayout />
                </ProtectedRoute>
              }
            >
              <Route path="/dashboard" element={<ProtectedRoute routeKey="dashboard"><Dashboard /></ProtectedRoute>} />

              {/* Patient Portal Dedicated Pages */}
              <Route path="/portal" element={<ProtectedRoute routeKey="portal-overview"><PatientPortalOverview /></ProtectedRoute>} />
              <Route path="/portal/visits" element={<ProtectedRoute routeKey="portal-visits"><PatientPortalVisits /></ProtectedRoute>} />
              <Route path="/portal/tests" element={<ProtectedRoute routeKey="portal-tests"><PatientPortalTests /></ProtectedRoute>} />
              <Route path="/portal/medicines" element={<ProtectedRoute routeKey="portal-medicines"><PatientPortalMedicines /></ProtectedRoute>} />
              <Route path="/portal/bills" element={<ProtectedRoute routeKey="portal-bills"><PatientPortalBills /></ProtectedRoute>} />
              <Route path="/portal/notifications" element={<ProtectedRoute routeKey="portal-notifications"><PatientNotifications /></ProtectedRoute>} />
              <Route path="/portal/feedback" element={<ProtectedRoute routeKey="portal-feedback"><PatientPortalFeedback /></ProtectedRoute>} />

              {/* Hospital Staff Dedicated Single-Process Pages */}
              <Route path="/patients" element={<ProtectedRoute routeKey="patients"><Patients /></ProtectedRoute>} />
              <Route path="/patient-intake" element={<ProtectedRoute routeKey="patient-intake"><PatientIntake /></ProtectedRoute>} />
              <Route path="/triage" element={<ProtectedRoute routeKey="triage"><Triage /></ProtectedRoute>} />
              <Route path="/department-routing" element={<ProtectedRoute routeKey="department-routing"><DepartmentRouting /></ProtectedRoute>} />
              <Route path="/doctors" element={<ProtectedRoute routeKey="doctors"><Doctors /></ProtectedRoute>} />
              <Route path="/doctor-assignments" element={<ProtectedRoute routeKey="doctor-assignments"><DoctorAssignments /></ProtectedRoute>} />
              <Route path="/appointments" element={<ProtectedRoute routeKey="appointments"><Appointments /></ProtectedRoute>} />
              <Route path="/opd-queue" element={<ProtectedRoute routeKey="opd-queue"><OPDQueue /></ProtectedRoute>} />
              <Route path="/beds" element={<ProtectedRoute routeKey="beds"><BedsWards /></ProtectedRoute>} />
              <Route path="/bed-history" element={<ProtectedRoute routeKey="bed-history"><BedHistory /></ProtectedRoute>} />
              <Route path="/nursing" element={<ProtectedRoute routeKey="nursing"><NursingManagement /></ProtectedRoute>} />
              <Route path="/laboratory" element={<ProtectedRoute routeKey="laboratory"><Laboratory /></ProtectedRoute>} />
              <Route path="/discharge" element={<ProtectedRoute routeKey="discharge"><DischargeManagement /></ProtectedRoute>} />
              <Route path="/follow-ups" element={<ProtectedRoute routeKey="follow-ups"><FollowUpManagement /></ProtectedRoute>} />
              <Route path="/pharmacy" element={<ProtectedRoute routeKey="pharmacy"><Pharmacy /></ProtectedRoute>} />
              <Route path="/pharmacy-transactions" element={<ProtectedRoute routeKey="pharmacy-transactions"><PharmacyTransactions /></ProtectedRoute>} />
              <Route path="/blood-bank" element={<ProtectedRoute routeKey="blood-bank"><BloodBank /></ProtectedRoute>} />
              <Route path="/equipment" element={<ProtectedRoute routeKey="equipment"><EquipmentManagement /></ProtectedRoute>} />
              <Route path="/procurement" element={<ProtectedRoute routeKey="procurement"><Procurement /></ProtectedRoute>} />
              <Route path="/complaints" element={<ProtectedRoute routeKey="complaints"><PatientComplaints /></ProtectedRoute>} />
              <Route path="/ambulance" element={<ProtectedRoute routeKey="ambulance"><Ambulance /></ProtectedRoute>} />
              <Route path="/ambulance-requests" element={<ProtectedRoute routeKey="ambulance-requests"><AmbulanceRequests /></ProtectedRoute>} />
              <Route path="/staff" element={<ProtectedRoute routeKey="staff"><StaffShifts /></ProtectedRoute>} />
              <Route path="/shifts" element={<ProtectedRoute routeKey="shifts"><ShiftSchedule /></ProtectedRoute>} />
              <Route path="/ai-documentation" element={<ProtectedRoute routeKey="ai-docs"><AIDocumentation /></ProtectedRoute>} />
              <Route path="/knowledge-search" element={<ProtectedRoute routeKey="knowledge"><KnowledgeSearch /></ProtectedRoute>} />
              <Route path="/billing" element={<ProtectedRoute routeKey="billing"><Billing /></ProtectedRoute>} />
              <Route path="/reports" element={<ProtectedRoute routeKey="reports"><ReportsAnalytics /></ProtectedRoute>} />
              <Route path="/ai-supervisor" element={<ProtectedRoute routeKey="ai-supervisor"><AISupervisor /></ProtectedRoute>} />
              <Route path="/ai-agents" element={<ProtectedRoute routeKey="ai-agents"><AIAgentFleet /></ProtectedRoute>} />
              <Route path="/admin-notifications" element={<ProtectedRoute routeKey="admin-notifications"><AdminNotifications /></ProtectedRoute>} />
              <Route path="/notifications" element={<ProtectedRoute routeKey="notifications"><Notifications /></ProtectedRoute>} />
              <Route path="/help-guide" element={<ProtectedRoute routeKey="help-guide"><HelpGuide /></ProtectedRoute>} />
              <Route path="/audit-logs" element={<ProtectedRoute routeKey="audit-logs"><AuditLogs /></ProtectedRoute>} />
              <Route path="/settings" element={<ProtectedRoute routeKey="settings"><Settings /></ProtectedRoute>} />
            </Route>
            <Route path="*" element={<FallbackRedirect />} />
            </Routes>
          </ErrorBoundary>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}
