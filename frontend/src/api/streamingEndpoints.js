// src/api/streamingEndpoints.js
// ============================================
// ⚠️ DEPRECATED FILE ⚠️
// ============================================
// This file is DEPRECATED and should not be used.
// 
// For streaming operations, use:
// import conversationService from '../services/conversationService';
// 
// Migration guide:
// - startConversationStream() → conversationService.startStream()
// - continueConversationStream() → conversationService.smartContinueStream()
// - resumeConversationStream() → conversationService.smartContinueStream()
// 
// Why deprecated?
// - Old SSEStreamHandler approach is replaced with modern fetch + streaming
// - Smart continue/resume pattern is now built-in
// - Better error handling and reconnection logic
// - Cleaner callback-based API
//
// This file will be removed in a future version.
// ============================================

console.warn('⚠️ streamingEndpoints.js is DEPRECATED. Use conversationService instead.');

// Export dummy functions that throw errors
export const startConversationStream = () => {
  throw new Error('This function is deprecated. Use conversationService.startStream() instead');
};

export const continueConversationStream = () => {
  throw new Error('This function is deprecated. Use conversationService.smartContinueStream() instead');
};

export const resumeConversationStream = () => {
  throw new Error('This function is deprecated. Use conversationService.smartContinueStream() instead');
};