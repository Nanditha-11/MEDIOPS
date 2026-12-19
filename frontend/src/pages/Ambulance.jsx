import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Ambulance as AmbulanceIcon, Plus, Navigation } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function Ambulance() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const [fleet, setFleet] = useState([]);
  const [loading, setLoading] = useState(true);
  const [fleetModal, setFleetModal] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [fleetForm, setFleetForm] = useState({ vehicle_number: '', ambulance_type: 'ALS', driver_name: '', driver_phone: '', current_location: 'Main Emergency Bay' });

  const canRegisterFleet = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const aRes = await api.get('/ambulance');
      setFleet(aRes.data.fleet || []);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load ambulance fleet.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAddFleet = async (e) => {
    e.preventDefault();
    if (fleetForm.vehicle_number.trim().length < 3) {
      addToast('Vehicle number must be at least 3 characters.', 'error');
      return;
    }
    if (fleetForm.driver_name.trim().length < 2) {
      addToast('Driver name must be at least 2 characters.', 'error');
      return;
    }
    if (!/^\d{10}$/.test(fleetForm.driver_phone.trim())) {
      addToast('Driver phone number must be exactly 10 digits.', 'error');
      return;
    }
    setSubmitting(true);
    try {
      await api.post('/ambulance/fleet', {
        ...fleetForm,
        vehicle_number: fleetForm.vehicle_number.trim(),
        driver_name: fleetForm.driver_name.trim(),
        driver_phone: fleetForm.driver_phone.trim(),
        current_location: (fleetForm.current_location || 'Main Emergency Bay').trim(),
      });
      addToast('Ambulance registered.', 'success');
      setFleetModal(false);
      setFleetForm({ vehicle_number: '', ambulance_type: 'ALS', driver_name: '', driver_phone: '', current_location: 'Main Emergency Bay' });
      await loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not register ambulance.', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Ambulance Fleet & Drivers</h1>
          <p className="text-sm text-slate-500">Monitor ambulance vehicle readiness, life-support capabilities, and driver assignments.</p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="teal" icon={Navigation} onClick={() => navigate('/ambulance-requests')}>
            Manage Transport Requests
          </Button>
          {canRegisterFleet && (
            <Button
              variant="primary"
              icon={Plus}
              onClick={() => {
                setFleetForm({ vehicle_number: '', ambulance_type: 'ALS', driver_name: '', driver_phone: '', current_location: 'Main Emergency Bay' });
                setFleetModal(true);
              }}
            >
              Register Vehicle
            </Button>
          )}
        </div>
      </div>

      {loading ? (
        <p className="p-8 text-center text-sm text-slate-500">Loading ambulance fleet...</p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {fleet.map((a) => (
            <div key={a.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 rounded-xl bg-navy-50 text-navy-900">
                    <AmbulanceIcon className="w-5 h-5" />
                  </div>
                  <span className="font-mono font-bold text-navy-950">{a.vehicle_number}</span>
                </div>
                <StatusBadge status={a.availability_status} />
              </div>
              <p className="text-xs text-teal-700 font-bold mt-3">{a.ambulance_type} Unit</p>
              <p className="text-xs text-slate-700 mt-2">Driver: <strong>{a.driver_name}</strong> ({a.driver_phone})</p>
              <p className="text-xs text-slate-500 mt-1">Location: {a.current_location}</p>
            </div>
          ))}
        </div>
      )}

      <Modal isOpen={fleetModal} onClose={() => setFleetModal(false)} title="Register Ambulance Vehicle" size="sm">
        <form onSubmit={handleAddFleet} className="space-y-4">
          <InputField label="Vehicle Number" required value={fleetForm.vehicle_number} onChange={(e) => setFleetForm({ ...fleetForm, vehicle_number: e.target.value })} />
          <SelectField
            label="Type"
            value={fleetForm.ambulance_type}
            onChange={(e) => setFleetForm({ ...fleetForm, ambulance_type: e.target.value })}
            options={[
              { value: 'ALS', label: 'ALS (Advanced Life Support)' },
              { value: 'BLS', label: 'BLS (Basic Life Support)' },
              { value: 'Patient Transport', label: 'Patient Transport' },
            ]}
          />
          <InputField label="Driver Name" required value={fleetForm.driver_name} onChange={(e) => setFleetForm({ ...fleetForm, driver_name: e.target.value })} />
          <InputField
            label="Driver Phone (10 digits)"
            required
            maxLength={10}
            inputMode="numeric"
            placeholder="9850022004"
            value={fleetForm.driver_phone}
            onChange={(e) => setFleetForm({ ...fleetForm, driver_phone: e.target.value.replace(/\D/g, '').slice(0, 10) })}
          />
          <InputField
            label="Current Location"
            value={fleetForm.current_location}
            onChange={(e) => setFleetForm({ ...fleetForm, current_location: e.target.value })}
            placeholder="Main Emergency Bay"
          />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setFleetModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm" loading={submitting}>Register Vehicle</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
