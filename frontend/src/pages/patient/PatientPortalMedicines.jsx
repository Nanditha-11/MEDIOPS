import React from 'react';
import { Pill } from 'lucide-react';
import { usePatientPortal } from '../../hooks/usePatientPortal';
import DataTable from '../../components/common/DataTable';
import StatusBadge from '../../components/common/StatusBadge';

export default function PatientPortalMedicines() {
  const { record, loading, error } = usePatientPortal();

  if (error) return <p className="p-8 text-center text-sm text-red-600">{error}</p>;

  const columns = [
    { key: 'name', label: 'Medicine Name', render: (r) => <span className="font-bold text-navy-950">{r.name}</span> },
    { key: 'dosage', label: 'Dosage & Timing' },
    { key: 'duration', label: 'Duration' },
    { key: 'purpose', label: 'Clinical Purpose' },
    { key: 'visit_code', label: 'Visit Ref', render: (r) => <span className="font-mono text-xs">{r.visit_code}</span> },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
          <Pill className="w-6 h-6 text-teal-600" /> Medicines & Prescriptions
        </h1>
        <p className="text-sm text-slate-500">Review medications prescribed during your hospital care and recorded home medications.</p>
      </div>

      <DataTable
        columns={columns}
        data={record?.medicines || []}
        loading={loading}
        searchPlaceholder="Search medicine name or purpose..."
        emptyTitle="No medicines recorded"
        emptyDescription="Prescribed medications from your visits will appear here."
      />
    </div>
  );
}
