import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || '/api';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('mediops_token') || sessionStorage.getItem('mediops_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const p = window.location.pathname;
      const isPublic = p === '/' || p.startsWith('/login') || p === '/register';
      if (!isPublic) {
        localStorage.removeItem('mediops_token');
        localStorage.removeItem('mediops_user');
        sessionStorage.removeItem('mediops_token');
        sessionStorage.removeItem('mediops_user');
        window.location.href = '/';
      }
    }
    return Promise.reject(error);
  }
);

export default api;
