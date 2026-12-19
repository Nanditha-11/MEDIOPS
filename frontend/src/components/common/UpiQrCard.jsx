import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';
import { QrCode } from 'lucide-react';
import { buildUpiUri } from '../../utils/upi';

export default function UpiQrCard({
  amount,
  note = 'Hospital Bill',
  title = 'UPI Payment QR Code',
  compact = false,
}) {
  const [qrDataUrl, setQrDataUrl] = useState('');
  const numericAmount = Number(amount);

  useEffect(() => {
    if (!Number.isFinite(numericAmount) || numericAmount <= 0) {
      setQrDataUrl('');
      return undefined;
    }
    const upiUri = buildUpiUri({ amount: numericAmount, tn: note });
    let active = true;
    QRCode.toDataURL(upiUri, {
      width: compact ? 164 : 200,
      margin: 2,
      color: {
        dark: '#0B3A63',
        light: '#FFFFFF',
      },
      errorCorrectionLevel: 'M',
    })
      .then((url) => {
        if (active) setQrDataUrl(url);
      })
      .catch(() => {
        if (active) setQrDataUrl('');
      });
    return () => {
      active = false;
    };
  }, [numericAmount, note, compact]);

  if (!Number.isFinite(numericAmount) || numericAmount <= 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500 text-center">
        Payable amount must be greater than ₹0.00 to generate a UPI QR code.
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-teal-200 bg-slate-50/70 p-4 flex flex-col items-center gap-3">
      <div className="w-full flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-[#0B3A63] text-white flex items-center justify-center">
            <QrCode className="w-4 h-4" />
          </div>
          <p className="text-xs font-bold text-navy-950">{title}</p>
        </div>
        <span className="px-2.5 py-1 rounded-lg bg-white border border-teal-200 text-xs font-bold text-navy-950">
          ₹{numericAmount.toFixed(2)}
        </span>
      </div>

      <div className="bg-white p-2.5 rounded-xl border border-slate-200 shadow-2xs">
        {qrDataUrl ? (
          <img
            src={qrDataUrl}
            alt="UPI Payment QR Code"
            className={compact ? 'w-36 h-36 block' : 'w-44 h-44 block'}
          />
        ) : (
          <div className={`${compact ? 'w-36 h-36' : 'w-44 h-44'} flex items-center justify-center text-xs text-slate-400`}>
            Generating QR...
          </div>
        )}
      </div>
    </div>
  );
}
