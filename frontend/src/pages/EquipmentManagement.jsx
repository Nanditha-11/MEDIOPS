import React, { useEffect, useState, useCallback } from 'react';
import { Wrench, Plus } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function EquipmentManagement() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [equipment, setEquipment] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({ name: '', category: 'Diagnostic Lab', department_id: '' });

  const canAdd = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [eRes, dRes] = await Promise.all([api.get('/equipment'), api.get('/system/departments')]);
      setEquipment(eRes.data.equipment || []);
      setDepartments(dRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load equipment.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAdd = async (e) => {
    e.preventDefault();
    try {
      await api.post('/equipment', { ...form, department_id: form.department_id ? Number(form.department_id) : null });
      addToast('Equipment registered.', 'success');
      setModalOpen(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not add equipment.', 'error');
    }
  };

  const setStatus = async (id, status) => {
    try {
      await api.patch(`/equipment/${id}/status`, { status });
      addToast(`Equipment marked ${status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Status update failed.', 'error');
    }
  };

  const columns = [
    { key: 'equipment_code', label: 'Code', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.equipment_code}</span> },
    { key: 'name', label: 'Equipment Name', render: (r) => <span className="font-semibold text-navy-950">{r.name}</span> },
    { key: 'category', label: 'Category', nowrap: true },
    { key: 'department_name', label: 'Department', nowrap: true },
    { key: 'next_service_date', label: 'Next Service', nowrap: true },
    { key: 'status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Set Status',
      nowrap: true,
      render: (r) => (
        <select
          value={r.status}
          onChange={(e) => setStatus(r.id, e.target.value)}
          className="text-xs font-medium border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white"
        >
          <option value="operational">Operational</option>
          <option value="maintenance">Maintenance</option>
          <option value="faulty">Faulty</option>
        </select>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
            <Wrench className="w-6 h-6 text-teal-600" /> Equipment & Maintenance
          </h1>
          <p className="text-sm text-slate-500">Track diagnostic and ICU equipment health and service schedules.</p>
        </div>
        {canAdd && (
          <Button
            variant="primary"
            icon={Plus}
            onClick={() => {
              setForm({ name: '', category: 'Diagnostic Lab', department_id: departments[0]?.id || '' });
              setModalOpen(true);
            }}
          >
            Register Equipment
          </Button>
        )}
      </div>

      <DataTable columns={columns} data={equipment} loading={loading} searchPlaceholder="Search equipment or department..." />

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="Register Medical Equipment" size="sm">
        <form onSubmit={handleAdd} className="space-y-4">
          <InputField label="Equipment Name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <SelectField
            label="Category"
            value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value })}
            options={[
              { value: 'Diagnostic Lab', label: 'Diagnostic Lab' },
              { value: 'ICU Support', label: 'ICU Support' },
              { value: 'General Ward', label: 'General Ward' },
            ]}
          />
          <SelectField label="Department" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} options={departments.map((d) => ({ value: d.id, label: d.name }))} />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Register</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
