import React, { useEffect, useState } from 'react';
import { History } from 'lucide-react';
import api from '../services/api';
import DataTable from '../components/common/DataTable';

export default function AuditLogs() {
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get('/system/audit-logs')
      .then((res) => setAuditLogs(res.data))
      .finally(() => setLoading(false));
  }, []);

  const auditCols = [
    { key: 'username', label: 'User', render: (r) => <span className="font-semibold">{r.username} ({r.user_role})</span> },
    { key: 'action', label: 'Action', render: (r) => <span className="font-mono text-xs text-navy-900 font-bold">{r.action}</span> },
    { key: 'resource_type', label: 'Resource', render: (r) => `${r.resource_type} ${r.resource_id || ''}` },
    { key: 'details', label: 'Details' },
    { key: 'created_at', label: 'Timestamp', render: (r) => (r.created_at ? new Date(r.created_at).toLocaleString() : '—') },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
          <History className="w-6 h-6 text-teal-600" /> System Audit Logs
        </h1>
        <p className="text-sm text-slate-500">Immutable operational audit trail for security, clinical safety, and compliance review.</p>
      </div>
      <DataTable columns={auditCols} data={auditLogs} loading={loading} pageSize={10} searchPlaceholder="Search user, action, or resource..." />
    </div>
  );
}
