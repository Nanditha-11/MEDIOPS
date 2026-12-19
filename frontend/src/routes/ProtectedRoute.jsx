import React from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { canAccessRoute } from '../utils/roles';
import { ShieldAlert } from 'lucide-react';

export default function ProtectedRoute({ routeKey, children }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="w-8 h-8 border-2 border-teal-600 border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="mt-2 text-sm text-slate-600">Loading MEDIOPS session...</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/" replace />;
  }

  if (routeKey && !canAccessRoute(user.role, routeKey)) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center max-w-lg mx-auto mt-12 shadow-sm">
        <div className="w-12 h-12 rounded-full bg-red-50 text-red-600 flex items-center justify-center mx-auto mb-3">
          <ShieldAlert className="w-6 h-6" />
        </div>
        <h2 className="text-lg font-bold text-navy-950">Access Restricted</h2>
        <p className="text-sm text-slate-600 mt-1">
          Your role (<span className="font-semibold">{user.role}</span>) does not have permission to view this module.
        </p>
      </div>
    );
  }

  return children;
}
