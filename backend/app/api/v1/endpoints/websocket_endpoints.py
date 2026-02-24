"""
WebSocket Endpoints for Real-time Notifications - FIXED VERSION

Key Fixes:
1. Enhanced notification types for better client handling
2. Added error handling for connection issues
3. Better logging with emojis for visibility
4. Structured notification payloads
5. Connection health monitoring

Provides WebSocket connections for:
- Real-time supplier response notifications
- Workflow status updates
- Live conversation updates
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Dict, Set, Optional
from datetime import datetime
from loguru import logger
import json
import asyncio

router = APIRouter(prefix="/ws", tags=["websockets"])

# Active WebSocket connections
# Structure: {thread_id: {websocket1, websocket2, ...}}
active_connections: Dict[str, Set[WebSocket]] = {}


class ConnectionManager:
    """Manages WebSocket connections for conversations"""
    
    @staticmethod
    async def connect(websocket: WebSocket, thread_id: str):
        """Accept and register a new WebSocket connection"""
        try:
            await websocket.accept()
            
            if thread_id not in active_connections:
                active_connections[thread_id] = set()
            
            active_connections[thread_id].add(websocket)
            logger.success(
                f"✅ WebSocket connected | Thread: {thread_id} | "
                f"Total connections: {len(active_connections[thread_id])}"
            )
        except Exception as e:
            logger.error(f"❌ Failed to accept WebSocket connection: {e}")
            raise
    
    @staticmethod
    def disconnect(websocket: WebSocket, thread_id: str):
        """Remove a WebSocket connection"""
        if thread_id in active_connections:
            active_connections[thread_id].discard(websocket)
            
            remaining = len(active_connections[thread_id])
            
            # Clean up empty sets
            if not active_connections[thread_id]:
                del active_connections[thread_id]
                logger.info(f"🧹 Cleaned up empty connection set for thread: {thread_id}")
            else:
                logger.info(
                    f"❌ WebSocket disconnected | Thread: {thread_id} | "
                    f"Remaining: {remaining}"
                )
    
    @staticmethod
    async def send_message(thread_id: str, message: dict):
        """
        Send message to all connected clients for a thread
        
        Args:
            thread_id: Conversation thread ID
            message: Message dict to send
        """
        if thread_id not in active_connections:
            logger.debug(f"📭 No active connections for thread: {thread_id}")
            return
        
        connection_count = len(active_connections[thread_id])
        logger.debug(
            f"📤 Broadcasting to {connection_count} connection(s) | "
            f"Type: {message.get('type')} | Thread: {thread_id}"
        )
        
        disconnected = []
        successful = 0
        
        for websocket in active_connections[thread_id]:
            try:
                await websocket.send_json(message)
                successful += 1
            except Exception as e:
                logger.warning(f"⚠️ Failed to send to WebSocket client: {e}")
                disconnected.append(websocket)
        
        # Clean up disconnected clients
        for ws in disconnected:
            active_connections[thread_id].discard(ws)
        
        if disconnected:
            logger.warning(
                f"🧹 Removed {len(disconnected)} disconnected client(s) from thread: {thread_id}"
            )
        
        logger.success(
            f"✅ Broadcast complete | Sent: {successful}/{connection_count} | "
            f"Thread: {thread_id}"
        )
    
    @staticmethod
    def get_connection_count(thread_id: Optional[str] = None) -> int:
        """Get count of active connections"""
        if thread_id:
            return len(active_connections.get(thread_id, set()))
        return sum(len(conns) for conns in active_connections.values())


manager = ConnectionManager()


@router.websocket("/conversations/{thread_id}")
async def conversation_websocket(websocket: WebSocket, thread_id: str):
    """
    WebSocket endpoint for real-time conversation updates
    
    **Client Usage (JavaScript):**
    ```javascript
    const ws = new WebSocket('ws://localhost:8000/api/v1/ws/conversations/{thread_id}');
    
    ws.onopen = () => {
        console.log('Connected to conversation:', thread_id);
    };
    
    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        
        switch(data.type) {
            case 'connected':
                console.log('✅ Connection established');
                break;
            case 'supplier_response_received':
                console.log('📬 Supplier responded!');
                // Show notification, enable resume button
                break;
            case 'workflow_status_changed':
                console.log('🔄 Workflow status:', data.status);
                // Update UI status indicator
                break;
            case 'message_added':
                console.log('💬 New message:', data.content);
                // Add to chat UI
                break;
        }
    };
    
    ws.onerror = (error) => {
        console.error('WebSocket error:', error);
    };
    
    ws.onclose = () => {
        console.log('Disconnected from conversation');
    };
    
    // Heartbeat to keep connection alive
    setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
            ws.send('ping');
        }
    }, 30000); // Every 30 seconds
    ```
    
    **Message Types:**
    - `connected`: Initial connection confirmation
    - `supplier_response_received`: Supplier submitted response (ACTION REQUIRED)
    - `workflow_status_changed`: Workflow status update
    - `message_added`: New message in conversation
    - `pong`: Heartbeat response
    """
    await manager.connect(websocket, thread_id)
    
    try:
        # Send initial connection confirmation
        await websocket.send_json({
            "type": "connected",
            "thread_id": thread_id,
            "timestamp": datetime.utcnow().isoformat(),
            "message": "WebSocket connection established successfully",
            "active_connections": manager.get_connection_count(thread_id)
        })
        
        logger.info(f"📡 WebSocket session started for thread: {thread_id}")
        
        # Keep connection alive and listen for client messages
        while True:
            try:
                # Receive text from client (with timeout to prevent blocking)
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=300.0  # 5 minutes
                )
                
                logger.debug(f"📥 Received from client: {data[:50]}...")
                
                # Handle ping/pong for connection health
                if data.strip().lower() == "ping":
                    await websocket.send_json({
                        "type": "pong",
                        "timestamp": datetime.utcnow().isoformat(),
                        "thread_id": thread_id
                    })
                    logger.debug(f"🏓 Pong sent to thread: {thread_id}")
                
                # Handle client commands (extensible)
                elif data.startswith("{"):
                    try:
                        command = json.loads(data)
                        await handle_client_command(websocket, thread_id, command)
                    except json.JSONDecodeError:
                        logger.warning(f"⚠️ Invalid JSON from client: {data[:100]}")
                
            except asyncio.TimeoutError:
                # Send keep-alive ping from server
                try:
                    await websocket.send_json({
                        "type": "keep_alive",
                        "timestamp": datetime.utcnow().isoformat()
                    })
                    logger.debug(f"💓 Keep-alive sent to thread: {thread_id}")
                except:
                    logger.warning(f"⚠️ Failed to send keep-alive, closing connection")
                    break
            except Exception as e:
                logger.error(f"❌ Error receiving message: {e}")
                break
                
    except WebSocketDisconnect:
        logger.info(f"👋 Client disconnected gracefully: {thread_id}")
    except Exception as e:
        logger.error(f"❌ WebSocket error for thread {thread_id}: {e}", exc_info=True)
    finally:
        manager.disconnect(websocket, thread_id)
        logger.info(f"🔌 WebSocket session ended for thread: {thread_id}")


async def handle_client_command(websocket: WebSocket, thread_id: str, command: dict):
    """
    Handle commands sent from client
    
    Extensible for future client-initiated actions
    """
    cmd_type = command.get("type")
    
    if cmd_type == "status_check":
        # Client requesting current status
        try:
            from app.services.graph_manager import get_graph_manager
            graph_manager = get_graph_manager()
            
            state = await graph_manager.get_state(thread_id)
            is_paused = await graph_manager.is_workflow_paused(thread_id)
            
            await websocket.send_json({
                "type": "status_response",
                "thread_id": thread_id,
                "status": state.get("status") if state else "unknown",
                "is_paused": is_paused,
                "timestamp": datetime.utcnow().isoformat()
            })
        except Exception as e:
            logger.error(f"Failed to handle status_check: {e}")
    else:
        logger.debug(f"Unknown command type: {cmd_type}")


# ==============================================
# NOTIFICATION FUNCTIONS (called from services)
# ==============================================

async def notify_supplier_response(
    thread_id: str,
    request_id: str,
    supplier_response: str,
    response_type: str = None
):
    """
    ✅ CRITICAL: Notify all connected clients that supplier has responded
    
    Called from: supplier_request_service.submit_supplier_response()
    
    This triggers the buyer's UI to:
    1. Show a notification/alert
    2. Display the supplier's response
    3. Enable the "Resume Workflow" button
    
    Args:
        thread_id: Conversation thread ID
        request_id: Supplier request ID
        supplier_response: Full supplier response text
        response_type: Type of response (accept, counteroffer, reject, clarification, delay)
    """
    message = {
        "type": "supplier_response_received",
        "thread_id": thread_id,
        "request_id": request_id,
        "supplier_response_preview": supplier_response[:200] + ("..." if len(supplier_response) > 200 else ""),
        "full_response_length": len(supplier_response),
        "response_type": response_type,
        "timestamp": datetime.utcnow().isoformat(),
        "action_required": "resume_workflow",
        "action_description": "Supplier has responded. Review and resume workflow.",
        "suggested_action": {
            "label": "Review & Continue",
            "endpoint": f"/supplier/requests/{request_id}/resume-workflow",
            "method": "POST"
        }
    }
    
    await manager.send_message(thread_id, message)
    logger.success(
        f"🔔 Supplier response notification sent | "
        f"Thread: {thread_id} | Request: {request_id} | Type: {response_type}"
    )


async def notify_workflow_status(
    thread_id: str,
    status: str,
    is_paused: bool,
    next_step: str = None,
    intent: str = None
):
    """
    Notify clients of workflow status change
    
    Called when workflow transitions between states
    
    Args:
        thread_id: Conversation thread ID
        status: Current workflow status
        is_paused: Whether workflow is paused/interrupted
        next_step: Next step in workflow
        intent: Classified intent (get_quote, negotiate, etc.)
    """
    message = {
        "type": "workflow_status_changed",
        "thread_id": thread_id,
        "status": status,
        "is_paused": is_paused,
        "next_step": next_step,
        "intent": intent,
        "timestamp": datetime.utcnow().isoformat()
    }
    
    await manager.send_message(thread_id, message)
    logger.info(
        f"🔔 Workflow status notification sent | "
        f"Thread: {thread_id} | Status: {status} | Paused: {is_paused}"
    )


async def notify_message_added(
    thread_id: str,
    role: str,
    content: str,
    node: str = None
):
    """
    Notify clients that a new message was added to conversation
    
    Useful for live updates during workflow execution
    
    Args:
        thread_id: Conversation thread ID
        role: Message role (user/assistant/system)
        content: Message content
        node: Workflow node that generated the message
    """
    message = {
        "type": "message_added",
        "thread_id": thread_id,
        "message": {
            "role": role,
            "content": content[:500] + ("..." if len(content) > 500 else ""),
            "full_length": len(content)
        },
        "node": node,
        "timestamp": datetime.utcnow().isoformat()
    }
    
    await manager.send_message(thread_id, message)
    logger.debug(
        f"🔔 Message notification sent | "
        f"Thread: {thread_id} | Role: {role} | Node: {node}"
    )


async def notify_error(
    thread_id: str,
    error_message: str,
    error_type: str = "workflow_error",
    recoverable: bool = True
):
    """
    Notify clients of errors during workflow execution
    
    Args:
        thread_id: Conversation thread ID
        error_message: Error description
        error_type: Type of error
        recoverable: Whether the error is recoverable
    """
    message = {
        "type": "error",
        "thread_id": thread_id,
        "error": {
            "message": error_message,
            "type": error_type,
            "recoverable": recoverable
        },
        "timestamp": datetime.utcnow().isoformat()
    }
    
    await manager.send_message(thread_id, message)
    logger.error(
        f"🔔 Error notification sent | "
        f"Thread: {thread_id} | Type: {error_type}"
    )


# ==============================================
# MONITORING & UTILITY ENDPOINTS
# ==============================================

@router.get("/connections/active")
async def get_active_connections():
    """
    Get count of active WebSocket connections
    
    Useful for monitoring and debugging
    
    Returns:
        - Total number of threads with connections
        - Connections per thread
        - Total connection count
    """
    return {
        "total_threads": len(active_connections),
        "connections_by_thread": {
            thread_id: len(connections)
            for thread_id, connections in active_connections.items()
        },
        "total_connections": sum(len(conns) for conns in active_connections.values()),
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/connections/{thread_id}/status")
async def get_thread_connection_status(thread_id: str):
    """
    Check WebSocket connection status for a specific thread
    
    Returns:
        - Whether any clients are connected
        - Number of active connections
    """
    connection_count = manager.get_connection_count(thread_id)
    
    return {
        "thread_id": thread_id,
        "has_connections": connection_count > 0,
        "connection_count": connection_count,
        "timestamp": datetime.utcnow().isoformat()
    }