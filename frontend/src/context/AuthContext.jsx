import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import api from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem('mediops_user') || sessionStorage.getItem('mediops_user');
    try {
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(true);
  const [systemStatus, setSystemStatus] = useState({
    database_mode: 'checking',
    ai_mode: 'checking',
    demo_data_present: true,
  });

  const refreshProfile = useCallback(async () => {
    const token = localStorage.getItem('mediops_token') || sessionStorage.getItem('mediops_token');
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const { data } = await api.get('/auth/me');
      setUser(data);
      const storage = localStorage.getItem('mediops_token') ? localStorage : sessionStorage;
      storage.setItem('mediops_user', JSON.stringify(data));
    } catch {
      localStorage.removeItem('mediops_token');
      localStorage.removeItem('mediops_user');
      sessionStorage.removeItem('mediops_token');
      sessionStorage.removeItem('mediops_user');
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchSystemStatus = useCallback(async () => {
    try {
      const { data } = await api.get('/health');
      setSystemStatus(data);
    } catch {
      setSystemStatus({ database_mode: 'offline', ai_mode: 'offline', demo_data_present: true });
    }
  }, []);

  useEffect(() => {
    refreshProfile();
    fetchSystemStatus();
  }, [refreshProfile, fetchSystemStatus]);

  const _storeSession = (data, rememberMe) => {
    const storage = rememberMe ? localStorage : sessionStorage;
    const otherStorage = rememberMe ? sessionStorage : localStorage;
    otherStorage.removeItem('mediops_token');
    otherStorage.removeItem('mediops_user');
    storage.setItem('mediops_token', data.access_token);
    storage.setItem('mediops_user', JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  };

  const login = async (identifier, password, rememberMe = true) => {
    const { data } = await api.post('/auth/login', { identifier, password });
    return _storeSession(data, rememberMe);
  };

  const loginWithOtp = async (email, otp, rememberMe = true) => {
    const { data } = await api.post('/auth/otp/login', { email, otp });
    return _storeSession(data, rememberMe);
  };

  const registerPatient = async (payload) => {
    const { data } = await api.post('/auth/register-patient', payload);
    localStorage.setItem('mediops_token', data.access_token);
    localStorage.setItem('mediops_user', JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  };

  const logout = async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // Ignore if token already expired
    }
    localStorage.removeItem('mediops_token');
    localStorage.removeItem('mediops_user');
    sessionStorage.removeItem('mediops_token');
    sessionStorage.removeItem('mediops_user');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, loginWithOtp, registerPatient, logout, refreshProfile, systemStatus, fetchSystemStatus }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
