import React, { createContext, useContext, useState, useCallback } from 'react';
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from 'lucide-react';
import { formatApiError } from '../utils/errors';

const ToastContext = createContext(null);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const addToast = useCallback((message, type = 'info', duration = 4500) => {
    const id = Date.now() + Math.random();
    const text = formatApiError(message, '');
    setToasts((prev) => [...prev, { id, message: text, type }]);
    if (duration > 0) {
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, duration);
    }
  }, []);

  const removeToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const meta = {
    success: {
      title: 'Success',
      icon: <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />,
      border: 'border-l-4 border-l-emerald-600 border-slate-200',
      badge: 'text-emerald-800',
    },
    error: {
      title: 'Action Failed',
      icon: <AlertCircle className="w-5 h-5 text-red-600 shrink-0" />,
      border: 'border-l-4 border-l-red-600 border-slate-200',
      badge: 'text-red-800',
    },
    warning: {
      title: 'Attention Required',
      icon: <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />,
      border: 'border-l-4 border-l-amber-500 border-slate-200',
      badge: 'text-amber-800',
    },
    info: {
      title: 'System Notice',
      icon: <Info className="w-5 h-5 text-teal-600 shrink-0" />,
      border: 'border-l-4 border-l-teal-600 border-slate-200',
      badge: 'text-teal-800',
    },
  };

  return (
    <ToastContext.Provider value={{ addToast }}>
      {children}
      <div className="fixed top-20 right-5 z-[60] flex flex-col gap-2.5 max-w-sm w-full pointer-events-none">
        {toasts.map((toast) => {
          const cfg = meta[toast.type] || meta.info;
          return (
            <div
              key={toast.id}
              role="alert"
              className={`pointer-events-auto bg-white rounded-xl border shadow-lg p-4 flex items-start gap-3 transition-all ${cfg.border}`}
            >
              <div className="mt-0.5">{cfg.icon}</div>
              <div className="flex-1 min-w-0">
                <p className={`text-xs font-bold uppercase tracking-wide ${cfg.badge}`}>{cfg.title}</p>
                <p className="text-sm text-slate-700 mt-0.5 leading-snug">{toast.message}</p>
              </div>
              <button
                type="button"
                onClick={() => removeToast(toast.id)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 shrink-0"
                aria-label="Dismiss notification"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside ToastProvider');
  return ctx;
}
