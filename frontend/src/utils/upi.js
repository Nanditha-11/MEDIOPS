export const DEFAULT_UPI_PA = '7816028475@ybl';
export const DEFAULT_UPI_PN = 'MEDIOPS Demo';
export const DEFAULT_UPI_CURRENCY = 'INR';
export const DEFAULT_UPI_AMOUNT = 5000;
export const DEFAULT_UPI_NOTE = 'Hospital Bill';

export function formatUpiAmount(amount) {
  const num = Number(amount);
  if (!Number.isFinite(num) || num <= 0) return String(DEFAULT_UPI_AMOUNT);
  return Number.isInteger(num) ? String(num) : num.toFixed(2).replace(/\.?0+$/, '');
}

export function buildUpiUri({
  pa = DEFAULT_UPI_PA,
  pn = DEFAULT_UPI_PN,
  amount = DEFAULT_UPI_AMOUNT,
  cu = DEFAULT_UPI_CURRENCY,
  tn = DEFAULT_UPI_NOTE,
} = {}) {
  const cleanAmount = formatUpiAmount(amount);
  const cleanNote = (tn || DEFAULT_UPI_NOTE).trim();
  return `upi://pay?pa=${encodeURIComponent(pa)}&pn=${encodeURIComponent(pn)}&am=${cleanAmount}&cu=${encodeURIComponent(cu)}&tn=${encodeURIComponent(cleanNote)}`;
}
