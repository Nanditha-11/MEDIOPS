import React from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import {
  ShieldCheck, UserRound, Bot, BookOpenCheck, UserPlus, BedDouble, LogIn, Stethoscope, Activity,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { getHomeRouteForRole } from '../utils/roles';
import PublicNavbar from '../components/layout/PublicNavbar';
import Button from '../components/common/Button';
import hospitalHeroImg from '../assets/mediops-hospital.jpg';

export default function Home() {
  const { user } = useAuth();
  const navigate = useNavigate();

  if (user) {
    return <Navigate to={getHomeRouteForRole(user.role)} replace />;
  }

  return (
    <div className="min-h-screen bg-[#F4F7FB] flex flex-col">
      <PublicNavbar />

      {/* Full-Width Hospital Background Hero Section */}
      <section
        id="about"
        className="bg-cover bg-center border-b border-slate-200"
        style={{ backgroundImage: `url(${hospitalHeroImg})` }}
      >
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 lg:py-16 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 shadow-2xl p-7 sm:p-8 space-y-5">
            <span className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-xs font-bold">
              <ShieldCheck className="w-3.5 h-3.5 text-teal-700" /> Agentic AI Hospital Operations Platform
            </span>

            <h1 className="text-3xl sm:text-4xl lg:text-[40px] font-bold text-[#0B3A63] leading-tight tracking-tight">
              MEDIOPS Medical Center &amp; Smart Care System
            </h1>

            <p className="text-base text-slate-600 leading-relaxed max-w-2xl">
              Unified healthcare platform coordinating hospital admissions, specialist doctors, ward &amp; ICU beds, diagnostics, pharmacy, billing, and transparent patient records—backed by human-approved AI workflows.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Button variant="primary" icon={LogIn} onClick={() => navigate('/login')}>
                Login to Portal
              </Button>
              <Button variant="teal" icon={UserPlus} onClick={() => navigate('/register')}>
                New Patient / Doctor Register
              </Button>
            </div>

            <div className="grid grid-cols-3 gap-4 pt-5 border-t border-slate-200">
              <div>
                <p className="text-2xl font-bold text-[#0B3A63]">15+</p>
                <p className="text-xs text-slate-500 font-medium">Hospital Modules</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-teal-700">8</p>
                <p className="text-xs text-slate-500 font-medium">Role Access Portals</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-[#0B3A63]">10</p>
                <p className="text-xs text-slate-500 font-medium">Controlled AI Agents</p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="rounded-2xl bg-white border border-slate-200 shadow-2xl p-6 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-200 pb-3">
                <div>
                  <h2 className="text-base font-bold text-[#0B3A63]">24/7 Clinical Command Center</h2>
                  <p className="text-xs text-slate-500">Live hospital coordination &amp; patient care</p>
                </div>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 text-[11px] font-bold border border-emerald-200">
                  <Activity className="w-3.5 h-3.5" /> Active
                </span>
              </div>

              <div className="space-y-3 text-xs">
                <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200">
                  <Stethoscope className="w-4 h-4 text-[#0B3A63] shrink-0 mt-0.5" />
                  <div>
                    <p className="font-bold text-[#0B3A63]">Dedicated Specialist Portals</p>
                    <p className="text-slate-600 mt-0.5">Doctors, Nurses, Receptionists, Pharmacists, Lab Staff, Admins &amp; Managers.</p>
                  </div>
                </div>
                <div className="flex items-start gap-3 p-3 rounded-xl bg-teal-50 border border-teal-200">
                  <UserRound className="w-4 h-4 text-teal-700 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-bold text-teal-900">Patient Self-Service Portal</p>
                    <p className="text-teal-800 mt-0.5">View admissions, consulted doctors, lab results, medicines, bills &amp; alerts.</p>
                  </div>
                </div>
              </div>

              <div className="pt-1 flex items-center justify-between text-[11px] text-slate-500">
                <span>Role-Based Encryption &amp; Audit Trail</span>
                <span className="font-semibold text-[#0B3A63]">Emergency: 1800-MEDIOPS</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Short Key Capabilities */}
      <section id="features" className="max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="mb-6">
          <h2 className="text-2xl font-bold text-[#0B3A63]">About MEDIOPS</h2>
          <p className="text-sm text-slate-500 mt-1">Focused workspaces for clinical staff, hospital operations, and patients.</p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-2xs space-y-2">
            <div className="w-10 h-10 rounded-xl bg-teal-50 text-teal-700 flex items-center justify-center">
              <UserRound className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-bold text-[#0B3A63]">Patient Health Portal</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Check admission date, bed & ward, consulted doctor, condition, lab tests, medicines, and bills.
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-2xs space-y-2">
            <div className="w-10 h-10 rounded-xl bg-sky-50 text-[#0B3A63] flex items-center justify-center">
              <BedDouble className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-bold text-[#0B3A63]">Clinical & Bed Ops</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Separate pages for triage, doctor assignments, appointments, beds, lab, pharmacy, and billing.
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-2xs space-y-2">
            <div className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center">
              <Bot className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-bold text-[#0B3A63]">AI Supervisor Gate</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              LangGraph agents suggest bed and doctor plans; records update only after human approval.
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-2xs space-y-2">
            <div className="w-10 h-10 rounded-xl bg-amber-50 text-amber-700 flex items-center justify-center">
              <BookOpenCheck className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-bold text-[#0B3A63]">Hospital SOP RAG</h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Role-filtered search over approved hospital PDFs using Sentence Transformers and pgvector.
            </p>
          </div>
        </div>
      </section>

      <footer className="mt-auto bg-white border-t border-slate-200 py-5 text-center text-xs text-slate-500">
        MEDIOPS Medical Center • Hospital Operations & Patient Care Platform • Synthetic Demonstration Build
      </footer>
    </div>
  );
}
