import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { HeartPulse, UserPlus, LogIn, PhoneCall } from 'lucide-react';
import Button from '../common/Button';

export default function PublicNavbar() {
  const navigate = useNavigate();

  return (
    <header className="bg-white border-b border-slate-200 sticky top-0 z-40 shadow-2xs">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        <Link to="/" className="flex items-center gap-3 shrink-0">
          <div className="w-10 h-10 rounded-xl bg-[#0B3A63] flex items-center justify-center text-white shadow-xs">
            <HeartPulse className="w-5 h-5 text-teal-300" />
          </div>
          <div>
            <span className="text-lg font-bold tracking-tight text-[#0B3A63] block leading-none">
              MEDIOPS
            </span>
            <span className="text-[11px] font-medium text-slate-500">
              Medical Center & AI Operations
            </span>
          </div>
        </Link>

        <nav className="hidden lg:flex items-center gap-6 text-sm font-medium text-slate-600">
          <a href="/#about" className="hover:text-[#0B3A63] transition-colors">About MEDIOPS</a>
          <a href="/#features" className="hover:text-[#0B3A63] transition-colors">Capabilities</a>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-red-50 text-red-700 border border-red-200 text-xs font-semibold">
            <PhoneCall className="w-3.5 h-3.5" /> 24/7 Emergency: 1800-MEDIOPS
          </span>
        </nav>

        <div className="flex items-center gap-2.5 shrink-0">
          <Button
            variant="outline"
            size="sm"
            icon={UserPlus}
            onClick={() => navigate('/register')}
          >
            Register
          </Button>
          <Button
            variant="primary"
            size="sm"
            icon={LogIn}
            onClick={() => navigate('/login')}
          >
            Login
          </Button>
        </div>
      </div>
    </header>
  );
}
