import React, { useEffect, useState, useCallback } from 'react';
import { Droplets, Plus, Minus } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import StatusBadge from '../components/common/StatusBadge';
import Button from '../components/common/Button';

export default function BloodBank() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [units, setUnits] = useState([]);
  const [loading, setLoading] = useState(true);

  const canAdjust = [ROLES.ADMIN, ROLES.LAB_STAFF, ROLES.NURSE].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/blood-bank');
      setUnits(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load blood bank inventory.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const adjust = async (id, delta) => {
    try {
      const { data } = await api.patch(`/blood-bank/${id}`, { units_delta: delta });
      addToast(data.message, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
          <Droplets className="w-6 h-6 text-red-600" /> Blood Bank Inventory
        </h1>
        <p className="text-sm text-slate-500">Monitor blood group unit availability, threshold alerts, and issue/restock movements.</p>
      </div>

      {loading ? (
        <p className="p-10 text-center text-sm text-slate-500">Loading blood bank units...</p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {units.map((u) => (
            <div key={u.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xl font-bold text-navy-950">{u.blood_group}</span>
                <StatusBadge status={u.is_low ? 'low_stock' : 'available'} label={u.is_low ? 'Low Stock' : 'Sufficient'} />
              </div>
              <div>
                <p className="text-3xl font-bold text-navy-900">{u.units_available} <span className="text-xs font-medium text-slate-500">units</span></p>
                <p className="text-xs text-slate-500 mt-0.5">Alert threshold: {u.reorder_threshold} units</p>
              </div>
              {canAdjust && (
                <div className="flex items-center gap-2 pt-2 border-t border-slate-100">
                  <Button variant="soft" size="xs" icon={Plus} onClick={() => adjust(u.id, 1)} className="flex-1">
                    Add 1
                  </Button>
                  <Button variant="outline" size="xs" icon={Minus} onClick={() => adjust(u.id, -1)} className="flex-1">
                    Issue 1
                  </Button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
