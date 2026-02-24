// src/services/conversationService.js
// ============================================
// RESTORED: Using XHR for proper SSE streaming (like old setup)
// ============================================
import api from './api';

/**
 * RESTORED: XHR-based SSE streaming (from old working setup)
 */
function createXHRStream(url, method, body, onEvent, onComplete, onError) {
  console.log('═══════════════════════════════════════════════════════');
  console.log('[XHR-SSE] STARTING NEW STREAM');
  console.log('[XHR-SSE] URL:', url);
  console.log('[XHR-SSE] Method:', method);
  console.log('[XHR-SSE] Body:', JSON.stringify(body, null, 2));
  console.log('═══════════════════════════════════════════════════════');
  
  const xhr = new XMLHttpRequest();
  xhr.open(method, url, true);
  xhr.setRequestHeader('Content-Type', 'application/json');
  
  // Add auth token if available
  const token = localStorage.getItem('auth_token');
  if (token) {
    xhr.setRequestHeader('Authorization', `Bearer ${token}`);
  }
  
  let lastIndex = 0;
  let capturedThreadId = null;
  let eventCount = 0;
  
  xhr.onprogress = () => {
    const newData = xhr.responseText.substring(lastIndex);
    lastIndex = xhr.responseText.length;
    
    if (newData) {
      console.log('─────────────────────────────────────────────────────');
      console.log(`[XHR-SSE] PROGRESS #${++eventCount}`);
      console.log(`[XHR-SSE] New bytes: ${newData.length}`);
      console.log(`[XHR-SSE] Total bytes so far: ${lastIndex}`);
      console.log('[XHR-SSE] Raw chunk:');
      console.log(newData.substring(0, 500));
      console.log('─────────────────────────────────────────────────────');
      
      const lines = newData.split('\n');
      console.log(`[XHR-SSE] Split into ${lines.length} lines`);
      
      for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        const trimmedLine = line.trim();
        
        console.log(`[XHR-SSE] Line ${i}:`, trimmedLine === '' ? '(empty)' : trimmedLine.substring(0, 100));
        
        if (trimmedLine === '') continue;
        
        if (trimmedLine.startsWith(': ping')) {
          console.log('[XHR-SSE] Skipping ping');
          continue;
        }
        
        if (trimmedLine.startsWith('data: ')) {
          const dataStr = trimmedLine.slice(6);
          console.log('[XHR-SSE]  Found data line!');
          console.log('[XHR-SSE]  Data string:', dataStr);
          
          try {
            const parsedData = JSON.parse(dataStr);
            console.log('[XHR-SSE]  Parsed successfully!');
            console.log('[XHR-SSE]  Parsed data:', JSON.stringify(parsedData, null, 2));
            
            const eventType = parsedData.type;
            console.log('[XHR-SSE]   Event type:', eventType);
            
            if (parsedData.thread_id) {
              if (!capturedThreadId) {
                capturedThreadId = parsedData.thread_id;
                console.log('[XHR-SSE] CAPTURED thread_id:', capturedThreadId);
              }
            }
            
            const event = { 
              type: eventType,
              data: parsedData
            };
            
            console.log('[XHR-SSE] CALLING onEvent with:', JSON.stringify(event, null, 2));
            onEvent(event);
            console.log('[XHR-SSE] onEvent callback completed');
            
          } catch (e) {
            console.error('[XHR-SSE] PARSE ERROR!');
            console.error('[XHR-SSE] Error:', e);
            console.error('[XHR-SSE] Raw data string:', dataStr);
            console.error('[XHR-SSE] Stack:', e.stack);
          }
        }
      }
    }
  };
  
  xhr.onload = () => {
    console.log('═══════════════════════════════════════════════════════');
    console.log('[XHR-SSE] STREAM COMPLETED (onload)');
    console.log('[XHR-SSE] Total events:', eventCount);
    console.log('[XHR-SSE] Captured thread_id:', capturedThreadId || '(none)');
    console.log('[XHR-SSE] Status:', xhr.status);
    console.log('[XHR-SSE] Total response length:', xhr.responseText.length);
    console.log('═══════════════════════════════════════════════════════');
    
    onComplete({ 
      status: 'completed',
      thread_id: capturedThreadId
    });
  };
  
  xhr.onerror = () => {
    console.error('═══════════════════════════════════════════════════════');
    console.error('[XHR-SSE] NETWORK ERROR');
    console.error('[XHR-SSE] Status:', xhr.status);
    console.error('[XHR-SSE] Ready state:', xhr.readyState);
    console.error('═══════════════════════════════════════════════════════');
    onError({ message: 'Network error' });
  };
  
  xhr.onabort = () => {
    console.log('═══════════════════════════════════════════════════════');
    console.log('[XHR-SSE] STREAM ABORTED');
    console.log('═══════════════════════════════════════════════════════');
  };
  
  console.log('[XHR-SSE] 📤 Sending request...');
  xhr.send(body ? JSON.stringify(body) : null);
  console.log('[XHR-SSE] Request sent!');
  
  return () => {
    console.log('[XHR-SSE] Cleanup called - aborting XHR');
    xhr.abort();
  };
}

export const conversationService = {
  // ============================================
  // STANDARD REST API CALLS (same as before)
  // ============================================

  start: async (data) => {
    return api.post('/conversations', {
      user_input: data.user_input,
      recipient_email: data.recipient_email || null,
    });
  },

  getComprehensive: async (threadId) => {
    return api.get(`/conversations/${threadId}/comprehensive`);
  },

  getStatus: async (threadId) => {
    return api.get(`/conversations/${threadId}/status`);
  },

  getMessages: async (threadId) => {
    return api.get(`/conversations/${threadId}/messages`);
  },

  getQuoteDetails: async (threadId) => {
    return api.get(`/conversations/${threadId}/quote`);
  },

  getNegotiationDetails: async (threadId) => {
    return api.get(`/conversations/${threadId}/negotiation`);
  },

  getExtractedParameters: async (threadId) => {
    return api.get(`/conversations/${threadId}/extracted-parameters`);
  },

  getSuppliers: async (threadId) => {
    return api.get(`/conversations/${threadId}/suppliers`);
  },

  list: async (params = {}) => {
    return api.get('/conversations', { params });
  },

  selectSupplier: async (threadId, supplierData) => {
    return api.post(`/conversations/${threadId}/select-supplier`, supplierData);
  },

  // ============================================
  // XHR SSE STREAMING (RESTORED from old setup)
  // ============================================

  /**
   * Start conversation with XHR streaming
   */
  startStream: (data, callbacks = {}) => {
    const url = `${api.defaults.baseURL}/conversations/stream`;
    console.log('[API] 🎬 startStream called');
    
    return new Promise((resolve) => {
      const cleanup = createXHRStream(
        url,
        'POST',
        {
          user_input: data.user_input,
          recipient_email: data.recipient_email || null,
        },
        (event) => {
          // Route events to callbacks
          const { type, data } = event;
          
          switch (type) {
            case 'connected':
              if (callbacks.onConnected) callbacks.onConnected(data);
              break;
            case 'message':
              if (callbacks.onMessage) callbacks.onMessage(data);
              break;
            case 'node_progress':
              if (callbacks.onNodeProgress) callbacks.onNodeProgress(data);
              break;
            case 'intent_classified':
              if (callbacks.onIntentClassified) callbacks.onIntentClassified(data);
              break;
            case 'parameters_extracted':
              if (callbacks.onParametersExtracted) callbacks.onParametersExtracted(data);
              break;
            case 'suppliers_found':
              if (callbacks.onSuppliersFound) callbacks.onSuppliersFound(data);
              break;
            case 'quote_generated':
              if (callbacks.onQuoteGenerated) callbacks.onQuoteGenerated(data);
              break;
            case 'message_drafted':
              if (callbacks.onMessageDrafted) callbacks.onMessageDrafted(data);
              break;
            case 'workflow_complete':
              if (callbacks.onWorkflowComplete) callbacks.onWorkflowComplete(data);
              break;
            case 'workflow_paused':
              if (callbacks.onWorkflowPaused) callbacks.onWorkflowPaused(data);
              break;
            case 'workflow_status':
              if (callbacks.onWorkflowStatus) callbacks.onWorkflowStatus(data);
              break;
            case 'error':
              if (callbacks.onError) callbacks.onError(data);
              break;
            default:
              console.log('[API] Unknown event:', type);
          }
        },
        (completeData) => {
          if (callbacks.onComplete) callbacks.onComplete(completeData);
        },
        (error) => {
          if (callbacks.onError) callbacks.onError(error);
        }
      );
      
      resolve({ close: cleanup });
    });
  },

  /**
   * Smart continue/resume with XHR streaming
   */
  smartContinueStream: (threadId, userInput, callbacks = {}) => {
    const url = `${api.defaults.baseURL}/conversations/${threadId}/stream/smart-continue`;
    console.log('[API] smartContinueStream called');
    console.log('[API] Thread ID:', threadId);
    console.log('[API] User input:', userInput);
    
    return new Promise((resolve) => {
      const cleanup = createXHRStream(
        url,
        'POST',
        { user_input: userInput },
        (event) => {
          const { type, data } = event;
          
          switch (type) {
            case 'connected':
              if (callbacks.onConnected) callbacks.onConnected(data);
              break;
            case 'message':
              if (callbacks.onMessage) callbacks.onMessage(data);
              break;
            case 'node_progress':
              if (callbacks.onNodeProgress) callbacks.onNodeProgress(data);
              break;
            case 'intent_classified':
              if (callbacks.onIntentClassified) callbacks.onIntentClassified(data);
              break;
            case 'parameters_extracted':
              if (callbacks.onParametersExtracted) callbacks.onParametersExtracted(data);
              break;
            case 'suppliers_found':
              if (callbacks.onSuppliersFound) callbacks.onSuppliersFound(data);
              break;
            case 'quote_generated':
              if (callbacks.onQuoteGenerated) callbacks.onQuoteGenerated(data);
              break;
            case 'message_drafted':
              if (callbacks.onMessageDrafted) callbacks.onMessageDrafted(data);
              break;
            case 'workflow_complete':
              if (callbacks.onWorkflowComplete) callbacks.onWorkflowComplete(data);
              break;
            case 'workflow_paused':
              if (callbacks.onWorkflowPaused) callbacks.onWorkflowPaused(data);
              break;
            case 'workflow_status':
              if (callbacks.onWorkflowStatus) callbacks.onWorkflowStatus(data);
              break;
            case 'error':
              if (callbacks.onError) callbacks.onError(data);
              break;
            default:
              console.log('[API] Unknown event:', type);
          }
        },
        (completeData) => {
          if (callbacks.onComplete) callbacks.onComplete(completeData);
        },
        (error) => {
          if (callbacks.onError) callbacks.onError(error);
        }
      );
      
      resolve({ close: cleanup });
    });
  },

  /**
   * Resume with supplier response
   */
  resumeWithSupplierResponseStream: (threadId, supplierResponse, callbacks = {}) => {
    const url = `${api.defaults.baseURL}/conversations/${threadId}/stream/resume`;
    console.log('[API] 🎬 resumeWithSupplierResponseStream called');
    
    return new Promise((resolve) => {
      const cleanup = createXHRStream(
        url,
        'POST',
        { supplier_response: supplierResponse },
        (event) => {
          const { type, data } = event;
          
          switch (type) {
            case 'message':
              if (callbacks.onMessage) callbacks.onMessage(data);
              break;
            case 'node_progress':
              if (callbacks.onNodeProgress) callbacks.onNodeProgress(data);
              break;
            case 'workflow_complete':
              if (callbacks.onWorkflowComplete) callbacks.onWorkflowComplete(data);
              break;
            case 'error':
              if (callbacks.onError) callbacks.onError(data);
              break;
            default:
              console.log('[API] Unknown event:', type);
          }
        },
        (completeData) => {
          if (callbacks.onComplete) callbacks.onComplete(completeData);
        },
        (error) => {
          if (callbacks.onError) callbacks.onError(error);
        }
      );
      
      resolve({ close: cleanup });
    });
  },

  // ============================================
  // WEBSOCKET CONNECTION
  // ============================================

  connectWebSocket: (threadId, handlers = {}) => {
    const baseUrl = api.defaults.baseURL;
    const wsUrl = baseUrl
      .replace('http://', 'ws://')
      .replace('https://', 'wss://');
    
    const ws = new WebSocket(`${wsUrl}/ws/conversations/${threadId}`);
    
    ws.onopen = () => {
      console.log('🔌 WebSocket connected:', threadId);
      if (handlers.onOpen) handlers.onOpen();
      
      const heartbeatInterval = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send('ping');
        } else {
          clearInterval(heartbeatInterval);
        }
      }, 30000);
      
      ws._heartbeatInterval = heartbeatInterval;
    };
    
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log('WebSocket message:', data.type);
        
        if (handlers.onMessage) handlers.onMessage(data);
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };
    
    ws.onerror = (error) => {
      console.error('WebSocket error:', error);
      if (handlers.onError) handlers.onError(error);
    };
    
    ws.onclose = () => {
      console.log('WebSocket disconnected:', threadId);
      if (ws._heartbeatInterval) clearInterval(ws._heartbeatInterval);
      if (handlers.onClose) handlers.onClose();
    };
    
    return ws;
  },
};

export default conversationService;