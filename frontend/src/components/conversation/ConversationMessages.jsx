// src/components/conversation/ConversationMessages.jsx
import { useRef, useEffect, useState } from 'react';
import { Lightbulb, CheckCircle } from 'lucide-react';

export default function ConversationMessages({
  messages = [],
  streamingMessage,
  assistantThought,
  error,
  messagesEndRef,
  isLoading,
  onAction,
}) {
  const containerRef = useRef(null);
  const [expandedCards, setExpandedCards] = useState({});
  const toggleCard = (id) => setExpandedCards(prev => ({ ...prev, [id]: !prev[id] }));

  // Auto-scroll
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingMessage, assistantThought]);

  // Merge messages
  const allMessages = [...messages];
  if (streamingMessage) {
    allMessages.push({
      id: 'streaming',
      from: 'assistant',
      content: streamingMessage,
      type: 'assistant',
      status: 'streaming',
      timestamp: new Date().toISOString(),
    });
  }
  if (assistantThought) {
    allMessages.push({
      id: 'thought',
      from: 'assistant',
      content: assistantThought,
      type: 'assistant_thought',
      status: 'complete',
      timestamp: new Date().toISOString(),
    });
  }

  return (
    <div className="flex-1 overflow-y-auto pr-2 space-y-4 mt-5">
      {/* Empty state */}
      {allMessages.length === 0 && !isLoading && !error && (
        <p className="text-gray-400 text-center mt-4">Start the conversation below.</p>
      )}

      {/* Loading state */}
      {isLoading && (
        <div className="flex items-center justify-center gap-3 text-gray-500 py-8">
          <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-primary-600"></div>
          <span>Loading conversation history...</span>
        </div>
      )}

      {/* Error state */}
      {error && (
        <div className="mx-auto max-w-lg">
          <div className="bg-red-50 border border-red-200 rounded-lg p-4">
            <div className="flex items-start gap-3">
              <svg className="w-5 h-5 text-red-600 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <div>
                <h3 className="text-sm font-medium text-red-800">Error</h3>
                <p className="text-sm text-red-700 mt-1">{error}</p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Messages */}
      {allMessages.map((msg) => {
        const isUser = msg.from === 'user';
        const isAI = msg.from === 'assistant';
        const isSupplier = msg.from === 'supplier';
        const isThought = msg.type === 'assistant_thought';

        // Avatar
        const avatar = (
          <div className="relative flex shrink-0 overflow-hidden rounded-full w-8 h-8 bg-gray-100 border p-1 items-center justify-center">
            {isUser ? (
              <svg width="20" height="20" viewBox="0 0 16 16" fill="black">
                <path d="M8 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm2-3a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm4 8c0 1-1 1-1 1H3s-1 0-1-1 1-4 6-4 6 3 6 4Zm-1-.004c-.001-.246-.154-.986-.832-1.664C11.516 10.68 10.289 10 8 10c-2.29 0-3.516.68-4.168 1.332-.678.678-.83 1.418-.832 1.664h10Z" />
              </svg>
            ) : isSupplier ? (
              // Supplier avatar icon
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M20 7h-9" />
                <path d="M14 17H5" />
                <circle cx="17" cy="17" r="3" />
                <circle cx="7" cy="7" r="3" />
              </svg>
            ) : (
              // AI assistant icon
              <svg width="20" height="20" viewBox="0 0 24 24" fill="black">
                <path d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
              </svg>
            )}
          </div>
        );

        // Message bubble classes
        const bubbleClass = `p-4 rounded-xl max-w-[75%] whitespace-pre-wrap ${
          isUser 
            ? 'bg-blue-50 ml-auto' 
            : isSupplier 
              ? 'bg-purple-50 border border-purple-200' 
              : 'bg-gray-100'
        }`;

        return (
          <div key={msg.id} className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'} text-gray-700 text-sm`}>
            {avatar}
            <div className={bubbleClass}>
              {/* Supplier badge */}
              {isSupplier && (
                <div className="flex items-center gap-2 mb-2 pb-2 border-b border-purple-200">
                  <span className="text-xs font-semibold text-purple-700 bg-purple-100 px-2 py-0.5 rounded-full">
                    Supplier Response
                  </span>
                </div>
              )}

              {/* Message content */}
              {isThought ? (
                <div className="flex items-start gap-2">
                  <Lightbulb className="w-4 h-4 mt-1 text-yellow-700" />
                  {msg.content}
                </div>
              ) : msg.suppliers || msg.quote_id ? (
                <div className="space-y-1">
                  <div className="font-semibold flex items-center gap-1">
                    <CheckCircle className="w-4 h-4 text-green-600" /> AI Suggested Quote
                  </div>
                  {expandedCards[msg.id] && msg.suppliers && (
                    <div className="space-y-1">
                      {msg.suppliers.map((s, idx) => (
                        <div key={idx} className="p-2 bg-gray-50 border rounded flex justify-between items-center text-sm">
                          <div>
                            <p className="font-medium">{s.name}</p>
                            <p>Price: ${s.price_per_unit} / {s.unit}</p>
                          </div>
                          <button
                            className="text-xs text-primary-600 hover:underline"
                            onClick={() => onAction?.('send_to_supplier', msg.id, s)}
                          >
                            Send
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                  {msg.quote_id && (
                    <div className="p-2 bg-gray-50 border rounded text-sm">
                      Quote ID: <span className="font-medium">{msg.quote_id}</span>
                    </div>
                  )}
                  <div className="flex gap-2 mt-2">
                    <button 
                      className="px-2 py-1 bg-green-100 text-green-800 rounded text-sm hover:bg-green-200" 
                      onClick={() => onAction?.('approve', msg.id)}
                    >
                      Approve
                    </button>
                    <button 
                      className="px-2 py-1 bg-yellow-100 text-yellow-800 rounded text-sm hover:bg-yellow-200" 
                      onClick={() => onAction?.('clarify', msg.id)}
                    >
                      Ask Clarification
                    </button>
                  </div>
                </div>
              ) : (
                <div className="relative">
                  {msg.content}
                  {/* Streaming indicator */}
                  {msg.status === 'streaming' && (
                    <span className="inline-flex ml-2">
                      <span className="animate-pulse">▊</span>
                    </span>
                  )}
                </div>
              )}
            </div>
          </div>
        );
      })}
      <div ref={messagesEndRef} />
    </div>
  );
}