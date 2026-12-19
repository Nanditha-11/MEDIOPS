import { useEffect, useState, useCallback } from 'react';
import api from '../services/api';
import { formatApiError } from '../utils/errors';

export function usePatientPortal() {
  const [record, setRecord] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const { data } = await api.get('/patient-portal/my-record');
      setRecord(data);
    } catch (err) {
      setError(formatApiError(err, 'Unable to load your patient portal record.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return { record, loading, error, refresh };
}
