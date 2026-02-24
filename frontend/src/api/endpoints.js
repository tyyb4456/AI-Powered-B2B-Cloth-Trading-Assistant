// src/api/endpoints.js
// ============================================
// REST API Endpoints (Non-Streaming)
// ============================================
// NOTE: For streaming, use conversationService.js instead
// This file is kept for backward compatibility and simple REST calls

import apiClient from './client';

// ============================================
// CONVERSATIONS API (non-streaming)
// ============================================

export const startConversation = (data) => {
  return apiClient.post('/conversations', {
    user_input: data.userInput,
    recipient_email: data.recipientEmail || null,
  });
};

export const getConversation = (threadId) => {
  return apiClient.get(`/conversations/${threadId}`);
};

export const getConversationComprehensive = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/comprehensive`);
};

export const getQuoteWorkflow = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/quote`);
};

export const getNegotiationWorkflow = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/negotiation`);
};

export const getConversationStatus = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/status`);
};

export const getExtractedParameters = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/extracted-parameters`);
};

export const getSuppliers = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/suppliers`);
};

export const selectSupplier = (threadId, supplierData) => {
  return apiClient.post(`/conversations/${threadId}/select-supplier`, supplierData);
};

export const getConversationMessages = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/messages`);
};

export const continueConversation = (threadId, userInput) => {
  return apiClient.post(`/conversations/${threadId}/continue`, {
    user_input: userInput,
  });
};

export const resumeConversation = (threadId, supplierResponse) => {
  return apiClient.post(`/conversations/${threadId}/resume`, {
    supplier_response: supplierResponse,
  });
};

export const listConversations = (params = {}) => {
  return apiClient.get('/conversations', {
    params: {
      limit: params.limit || 20,
    },
  });
};

// ============================================
// SUPPLIER RESPONSE WORKFLOW CONTROL
// ============================================

/**
 * Check if supplier response is available for a request
 */
export const checkSupplierResponse = (threadId, requestId) => {
  return apiClient.get(`/supplier/requests/${requestId}`);
};

/**
 * Manually resume workflow after supplier response
 */
export const resumeWorkflowFromSupplierResponse = (requestId) => {
  return apiClient.post(`/supplier/requests/${requestId}/resume-workflow`);
};

/**
 * Check if supplier response is available (for WebSocket alternative/fallback)
 */
export const checkSupplierResponseStatus = (threadId) => {
  return apiClient.get(`/conversations/${threadId}/supplier-response-status`);
};

// ============================================
// STREAMING API - DEPRECATED
// ============================================
// ⚠️ WARNING: These streaming functions are DEPRECATED
// Use conversationService.js instead for all streaming operations
// 
// Why deprecated?
// - Old XHR-based implementation
// - Not using smart continue/resume pattern
// - Missing proper error handling
// - Use conversationService.startStream() instead
// - Use conversationService.smartContinueStream() instead
// 
// These are kept only for backward compatibility
// and will be removed in future versions

/**
 * @deprecated Use conversationService.startStream() instead
 */
export const startConversationStream = (data, onEvent, onComplete, onError) => {
  console.warn('⚠️ startConversationStream is DEPRECATED. Use conversationService.startStream() instead');
  // Fallback implementation for backward compatibility
  throw new Error('This function is deprecated. Use conversationService.startStream() instead');
};

/**
 * @deprecated Use conversationService.smartContinueStream() instead
 */
export const continueConversationStream = (threadId, userInput, onEvent, onComplete, onError) => {
  console.warn('⚠️ continueConversationStream is DEPRECATED. Use conversationService.smartContinueStream() instead');
  throw new Error('This function is deprecated. Use conversationService.smartContinueStream() instead');
};

/**
 * @deprecated Use conversationService.smartContinueStream() instead
 */
export const resumeConversationStream = (threadId, requestId, onEvent, onComplete, onError) => {
  console.warn('⚠️ resumeConversationStream is DEPRECATED. Use conversationService.smartContinueStream() instead');
  throw new Error('This function is deprecated. Use conversationService.smartContinueStream() instead');
};

// ============================================
// HEALTH CHECK
// ============================================

export const healthCheck = () => {
  return apiClient.get('/health');
};