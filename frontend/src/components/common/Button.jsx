import React from 'react';

const VARIANTS = {
  primary:
    'bg-navy-900 text-white hover:bg-navy-800 active:bg-navy-950 border border-navy-900 shadow-sm',
  teal:
    'bg-teal-600 text-white hover:bg-teal-700 active:bg-teal-800 border border-teal-600 shadow-sm',
  success:
    'bg-emerald-600 text-white hover:bg-emerald-700 active:bg-emerald-800 border border-emerald-600 shadow-sm',
  warning:
    'bg-amber-500 text-white hover:bg-amber-600 active:bg-amber-700 border border-amber-500 shadow-sm',
  danger:
    'bg-red-600 text-white hover:bg-red-700 active:bg-red-800 border border-red-600 shadow-sm',
  outline:
    'bg-white text-slate-700 border border-slate-300 hover:bg-slate-50 hover:text-navy-900 hover:border-slate-400 shadow-xs',
  soft:
    'bg-teal-50 text-teal-800 border border-teal-200 hover:bg-teal-100 hover:border-teal-300',
  softDanger:
    'bg-red-50 text-red-700 border border-red-200 hover:bg-red-100',
  softAmber:
    'bg-amber-50 text-amber-800 border border-amber-200 hover:bg-amber-100',
  ghost:
    'bg-transparent text-slate-600 border border-transparent hover:bg-slate-100 hover:text-navy-900',
};

const SIZES = {
  xs: 'px-2.5 py-1.5 text-xs rounded-lg gap-1.5',
  sm: 'px-3.5 py-2 text-xs font-semibold rounded-lg gap-1.5',
  md: 'px-4 py-2.5 text-sm font-semibold rounded-xl gap-2',
};

export default function Button({
  children,
  variant = 'primary',
  size = 'md',
  type = 'button',
  icon: Icon,
  loading = false,
  disabled = false,
  className = '',
  ...props
}) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center font-medium transition-all duration-150 focus:outline-none focus:ring-2 focus:ring-teal-500/40 disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap ${
        VARIANTS[variant] || VARIANTS.primary
      } ${SIZES[size] || SIZES.md} ${className}`}
      {...props}
    >
      {Icon && <Icon className={size === 'xs' ? 'w-3.5 h-3.5 shrink-0' : 'w-4 h-4 shrink-0'} />}
      {loading ? 'Processing...' : children}
    </button>
  );
}
