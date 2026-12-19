import React from 'react';
import { getPasswordChecks } from '../../utils/validators';

export default function PasswordStrengthBadges({ password = '' }) {
  const c = getPasswordChecks(password);
  const pill = (ok, label) => (
    <span
      className={`px-2 py-0.5 rounded-full border ${
        ok
          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
          : 'bg-slate-50 text-slate-500 border-slate-200'
      }`}
    >
      {label}
    </span>
  );

  return (
    <div className="mt-1.5 flex flex-wrap gap-1.5 text-[10px] font-semibold">
      {pill(c.minLength, '8+ chars')}
      {pill(c.hasLetter, 'Letters')}
      {pill(c.hasNumber, 'Numbers')}
      {pill(c.hasSpecial, 'Special (@#$!)')}
    </div>
  );
}
