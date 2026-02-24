// src/api/client.js
// ============================================
// Axios API Client for REST Endpoints
// ============================================
// Used by: src/api/endpoints.js
// For streaming, see: src/services/conversationService.js

import axios from 'axios';
import { API_BASE_URL } from '../utils/constants';

// Create axios instance
const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 120000, // 2 minutes (for long-running workflows)
});

// Request interceptor (for adding auth tokens and tracking)
apiClient.interceptors.request.use(
  (config) => {
    // Add auth token if available
    const token = localStorage.getItem('auth_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    
    // Add request ID for tracking
    config.headers['X-Request-ID'] = `req_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    
    // Log in development mode
    if (import.meta.env.DEV) {
      console.log('📤 API Request:', {
        method: config.method?.toUpperCase(),
        url: config.url,
        data: config.data,
        params: config.params
      });
    }
    
    return config;
  },
  (error) => {
    console.error('Request Interceptor Error:', error);
    return Promise.reject(error);
  }
);

// Response interceptor (for error handling and data extraction)
apiClient.interceptors.response.use(
  (response) => {
    // Log in development mode
    if (import.meta.env.DEV) {
      console.log('📥 API Response:', {
        status: response.status,
        url: response.config.url,
        data: response.data
      });
    }
    
    // Return just the data from successful responses
    // API format: { success: true, data: {...}, request_id: "..." }
    return response.data;
  },
  (error) => {
    // Handle errors consistently
    if (error.response) {
      // Server responded with error status (4xx, 5xx)
      const errorMessage = 
        error.response.data?.error?.message ||  // Custom error format
        error.response.data?.detail ||          // FastAPI validation errors
        error.response.data?.message ||         // Generic message
        'Something went wrong';
      
      console.error('API Error:', {
        status: error.response.status,
        message: errorMessage,
        url: error.config?.url,
        method: error.config?.method
      });
      
      // Handle specific status codes
      if (error.response.status === 401) {
        console.warn('⚠️ Unauthorized - token may be expired');
        // Optional: Clear token and redirect
        // localStorage.removeItem('auth_token');
        // window.location.href = '/login';
      } else if (error.response.status === 404) {
        console.warn('Resource not found:', error.config?.url);
      } else if (error.response.status === 500) {
        console.error('Server error - please try again later');
      }
      
      return Promise.reject({
        message: errorMessage,
        status: error.response.status,
        code: error.response.data?.error?.code,
        details: error.response.data?.error?.details,
        requestId: error.response.data?.request_id,
      });
      
    } else if (error.request) {
      // Request made but no response received (network error)
      console.error('Network Error: No response received');
      return Promise.reject({
        message: 'No response from server. Please check your connection.',
        status: 0,
      });
      
    } else {
      // Something else happened in setting up the request
      console.error('Request Setup Error:', error.message);
      return Promise.reject({
        message: error.message || 'An unexpected error occurred',
        status: 0,
      });
    }
  }
);

export default apiClient;