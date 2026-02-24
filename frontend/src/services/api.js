// src/services/api.js
// ============================================
// Axios API Client - UPDATED
// ============================================

import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8001/api/v1';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000, // 2 minutes for quote generation
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor (for auth tokens later)
api.interceptors.request.use(
  (config) => {
    // Add request ID for tracking
    config.headers['X-Request-ID'] = `req_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    
    // Add auth token if available
    const token = localStorage.getItem('auth_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    
    // Log request in development
    if (import.meta.env.DEV) {
      console.log('📤 API Request:', {
        method: config.method.toUpperCase(),
        url: config.url,
        data: config.data,
      });
    }
    
    return config;
  },
  (error) => {
    console.error('Request Error:', error);
    return Promise.reject(error);
  }
);

// Response interceptor (for error handling)
api.interceptors.response.use(
  (response) => {
    // Log response in development
    if (import.meta.env.DEV) {
      console.log('📥 API Response:', {
        status: response.status,
        url: response.config.url,
        data: response.data,
      });
    }
    
    // Return the data directly for cleaner usage
    // API responses follow format: { success, data, error, request_id }
    return response.data;
  },
  (error) => {
    // Handle errors consistently
    const message = error.response?.data?.error?.message 
      || error.response?.data?.detail // FastAPI validation errors
      || error.message 
      || 'An error occurred';
    
    const status = error.response?.status;
    
    console.error('API Error:', {
      status,
      message,
      url: error.config?.url,
      method: error.config?.method,
    });
    
    // Handle specific error codes
    if (status === 401) {
      // Unauthorized - redirect to login if needed
      console.warn('Unauthorized - token may be expired');
      // localStorage.removeItem('auth_token');
      // window.location.href = '/login';
    } else if (status === 404) {
      console.warn('Resource not found:', error.config?.url);
    } else if (status === 500) {
      console.error('Server error - please try again later');
    }
    
    // Return structured error
    return Promise.reject({
      message,
      status,
      data: error.response?.data,
      requestId: error.response?.data?.request_id,
    });
  }
);

// ============================================
// UTILITY FUNCTIONS
// ============================================

/**
 * Create an AbortController for cancellable requests
 * @returns {Object} - { signal, abort }
 */
export const createAbortController = () => {
  const controller = new AbortController();
  return {
    signal: controller.signal,
    abort: () => controller.abort(),
  };
};

/**
 * Make a cancellable request
 * @param {Function} requestFn - Axios request function
 * @param {AbortSignal} signal - Abort signal
 * @returns {Promise}
 */
export const makeCancellableRequest = (requestFn, signal) => {
  return requestFn({ signal });
};

/**
 * Get full URL for SSE/WebSocket endpoints
 * @param {string} path - Endpoint path
 * @returns {string} - Full URL
 */
export const getFullUrl = (path) => {
  return `${API_BASE_URL}${path}`;
};

/**
 * Get WebSocket URL (converts http to ws)
 * @param {string} path - Endpoint path
 * @returns {string} - WebSocket URL
 */
export const getWebSocketUrl = (path) => {
  const wsBase = API_BASE_URL.replace('http://', 'ws://').replace('https://', 'wss://');
  return `${wsBase}${path}`;
};

// ============================================
// HEALTH CHECK
// ============================================

/**
 * Check API health
 * @returns {Promise<Object>}
 */
export const checkHealth = async () => {
  try {
    const response = await api.get('/health');
    return { healthy: true, ...response };
  } catch (error) {
    return { healthy: false, error: error.message };
  }
};

export default api;