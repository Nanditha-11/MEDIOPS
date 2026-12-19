export const ROLES = {
  ADMIN: 'Admin',
  DOCTOR: 'Doctor',
  NURSE: 'Nurse',
  RECEPTIONIST: 'Receptionist',
  PHARMACIST: 'Pharmacist',
  LAB_STAFF: 'Lab Staff',
  HOSPITAL_MANAGER: 'Hospital Manager',
  PATIENT: 'Patient',
};

export const ROLE_NAV_ACCESS = {
  [ROLES.ADMIN]: [
    'dashboard', 'patients', 'patient-intake', 'triage', 'department-routing', 'doctors',
    'doctor-assignments', 'appointments', 'opd-queue', 'beds', 'bed-history',
    'laboratory', 'pharmacy', 'pharmacy-transactions', 'ambulance',
    'ambulance-requests', 'staff', 'shifts', 'nursing', 'discharge', 'follow-ups',
    'blood-bank', 'equipment', 'procurement',
    'complaints', 'ai-docs', 'knowledge', 'billing', 'bill-a4', 'reports', 'ai-supervisor',
    'ai-agents', 'admin-notifications', 'notifications', 'help-guide', 'settings', 'audit-logs',
  ],
  [ROLES.DOCTOR]: [
    'dashboard', 'patients', 'patient-intake', 'triage', 'department-routing', 'doctors',
    'doctor-assignments', 'appointments', 'opd-queue', 'beds', 'bed-history',
    'laboratory', 'nursing', 'discharge', 'follow-ups',
    'blood-bank', 'ai-docs', 'knowledge',
    'ai-supervisor', 'ai-agents', 'notifications', 'help-guide', 'settings',
  ],
  [ROLES.NURSE]: [
    'dashboard', 'patients', 'patient-intake', 'triage', 'department-routing', 'beds',
    'bed-history', 'doctor-assignments', 'appointments', 'opd-queue', 'laboratory',
    'nursing', 'discharge', 'follow-ups', 'blood-bank',
    'staff', 'shifts', 'ai-docs', 'knowledge', 'notifications', 'help-guide', 'settings',
  ],
  [ROLES.RECEPTIONIST]: [
    'dashboard', 'patients', 'patient-intake', 'department-routing', 'appointments',
    'opd-queue', 'doctors', 'beds', 'bed-history', 'follow-ups',
    'complaints', 'ambulance', 'ambulance-requests', 'billing', 'bill-a4', 'notifications', 'help-guide', 'settings',
  ],
  [ROLES.PHARMACIST]: [
    'dashboard', 'pharmacy', 'pharmacy-transactions', 'procurement', 'knowledge',
    'reports', 'notifications', 'help-guide', 'settings',
  ],
  [ROLES.LAB_STAFF]: [
    'dashboard', 'laboratory', 'blood-bank', 'equipment', 'patients',
    'knowledge', 'notifications', 'help-guide', 'settings',
  ],
  [ROLES.HOSPITAL_MANAGER]: [
    'dashboard', 'doctors', 'doctor-assignments', 'department-routing', 'beds',
    'bed-history', 'appointments', 'opd-queue', 'ambulance', 'ambulance-requests',
    'staff', 'shifts', 'discharge', 'follow-ups', 'blood-bank',
    'equipment', 'procurement', 'complaints', 'ai-docs', 'knowledge', 'billing', 'bill-a4',
    'reports', 'ai-supervisor', 'ai-agents',
    'admin-notifications', 'notifications', 'help-guide', 'settings', 'audit-logs',
  ],
  [ROLES.PATIENT]: [
    'portal-overview', 'portal-visits', 'portal-tests', 'portal-medicines', 'portal-bills', 'bill-a4', 'portal-notifications', 'portal-feedback', 'help-guide', 'settings',
  ],
};

export function canAccessRoute(role, routeKey) {
  if (!role) return false;
  const allowed = ROLE_NAV_ACCESS[role] || [];
  return allowed.includes(routeKey);
}

export function getHomeRouteForRole(role) {
  return role === ROLES.PATIENT ? '/portal' : '/dashboard';
}

export const ROLE_PORTALS = [
  {
    slug: 'admin',
    role: ROLES.ADMIN,
    title: 'Admin Login',
    subtitle: 'System governance, all 15 modules & audit logs',
    demoUsername: 'admin',
    demoPassword: 'Password@123',
  },
  {
    slug: 'doctor',
    role: ROLES.DOCTOR,
    title: 'Doctor Login',
    subtitle: 'Assigned patients, triage confirmation & labs',
    demoUsername: 'dr.sharma',
    demoPassword: 'Password@123',
  },
  {
    slug: 'pharmacist',
    role: ROLES.PHARMACIST,
    title: 'Pharmacist Login',
    subtitle: 'Medicine catalogue, batches & stock alerts',
    demoUsername: 'pharma.iyer',
    demoPassword: 'Password@123',
  },
  {
    slug: 'patient',
    role: ROLES.PATIENT,
    title: 'Patient Login',
    subtitle: 'Admissions, doctors, tests, medicines & bills',
    demoUsername: 'patient.ramesh',
    demoPassword: 'Password@123',
  },
  {
    slug: 'nurse',
    role: ROLES.NURSE,
    title: 'Nurse Login',
    subtitle: 'Triage observations, bed allocation & handovers',
    demoUsername: 'nurse.patel',
    demoPassword: 'Password@123',
  },
  {
    slug: 'receptionist',
    role: ROLES.RECEPTIONIST,
    title: 'Receptionist Login',
    subtitle: 'Registration, appointments, ambulance & billing',
    demoUsername: 'reception.rao',
    demoPassword: 'Password@123',
  },
  {
    slug: 'lab-staff',
    role: ROLES.LAB_STAFF,
    title: 'Lab Staff Login',
    subtitle: 'Diagnostic orders & laboratory report entry',
    demoUsername: 'lab.verma',
    demoPassword: 'Password@123',
  },
  {
    slug: 'hospital-manager',
    role: ROLES.HOSPITAL_MANAGER,
    title: 'Hospital Manager Login',
    subtitle: 'Analytics, shift scheduling & AI Supervisor',
    demoUsername: 'manager.nair',
    demoPassword: 'Password@123',
  },
];

export const DEMO_STAFF_USERS = ROLE_PORTALS.filter((p) => p.role !== ROLES.PATIENT).map((p) => ({
  role: p.role,
  username: p.demoUsername,
  password: p.demoPassword,
}));

export const DEMO_DOCTOR_USERS = [
  { role: 'Cardiology', username: 'dr.sharma', name: 'Dr. Ananya Sharma', code: 'DOC-101', password: 'Password@123' },
  { role: 'Emergency Med', username: 'dr.kulkarni', name: 'Dr. Rohan Kulkarni', code: 'DOC-102', password: 'Password@123' },
  { role: 'General Med', username: 'dr.menon', name: 'Dr. Priya Menon', code: 'DOC-103', password: 'Password@123' },
  { role: 'Orthopedics', username: 'dr.reddy', name: 'Dr. Karthik Reddy', code: 'DOC-104', password: 'Password@123' },
  { role: 'Pediatrics', username: 'dr.gupta', name: 'Dr. Sneha Gupta', code: 'DOC-105', password: 'Password@123' },
];

export const DEMO_PATIENT_USERS = [
  { role: 'Patient (ICU / Cardiology)', username: 'patient.ramesh', name: 'Ramesh Deshmukh', code: 'PAT-2026-001', password: 'Password@123' },
  { role: 'Patient (General Ward)', username: 'patient.meenakshi', name: 'Meenakshi Iyer', code: 'PAT-2026-002', password: 'Password@123' },
];
