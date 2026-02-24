// src/pages/Conversation.jsx - FIXED VERSION
import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import conversationService from '../services/conversationService';
import ConversationMessages from '../components/conversation/ConversationMessages';
import ConversationInput from '../components/conversation/ConversationInput';
import ConnectionStatus from '../components/conversation/ConnectionStatus';
import { Info, Copy } from 'lucide-react';
import toast from 'react-hot-toast';

export default function Conversation() {
  const { threadId } = useParams();
  const navigate = useNavigate();

  const [messages, setMessages] = useState([]);
  const [streamingMessage, setStreamingMessage] = useState('');
  const [assistantThought, setAssistantThought] = useState('');
  const [currentMessageNode, setCurrentMessageNode] = useState(null);

  const [currentThreadId, setCurrentThreadId] = useState(threadId || null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isWaitingForSupplier, setIsWaitingForSupplier] = useState(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);

  const [connectionStatus, setConnectionStatus] = useState('connected');
  const [retryAttempt, setRetryAttempt] = useState(0);
  const [error, setError] = useState(null);

  const cleanupRef = useRef(null);
  const messagesEndRef = useRef(null);
  const lastUserInputRef = useRef('');
  const hasFinalized = useRef(false); // ✅ NEW: Track if message already finalized

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingMessage, assistantThought]);

  useEffect(() => {
    if (threadId) loadExistingConversation(threadId);
    return () => cleanupRef.current?.();
  }, [threadId]);

  useEffect(() => {
    if (!currentThreadId) return;
    
    const ws = conversationService.connectWebSocket(currentThreadId, {
      onMessage: (data) => {
        console.log('📨 WebSocket notification:', data.type);
        
        if (data.type === 'supplier_response_received') {
          toast.success('Supplier has responded! Review and continue.');
          setIsWaitingForSupplier(false);
          
          if (data.supplier_response_preview) {
            setMessages((prev) => [
              ...prev,
              {
                id: `supplier_${Date.now()}`,
                from: 'supplier',
                content: data.supplier_response_preview,
                type: 'supplier',
                timestamp: new Date().toISOString(),
                status: 'complete',
              },
            ]);
          }
        }
      },
      onError: (error) => console.error('WebSocket error:', error)
    });
    
    return () => ws?.close();
  }, [currentThreadId]);

  const loadExistingConversation = async (tid) => {
    setIsLoadingHistory(true);
    try {
      const response = await conversationService.getMessages(tid);
      
      if (response.data?.messages) {
        setMessages(
          response.data.messages.map((msg) => ({
            id: msg.id || `msg_${Date.now()}_${Math.random()}`,
            from: msg.role === 'user' ? 'user' : 'assistant',
            content: msg.content,
            type: msg.type || 'assistant',
            timestamp: msg.timestamp || new Date().toISOString(),
            status: 'complete',
          }))
        );
      }
      setCurrentThreadId(tid);
    } catch (err) {
      console.error('Failed to load conversation:', err);
      setError('Failed to load conversation history');
      toast.error('Failed to load conversation');
    } finally {
      setIsLoadingHistory(false);
    }
  };

  const addUserMessage = (content) => {
    const userMessage = {
      id: `user_${Date.now()}`,
      from: 'user',
      content,
      type: 'user',
      timestamp: new Date().toISOString(),
      status: 'complete',
    };
    setMessages((prev) => [...prev, userMessage]);
  };

  // ============================================
  // ✅ HELPER: Finalize current streaming message
  // ============================================
  const finalizeStreamingMessage = () => {
    // ✅ Only finalize once
    if (hasFinalized.current || !streamingMessage.trim()) {
      return;
    }

    console.log('✅ Finalizing streaming message:', streamingMessage.substring(0, 50) + '...');
    
    setMessages((prev) => [
      ...prev,
      {
        id: `msg_${Date.now()}_${Math.random()}`,
        from: 'assistant',
        content: streamingMessage,
        type: 'assistant',
        timestamp: new Date().toISOString(),
        status: 'complete',
      },
    ]);
    
    setStreamingMessage('');
    hasFinalized.current = true;
  };

  // ============================================
  // 🧠 UNIFIED STREAMING HANDLER
  // ============================================
  const handleStream = (userInput, isNewConversation = false) => {
    lastUserInputRef.current = userInput;
    
    // Only add user message if it's not a resume
    if (userInput !== 'resume' && userInput.trim()) {
      addUserMessage(userInput);
    }
    
    setIsStreaming(true);
    setError(null);
    setIsWaitingForSupplier(false);
    setConnectionStatus('connected');
    setStreamingMessage('');
    setCurrentMessageNode(null);
    hasFinalized.current = false; // ✅ Reset flag

    const streamMethod = isNewConversation
      ? conversationService.startStream({ user_input: userInput }, buildCallbacks())
      : conversationService.smartContinueStream(currentThreadId, userInput, buildCallbacks());

    streamMethod.then((controller) => {
      cleanupRef.current = () => controller?.close?.();
    }).catch((err) => {
      console.error('Stream error:', err);
      setError('Failed to process message');
      setIsStreaming(false);
      toast.error('Failed to process message');
    });
  };

  // ============================================
  // 📦 UNIFIED CALLBACKS - FIXED VERSION
  // ============================================
  const buildCallbacks = () => {
  // ✅ Track accumulated message locally
  let accumulatedMessage = '';
  let lastNode = null;

  return {
    onMessage: (data) => {
      if (!data || !data.content) return;
      
      const content = data.content;
      if (content.trim() === lastUserInputRef.current.trim()) return;
      
      const messageNode = data.node || 'default';
      
      // ✅ Node changed - finalize accumulated message
      if (lastNode && lastNode !== messageNode && accumulatedMessage.trim()) {
        console.log('🔄 Node changed, finalizing:', lastNode, '→', messageNode);
        
        // Finalize the accumulated message
        setMessages((prev) => [
          ...prev,
          {
            id: `msg_${Date.now()}_${Math.random()}`,
            from: 'assistant',
            content: accumulatedMessage,
            type: 'assistant',
            timestamp: new Date().toISOString(),
            status: 'complete',
          },
        ]);
        
        // Reset accumulator
        accumulatedMessage = '';
        setStreamingMessage('');
      }
      
      // Update tracking
      lastNode = messageNode;
      
      // Accumulate new content
      accumulatedMessage += content;
      setStreamingMessage(accumulatedMessage);
    },
    
    onNodeProgress: (data) => {
      console.log('📄 Node progress:', data.node, data.status);
      
      if (data.status) {
        setAssistantThought((prev) => 
          prev ? `${prev}\n→ ${data.node}: ${data.status}` : `→ ${data.node}: ${data.status}`
        );
      }
    },
    
    onIntentClassified: (data) => {
      console.log('✅ Intent:', data.intent);
      setAssistantThought((prev) => 
        prev ? `${prev}\n→ Intent: ${data.intent}` : `→ Intent: ${data.intent}`
      );
    },
    
    onSuppliersFound: (data) => {
      console.log('✅ Suppliers found:', data.count);
      setAssistantThought((prev) => 
        prev ? `${prev}\n→ Found ${data.count} suppliers` : `→ Found ${data.count} suppliers`
      );
    },
    
    onWorkflowComplete: (data) => {
      console.log('✅ Workflow complete');
      
      // Finalize any remaining accumulated message
      if (accumulatedMessage.trim()) {
        setMessages((prev) => [
          ...prev,
          {
            id: `msg_${Date.now()}_${Math.random()}`,
            from: 'assistant',
            content: accumulatedMessage,
            type: 'assistant',
            timestamp: new Date().toISOString(),
            status: 'complete',
          },
        ]);
        accumulatedMessage = '';
        setStreamingMessage('');
      }
      
      // Finalize thoughts
      if (assistantThought.trim()) {
        setMessages((prev) => [
          ...prev,
          {
            id: `thought_${Date.now()}_${Math.random()}`,
            from: 'assistant',
            content: assistantThought,
            type: 'assistant_thought',
            timestamp: new Date().toISOString(),
            status: 'complete',
          },
        ]);
        setAssistantThought('');
      }
      
      setIsStreaming(false);
      setIsWaitingForSupplier(false);
      setCurrentMessageNode(null);
      
      if (data.thread_id && !currentThreadId) {
        setCurrentThreadId(data.thread_id);
        navigate(`/conversation/${data.thread_id}`, { replace: true });
      }
    },
    
    onWorkflowPaused: (data) => {
      console.log('⏸️ Paused');
      
      // Finalize accumulated message
      if (accumulatedMessage.trim()) {
        setMessages((prev) => [
          ...prev,
          {
            id: `msg_${Date.now()}_${Math.random()}`,
            from: 'assistant',
            content: accumulatedMessage,
            type: 'assistant',
            timestamp: new Date().toISOString(),
            status: 'complete',
          },
        ]);
        accumulatedMessage = '';
        setStreamingMessage('');
      }
      
      setIsWaitingForSupplier(true);
      setIsStreaming(false);
      setCurrentMessageNode(null);
    },
    
    onWorkflowStatus: (data) => {
      if (data.status === 'awaiting_supplier_response') {
        setIsWaitingForSupplier(true);
      }
    },
    
    onError: (data) => {
      console.error('❌ Error:', data);
      setError(data.error || 'An error occurred');
      setIsStreaming(false);
      setConnectionStatus('error');
      setCurrentMessageNode(null);
      accumulatedMessage = '';
      toast.error('Error: ' + (data.error || 'Unknown'));
    },
    
    onComplete: (completeData) => {
      console.log('🏁 Complete');
      
      // Final cleanup - finalize any remaining message
      if (accumulatedMessage.trim()) {
        setMessages((prev) => [
          ...prev,
          {
            id: `msg_${Date.now()}_${Math.random()}`,
            from: 'assistant',
            content: accumulatedMessage,
            type: 'assistant',
            timestamp: new Date().toISOString(),
            status: 'complete',
          },
        ]);
        accumulatedMessage = '';
        setStreamingMessage('');
      }
      
      setIsStreaming(false);
      setConnectionStatus('connected');
      setCurrentMessageNode(null);
      
      if (completeData.thread_id && !currentThreadId) {
        setCurrentThreadId(completeData.thread_id);
        navigate(`/conversation/${completeData.thread_id}`, { replace: true });
      }
    },
    
    onClose: () => {
      console.log('🔌 Closed');
      setConnectionStatus('connected');
      setIsStreaming(false);
      setCurrentMessageNode(null);
      accumulatedMessage = '';
    }
  };
};

  // ============================================
  // 🎯 PUBLIC HANDLERS
  // ============================================
  const handleSubmit = (userInput) => {
    if (!userInput.trim() || isStreaming) return;
    
    if (!currentThreadId) {
      handleStream(userInput, true);
    } else {
      handleStream(userInput, false);
    }
  };

  const handleResume = () => {
    if (isStreaming) return;
    handleStream('resume', false);
  };

  const handleNewConversation = () => {
    cleanupRef.current?.();
    setMessages([]);
    setCurrentThreadId(null);
    setIsStreaming(false);
    setIsWaitingForSupplier(false);
    setStreamingMessage('');
    setAssistantThought('');
    setCurrentMessageNode(null);
    setError(null);
    setConnectionStatus('connected');
    hasFinalized.current = false;
    navigate('/conversation');
  };

  const handleCopyConversation = () => {
    const text = messages
      .map((msg) => {
        const sender = msg.from === 'user' ? 'You' : msg.from === 'assistant' ? 'AI' : 'Supplier';
        return `${sender}: ${msg.content}`;
      })
      .join('\n\n');
    navigator.clipboard.writeText(text);
    toast.success('Conversation copied!');
  };

  return (
    <div className="flex flex-col h-screen bg-neutral-50">
      <ConnectionStatus status={connectionStatus} retryAttempt={retryAttempt} />

      {/* Header */}
      <div className="px-6 py-3 border-b border-neutral-400 bg-white flex-shrink-0">
        <div className="max-w-6xl mx-auto flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-black">
              {currentThreadId ? 'Conversation' : 'Start a conversation'}
            </h1>
            <p className="text-neutral-500 mt-1">
              Get supplier info, request a quote, and negotiate — all from this page.
            </p>
          </div>

          {currentThreadId && (
            <div className="flex items-center gap-2">
              {messages.length > 0 && (
                <button
                  onClick={handleCopyConversation}
                  className="px-3 py-2 text-sm font-medium text-black hover:text-neutral-900 hover:bg-neutral-100 rounded-lg flex items-center gap-2"
                >
                  <Copy size={16} />
                  Copy
                </button>
              )}
              <button
                onClick={() => navigate(`/conversation/${currentThreadId}/details`)}
                className="px-3 py-2 text-sm font-medium text-neutral-600 hover:text-neutral-900 hover:bg-neutral-100 rounded-lg flex items-center gap-2"
              >
                <Info size={16} />
                Details
              </button>
              <button
                onClick={handleNewConversation}
                className="px-4 py-2 text-sm font-medium text-primary-600 hover:text-primary-700 hover:bg-primary-50 rounded-lg"
              >
                New Conversation
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-hidden">
        <div className="h-full overflow-y-auto px-6">
          <ConversationMessages
            messages={messages}
            streamingMessage={streamingMessage}
            assistantThought={assistantThought}
            error={error}
            messagesEndRef={messagesEndRef}
            isLoading={isLoadingHistory}
          />
        </div>
      </div>

      {/* Input */}
      <div className="border-t border-neutral-200 bg-white flex-shrink-0">
        <div className="max-w-4xl mx-auto px-6 py-4">
          <ConversationInput
            onSubmit={handleSubmit}
            onResume={handleResume}
            disabled={isStreaming}
            isWaitingForSupplier={isWaitingForSupplier}
            placeholder={
              isWaitingForSupplier
                ? 'Waiting for supplier response...'
                : 'Type your message...'
            }
          />
        </div>
      </div>
    </div>
  );
}