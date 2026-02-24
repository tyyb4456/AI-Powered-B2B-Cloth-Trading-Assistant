"""
Complete Conversation API Endpoints - FIXED VERSION

Properly aligned with graph_builder.py, graph_manager.py, and conversation_service.py patterns.

Key Fixes:
1. Uses smart_resume_or_continue() for all resume/continue operations
2. Proper interrupt handling matching graph_builder.py patterns
3. Consistent service layer usage
4. Simplified supplier response handling
"""
from typing import Optional, AsyncIterator
import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from loguru import logger

from app.schemas.conversation_schemas import (
    ConversationComprehensiveResponse,
    QuoteWorkflowResponse,
    NegotiationWorkflowResponse,
    StartConversationRequest,
    ResumeConversationRequest,
    ContinueConversationRequest,
)
from app.schemas.base import APIResponse
from app.utils.response import (
    success_response,
    created_response,
    not_found_response,
    error_response
)
from app.api.deps import (
    get_request_id,
    get_current_user,
    validate_thread_exists
)
from app.services.conversation_service import (
    get_enhanced_conversation_service,
    EnhancedConversationService
)
from datetime import datetime

router = APIRouter(prefix="/conversations", tags=["conversations"])


# ============================================
# DEPENDENCY INJECTION
# ============================================

def get_enhanced_service_dep() -> EnhancedConversationService:
    """Dependency for injecting EnhancedConversationService"""
    return get_enhanced_conversation_service()


# ============================================
# SSE EVENT FORMATTING UTILITIES
# ============================================

def format_sse_event(event_type: str, data: dict) -> str:
    """
    Format data as Server-Sent Event with explicit keepalive
    
    Format includes comment to trigger buffer flush
    """
    # Include event type INSIDE the data
    data_with_type = {"type": event_type, **data}
    json_data = json.dumps(data_with_type, default=str)
    
    # Add a comment line BEFORE the data to force buffer flush
    # Comments are ignored by SSE parsers but force TCP packet transmission
    event_str = f": ping\ndata: {json_data}\n\n"
    
    logger.debug(f"[SSE] Formatting event: {event_type}, length: {len(event_str)}")
    
    return event_str


async def stream_workflow_events(
    service: EnhancedConversationService,
    thread_id: str,
    initial_state: Optional[dict] = None,
    user_input: Optional[str] = None,
    workflow_type: str = "start"
) -> AsyncIterator[bytes]:
    """
    Stream workflow execution events as SSE
    
    FIXED: Now uses proper graph_manager methods matching graph_builder.py patterns
    
    Args:
        service: EnhancedConversationService instance
        thread_id: Conversation thread ID
        initial_state: Initial state for new workflows
        user_input: User input for resume/continue operations
        workflow_type: One of "start", "resume", "continue"
    """
    try:
        # Send connection established event
        event_data = format_sse_event("connected", {
            "thread_id": thread_id,
            "workflow_type": workflow_type,
            "timestamp": datetime.utcnow().isoformat()
        })
        logger.info(f"[SSE] Sending connected event, size: {len(event_data)}")
        yield event_data.encode('utf-8')
        await asyncio.sleep(0.1)  # Force immediate flush to client
        
        logger.info(f"[SSE] Starting {workflow_type} stream for thread: {thread_id}")
        
        # ✅ FIXED: Use appropriate graph_manager method based on workflow type
        if workflow_type == "start":
            # New workflow - use execute_workflow
            events_generator = service.graph_manager.execute_workflow(
                thread_id, 
                initial_state
            )
        elif workflow_type in ["resume", "continue"]:
            # Use smart_resume_or_continue for both resume and continue
            # This matches the pattern in graph_builder.py
            events_generator = service.graph_manager.smart_resume_or_continue(
                thread_id,
                user_input
            )
        else:
            raise ValueError(f"Unknown workflow_type: {workflow_type}")
        
        # Process workflow events
        async for event in events_generator:
            logger.debug(f"[SSE] Raw event type: {type(event)}")
            
            # FIXED: Handle status/error responses from smart_resume_or_continue
            if isinstance(event, dict) and "status" in event:
                # This is a status response (awaiting_clarification, awaiting_confirmation, etc.)
                status_type = event.get("status")
                interrupt_type = event.get("interrupt_type")
                
                logger.info(f"[SSE] Status event: {status_type}, interrupt: {interrupt_type}")
                
                # Send appropriate status event
                event_data = format_sse_event("workflow_status", {
                    "status": status_type,
                    "interrupt_type": interrupt_type,
                    "message": event.get("message"),
                    "node": event.get("node")
                })
                yield event_data.encode('utf-8')
                await asyncio.sleep(0.1)
                
                # If this is a final status (no user_input provided), close stream
                if not user_input:
                    event_data = format_sse_event("workflow_paused", {
                        "thread_id": thread_id,
                        "status": status_type,
                        "message": "Workflow paused, awaiting input"
                    })
                    yield event_data.encode('utf-8')
                    break
                
                continue
            
            # Check for errors
            if isinstance(event, dict) and "error" in event:
                logger.error(f"[SSE] Workflow error: {event['error']}")
                event_data = format_sse_event("error", {
                    "thread_id": thread_id,
                    "error": str(event["error"])
                })
                yield event_data.encode('utf-8')
                await asyncio.sleep(0.1)
                break

            # Skip LangGraph tuple events (these are commands like interrupts, not state updates)
            if isinstance(event, tuple):
                logger.debug(f"[SSE] Skipping LangGraph command tuple")
                continue
            
            # LangGraph format: {"node_name": {...state_updates...}}
            if not isinstance(event, dict) or not event:
                logger.warning(f"[SSE] Skipping invalid event: {type(event)}")
                continue
            
            # Extract node name (first key)
            node_name = next(iter(event.keys()))
            node_data = event[node_name]
            
            logger.info(f"[SSE] Processing node: {node_name}")
            
            # Ensure node_data is a dict
            if not isinstance(node_data, dict):
                logger.warning(f"[SSE] Node data is not dict: {type(node_data)}")
                if hasattr(node_data, 'model_dump'):
                    node_data = node_data.model_dump()
                elif hasattr(node_data, 'dict'):
                    node_data = node_data.dict()
                else:
                    logger.warning(f"[SSE] Cannot convert node_data to dict, skipping")
                    continue
            
            # Send node progress event
            event_data = format_sse_event("node_progress", {
                "node": node_name,
                "status": node_data.get("status", "processing"),
                "intent": node_data.get("intent"),
                "next_step": node_data.get("next_step")
            })
            logger.info(f"[SSE] Sending node_progress event")
            yield event_data.encode('utf-8')
            await asyncio.sleep(0.15)
            
            # Extract and send messages
            messages = node_data.get("messages")
            if messages:
                logger.debug(f"[SSE] Found messages: {type(messages)}")
                
                if isinstance(messages, list):
                    message_list = messages
                elif isinstance(messages, str):
                    message_list = [messages]
                elif hasattr(messages, '__iter__'):
                    message_list = list(messages)
                else:
                    message_list = [messages]
                
                for msg in message_list:
                    msg_content = None
                    msg_role = "assistant"
                    
                    if isinstance(msg, dict):
                        msg_content = msg.get("content", "")
                        msg_role = msg.get("role", "assistant")
                    elif isinstance(msg, str):
                        msg_content = msg
                    elif hasattr(msg, 'content'):
                        msg_content = msg.content
                        msg_role = getattr(msg, 'role', 'assistant')
                    else:
                        logger.warning(f"[SSE] Unknown message type: {type(msg)}")
                        continue
                    
                    if msg_content:
                        event_data = format_sse_event("message", {
                            "node": node_name,
                            "role": msg_role,
                            "content": str(msg_content)[:500],
                            "timestamp": datetime.utcnow().isoformat()
                        })
                        logger.info(f"[SSE] Sending message event")
                        yield event_data.encode('utf-8')
                        await asyncio.sleep(0.1)
            
            # Send specific events for important nodes
            if node_name == "analyze_user_intent":
                intent = node_data.get("intent")
                if intent:
                    logger.info(f"[SSE] Intent classified: {intent}")
                    event_data = format_sse_event("intent_classified", {
                        "node": node_name,
                        "intent": intent,
                        "confidence": node_data.get("intent_confidence", 0)
                    })
                    yield event_data.encode('utf-8')
                    await asyncio.sleep(0.1)
            
            elif node_name == "extract_parameters":
                params = node_data.get("extracted_parameters")
                if params:
                    logger.info(f"[SSE] Parameters extracted")
                    params_dict = service._to_dict(params)
                    fabric_details = params_dict.get("fabric_details", {}) if params_dict else {}
                    
                    event_data = format_sse_event("parameters_extracted", {
                        "node": node_name,
                        "parameters": {
                            "fabric_type": fabric_details.get("type"),
                            "quantity": fabric_details.get("quantity"),
                            "unit": fabric_details.get("unit"),
                        }
                    })
                    yield event_data.encode('utf-8')
                    await asyncio.sleep(0.1)
            
            elif node_name == "search_suppliers":
                suppliers = node_data.get("top_suppliers", [])
                if suppliers:
                    logger.info(f"[SSE] Found {len(suppliers)} suppliers")
                    supplier_list = []
                    for s in suppliers[:3]:
                        s_dict = service._to_dict(s)
                        if s_dict:
                            supplier_list.append({
                                "name": s_dict.get("name"),
                                "location": s_dict.get("location"),
                                "price": s_dict.get("price_per_unit")
                            })
                    
                    event_data = format_sse_event("suppliers_found", {
                        "node": node_name,
                        "count": len(suppliers),
                        "suppliers": supplier_list
                    })
                    yield event_data.encode('utf-8')
                    await asyncio.sleep(0.1)
            
            elif node_name == "generate_quote":
                quote_id = node_data.get("quote_id")
                if quote_id:
                    logger.info(f"[SSE] Quote generated: {quote_id}")
                    event_data = format_sse_event("quote_generated", {
                        "node": node_name,
                        "quote_id": quote_id,
                        "estimated_savings": node_data.get("estimated_savings")
                    })
                    yield event_data.encode('utf-8')
                    await asyncio.sleep(0.1)
            
            elif node_name == "draft_negotiation_message":
                drafted_msg = node_data.get("drafted_message")
                if drafted_msg:
                    logger.info(f"[SSE] Negotiation message drafted")
                    event_data = format_sse_event("message_drafted", {
                        "node": node_name,
                        "message_id": node_data.get("message_id"),
                        "confidence": node_data.get("last_message_confidence")
                    })
                    yield event_data.encode('utf-8')
                    await asyncio.sleep(0.1)
            
            # Small delay between events - forces buffer flush
            await asyncio.sleep(0.15)
        
        # Get final state and send completion
        logger.info(f"[SSE] Workflow generator exhausted, fetching final state")
        await asyncio.sleep(0.2)
        
        final_state = await service.graph_manager.get_state(thread_id)
        is_paused = await service.graph_manager.is_workflow_paused(thread_id)
        
        logger.info(f"[SSE] Final state - status: {final_state.get('status') if final_state else 'unknown'}, paused: {is_paused}")
        
        event_data = format_sse_event("workflow_complete", {
            "thread_id": thread_id,
            "status": final_state.get("status") if final_state else "completed",
            "is_paused": is_paused,
            "next_step": final_state.get("next_step") if final_state else None
        })
        yield event_data.encode('utf-8')
        await asyncio.sleep(0.1)
        
        # Send close event
        event_data = format_sse_event("close", {
            "thread_id": thread_id,
            "message": "Stream completed successfully"
        })
        yield event_data.encode('utf-8')
        
        logger.success(f"[SSE] Stream completed for thread: {thread_id}")
        
    except Exception as e:
        logger.error(f"[SSE] Error streaming workflow for {thread_id}: {e}", exc_info=True)
        event_data = format_sse_event("error", {
            "thread_id": thread_id,
            "error": str(e)
        })
        yield event_data.encode('utf-8')


# ============================================
# STANDARD REST ENDPOINTS
# ============================================

@router.get(
    "",
    response_model=APIResponse[list[dict]],
    summary="List conversations",
    description="Get a list of conversations (optionally filtered by user)"
)
async def list_conversations(
    limit: int = 20,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id),
    user_id: Optional[str] = Depends(get_current_user)
):
    """List conversations with summary info"""
    logger.debug(f"Listing conversations for user: {user_id}")
    
    conversations = await service.list_conversations(
        user_id=user_id,
        limit=limit
    )
    
    return success_response(
        data=conversations,
        request_id=request_id
    )


@router.get(
    "/{thread_id}/comprehensive",
    response_model=APIResponse[ConversationComprehensiveResponse],
    summary="Get COMPREHENSIVE conversation details",
    description="Retrieve ALL conversation data including extracted parameters, suppliers, quotes, negotiation state, contracts, etc."
)
async def get_conversation_comprehensive(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id),
    user_id: Optional[str] = Depends(get_current_user)
):
    """Get COMPREHENSIVE conversation information with ALL state data"""
    logger.debug(f"Retrieving comprehensive conversation: {thread_id}")
    
    conversation = await service.get_conversation_comprehensive(thread_id)
    
    if not conversation:
        return not_found_response(
            resource="conversation",
            identifier=thread_id,
            request_id=request_id
        )
    
    return success_response(
        data=conversation,
        request_id=request_id
    )


@router.get(
    "/{thread_id}/quote",
    response_model=APIResponse[QuoteWorkflowResponse],
    summary="Get quote workflow details",
    description="Retrieve detailed information for quote generation workflow"
)
async def get_quote_workflow(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id),
    user_id: Optional[str] = Depends(get_current_user)
):
    """Get detailed quote workflow information"""
    logger.debug(f"Retrieving quote workflow: {thread_id}")
    
    quote_details = await service.get_quote_workflow_details(thread_id)
    
    if not quote_details:
        return not_found_response(
            resource="quote workflow",
            identifier=thread_id,
            request_id=request_id
        )
    
    return success_response(
        data=quote_details,
        request_id=request_id
    )


@router.get(
    "/{thread_id}/negotiation",
    response_model=APIResponse[NegotiationWorkflowResponse],
    summary="Get negotiation workflow details",
    description="Retrieve detailed information for negotiation workflow"
)
async def get_negotiation_workflow(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id),
    user_id: Optional[str] = Depends(get_current_user)
):
    """Get detailed negotiation workflow information"""
    logger.debug(f"Retrieving negotiation workflow: {thread_id}")
    
    negotiation_details = await service.get_negotiation_workflow_details(thread_id)
    
    if not negotiation_details:
        return not_found_response(
            resource="negotiation workflow",
            identifier=thread_id,
            request_id=request_id
        )
    
    return success_response(
        data=negotiation_details,
        request_id=request_id
    )


@router.get(
    "/{thread_id}/status",
    response_model=APIResponse[dict],
    summary="Get quick conversation status",
    description="Get basic status information without full details"
)
async def get_conversation_status(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id)
):
    """Get quick conversation status (lighter than comprehensive endpoint)"""
    state = await service.graph_manager.get_state(thread_id)
    
    if not state:
        return not_found_response(
            resource="conversation",
            identifier=thread_id,
            request_id=request_id
        )
    
    is_paused = await service.graph_manager.is_workflow_paused(thread_id)
    
    return success_response(
        data={
            "thread_id": thread_id,
            "status": state.get("status", "unknown"),
            "intent": state.get("intent"),
            "next_step": state.get("next_step"),
            "is_paused": is_paused,
            "requires_human_review": state.get("requires_human_review", False),
            "current_request_id": state.get("current_request_id"),
            "current_round_status": state.get("current_round_status")
        },
        request_id=request_id
    )


@router.get(
    "/{thread_id}/messages",
    response_model=APIResponse[dict],
    summary="Get all messages from a conversation",
    description="Retrieve the complete message history for a conversation"
)
async def get_conversation_messages(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id),
    user_id: Optional[str] = Depends(get_current_user)
):
    """Get all messages from a conversation"""
    logger.debug(f"Retrieving messages for conversation: {thread_id}")
    
    state = await service.graph_manager.get_state(thread_id)
    
    if not state:
        return not_found_response(
            resource="conversation",
            identifier=thread_id,
            request_id=request_id
        )
    
    # Extract messages from state
    messages = state.get("messages", [])
    
    # Format messages
    formatted_messages = []
    for msg in messages if isinstance(messages, list) else []:
        if isinstance(msg, dict):
            formatted_messages.append({
                "role": msg.get("role", "assistant"),
                "content": msg.get("content", ""),
                "timestamp": msg.get("timestamp"),
                "node": msg.get("node")
            })
        elif isinstance(msg, str):
            formatted_messages.append({
                "role": "assistant",
                "content": msg,
                "timestamp": None,
                "node": None
            })
    
    return success_response(
        data={
            "thread_id": thread_id,
            "messages": formatted_messages,
            "total_count": len(formatted_messages)
        },
        request_id=request_id
    )


# ============================================
# SSE STREAMING ENDPOINTS
# ============================================

@router.post(
    "/stream",
    summary="Start conversation with real-time streaming",
    description="Initialize a new conversation and stream all events in real-time",
    tags=["streaming"]
)
async def start_conversation_stream(
    request: StartConversationRequest,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    user_id: Optional[str] = Depends(get_current_user)
):
    """Start a new conversation with real-time SSE streaming"""
    logger.info(f"Starting streaming conversation for user: {user_id}")
    
    # Generate thread ID
    thread_id = service.generate_thread_id(user_id)
    
    # ✅ FIXED: Proper initial state matching graph_builder.py pattern
    initial_state = {
        "messages": [{"role": "user", "content": request.user_input}],
        "thread_id": thread_id,
        "status": "starting",
    }
    
    if request.recipient_email:
        initial_state["recipient_email"] = request.recipient_email
    
    logger.info(f"Initial state for streaming start: {initial_state}")
    
    return StreamingResponse(
        stream_workflow_events(
            service=service,
            thread_id=thread_id,
            initial_state=initial_state,
            workflow_type="start"
        ),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform, must-revalidate",
            "Connection": "keep-alive",
            "Content-Encoding": "none",
            "X-Accel-Buffering": "no",
            "Transfer-Encoding": "chunked",
            "Content-Type": "text/event-stream; charset=utf-8",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "*",
        }
    )


# ============================================
# UNIFIED REQUEST SCHEMA
# ============================================

from pydantic import BaseModel, Field

class SmartContinueRequest(BaseModel):
    """
    Universal request for continuing/resuming ANY conversation state
    
    The backend's smart_resume_or_continue() will figure out what to do!
    """
    user_input: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="User input - could be: clarification answers, confirmation (yes/no), supplier response, or new message"
    )
    
    class Config:
        json_schema_extra = {
            "examples": [
                {
                    "user_input": "Quality: GOTS certified, Width: 150cm"
                },
                {
                    "user_input": "yes"
                },
                {
                    "user_input": "We can offer $5.20/meter with 45-day lead time"
                },
                {
                    "user_input": "Can you negotiate better pricing?"
                }
            ]
        }


# ============================================
# UNIFIED SMART ENDPOINT
# ============================================

@router.post(
    "/{thread_id}/stream/smart-continue",
    summary="🧠 Smart Continue/Resume (handles everything)",
    description="Universal endpoint that intelligently handles ALL continuation scenarios",
    tags=["streaming"]
)
async def smart_continue_stream(
    thread_id: str,
    request: SmartContinueRequest,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    user_id: Optional[str] = Depends(get_current_user)
):
    """
    🧠 SMART Continue/Resume Endpoint
    
    This single endpoint handles ALL scenarios:
    
    **Scenario 1: Resume from Clarification**
    - Workflow is paused at `interrupt_to_ask_clarification_questions`
    - User provides answers → Resumes with answers
    
    **Scenario 2: Resume from Confirmation**
    - Workflow is paused at `confirm_message_dispatch_node`
    - User says "yes" or "no" → Resumes with confirmation
    
    **Scenario 3: Resume from Supplier Response**
    - Workflow is paused at `get_supplier_response_inturption`
    - Supplier replied → Resumes with supplier response
    
    **Scenario 4: Continue Normal Flow**
    - Workflow is NOT paused (completed)
    - User sends new message → Starts new cycle
    
    **How it works:**
    - `smart_resume_or_continue()` checks if workflow is interrupted
    - If interrupted, it detects WHICH node and resumes appropriately
    - If not interrupted, it continues with new message
    - You don't need to know which case it is - it figures it out!
    """
    logger.info(f"🧠 Smart continue for thread: {thread_id}")
    
    # Check if thread exists
    if not await service.conversation_exists(thread_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {thread_id}"
        )
    
    # ✅ No need to check if paused - smart function handles both cases!
    user_input = request.user_input
    
    if not user_input:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="user_input is required"
        )
    
    async def event_generator():
        """Async generator that yields SSE events"""
        try:
            # MAGIC: smart_resume_or_continue() does everything!
            # It will:
            # 1. Check if workflow is interrupted
            # 2. Detect which interrupt node (clarification, confirmation, supplier_response)
            # 3. Resume with appropriate handling
            # OR if not interrupted:
            # 4. Continue with new user message
            async for event_data in stream_workflow_events(
                service=service,
                thread_id=thread_id,
                user_input=user_input,
                workflow_type="continue"  # Can be "resume" or "continue" - doesn't matter!
            ):
                yield event_data
                await asyncio.sleep(0.001)
        except Exception as e:
            logger.error(f"Error in smart continue: {e}")
            yield format_sse_event("error", {
                "thread_id": thread_id,
                "error": str(e)
            }).encode('utf-8')
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Transfer-Encoding": "chunked",
            "Content-Encoding": "none",
            "Content-Type": "text/event-stream; charset=utf-8",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "*",
        }
    )


# ============================================
# OPTIONAL: Keep separate endpoints for explicit use cases
# (But they all call the same smart function internally)
# ============================================

@router.post(
    "/{thread_id}/stream/resume",
    summary="Resume with supplier response (explicit)",
    description="Explicit endpoint for supplier responses - calls smart function internally",
    tags=["streaming"]
)
async def resume_with_supplier_response_stream(
    thread_id: str,
    request: ResumeConversationRequest,  # Uses existing schema
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    user_id: Optional[str] = Depends(get_current_user)
):
    """
    Explicit endpoint for supplier responses
    
    This is just a wrapper around smart_continue_stream for API clarity.
    Internally, it does the same thing!
    """
    logger.info(f"Resume with supplier response: {thread_id}")
    
    if not await service.conversation_exists(thread_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {thread_id}"
        )
    
    # Get supplier response from request or database
    user_input = request.supplier_response
    
    if not user_input and request.request_id:
        # Fetch from database if request_id provided
        logger.info(f"Fetching supplier response for request_id: {request.request_id}")
        try:
            from database import SupplierRequest, SessionLocal
            db = SessionLocal()
            try:
                supplier_request_record = db.query(SupplierRequest).filter(
                    SupplierRequest.request_id == request.request_id
                ).first()
                
                if supplier_request_record and supplier_request_record.supplier_response:
                    user_input = supplier_request_record.supplier_response
                    logger.info(f"Fetched supplier response from DB")
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Failed to fetch supplier response: {e}")
    
    if not user_input:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supplier response not found. Provide supplier_response or request_id."
        )
    
    async def event_generator():
        try:
            async for event_data in stream_workflow_events(
                service=service,
                thread_id=thread_id,
                user_input=user_input,
                workflow_type="resume"
            ):
                yield event_data
                await asyncio.sleep(0.001)
        except Exception as e:
            logger.error(f"Error in resume stream: {e}")
            yield format_sse_event("error", {
                "thread_id": thread_id,
                "error": str(e)
            }).encode('utf-8')
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Transfer-Encoding": "chunked",
            "Content-Encoding": "none",
            "Content-Type": "text/event-stream; charset=utf-8",
            "Access-Control-Allow-Origin": "*",
        }
    )


@router.post(
    "/{thread_id}/stream/continue",
    summary="Continue with new message (explicit)",
    description="Explicit endpoint for new user messages - calls smart function internally",
    tags=["streaming"]
)
async def continue_with_new_message_stream(
    thread_id: str,
    request: ContinueConversationRequest,  # Uses existing schema
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    user_id: Optional[str] = Depends(get_current_user)
):
    """
    Explicit endpoint for continuing with new user message
    
    This is just a wrapper around smart_continue_stream for API clarity.
    """
    logger.info(f"Continue with new message: {thread_id}")
    
    if not await service.conversation_exists(thread_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation not found: {thread_id}"
        )
    
    async def event_generator():
        try:
            async for event_data in stream_workflow_events(
                service=service,
                thread_id=thread_id,
                user_input=request.user_input,
                workflow_type="continue"
            ):
                yield event_data
                await asyncio.sleep(0.001)
        except Exception as e:
            logger.error(f"Error in continue stream: {e}")
            yield format_sse_event("error", {
                "thread_id": thread_id,
                "error": str(e)
            }).encode('utf-8')
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Transfer-Encoding": "chunked",
            "Content-Encoding": "none",
            "Content-Type": "text/event-stream; charset=utf-8",
            "Access-Control-Allow-Origin": "*",
        }
    )

@router.post(
    "/{thread_id}/select-supplier",
    response_model=APIResponse[dict],
    summary="Select a supplier for negotiation",
    description="User selects a supplier from the top suppliers list to proceed with negotiation"
)
async def select_supplier(
    thread_id: str,
    supplier_data: dict,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id)
):
    """
    Select a supplier from the top suppliers list
    
    ✅ FIXED: Uses proper service layer method
    """
    try:
        # ✅ Use graph_manager's update_state method
        success = await service.graph_manager.update_state(
            thread_id,
            {
                'selected_supplier': supplier_data,
                'active_supplier_id': supplier_data.get('supplier_id', supplier_data.get('id', ''))
            }
        )
        
        if not success:
            return error_response(
                message="Failed to update conversation state",
                request_id=request_id
            )
        
        return success_response(
            data={
                "message": f"Supplier {supplier_data.get('name', 'Unknown')} selected",
                "selected_supplier": supplier_data,
                "thread_id": thread_id
            },
            request_id=request_id
        )
    except Exception as e:
        logger.error(f"Error selecting supplier: {str(e)}")
        return error_response(
            message=f"Error selecting supplier: {str(e)}",
            request_id=request_id
        )


# ============================================
# UTILITY ENDPOINTS
# ============================================

@router.get(
    "/{thread_id}/extracted-parameters",
    response_model=APIResponse[dict],
    summary="Get extracted parameters only",
    description="Get just the extracted parameters from the conversation"
)
async def get_extracted_parameters(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id)
):
    """Get only extracted parameters"""
    state = await service.graph_manager.get_state(thread_id)
    
    if not state:
        return not_found_response(
            resource="conversation",
            identifier=thread_id,
            request_id=request_id
        )
    
    extracted_params = service._map_extracted_parameters(state.get('extracted_parameters'))
    
    return success_response(
        data=extracted_params,
        request_id=request_id
    )


@router.get(
    "/{thread_id}/suppliers",
    response_model=APIResponse[dict],
    summary="Get supplier search results only",
    description="Get just the supplier search results from the conversation"
)
async def get_suppliers(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id)
):
    """Get only supplier search results"""
    state = await service.graph_manager.get_state(thread_id)
    
    if not state:
        return not_found_response(
            resource="conversation",
            identifier=thread_id,
            request_id=request_id
        )
    
    supplier_search = service._map_supplier_search(
        state.get('supplier_search_result'),
        state.get('top_suppliers')
    )
    
    return success_response(
        data=supplier_search,
        request_id=request_id
    )


# ============================================
# TEST ENDPOINTS
# ============================================

@router.get(
    "/stream/test",
    summary="Test SSE streaming",
    description="Simple test endpoint to verify SSE streaming works",
    tags=["streaming"]
)
async def test_stream():
    """Test SSE streaming with simple counter"""
    
    async def generate():
        for i in range(10):
            event_data = format_sse_event("test", {
                'count': i,
                'message': f'Event {i}'
            })
            logger.info(f"[TEST-SSE] Sending event {i}")
            yield event_data.encode('utf-8')
            await asyncio.sleep(0.5)  # Wait 500ms between events
        
        # Send completion
        event_data = format_sse_event("complete", {
            'message': 'Test complete'
        })
        yield event_data.encode('utf-8')
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Content-Encoding": "none",
            "Transfer-Encoding": "chunked",
            "Content-Type": "text/event-stream; charset=utf-8",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "*",
        }
    )


@router.get(
    "/{thread_id}/messages",
    response_model=APIResponse[dict],
    summary="Get conversation messages",
    description="Retrieve all messages from the conversation history"
)
async def get_conversation_messages(
    thread_id: str,
    service: EnhancedConversationService = Depends(get_enhanced_service_dep),
    request_id: Optional[str] = Depends(get_request_id),
    user_id: Optional[str] = Depends(get_current_user)
):
    """
    Get all messages from a conversation
    
    **Path Parameters:**
    - thread_id: Conversation identifier
    
    **Returns:**
    - List of messages with role and content
    - Total message count
    - Current conversation status
    """
    logger.debug(f"📬 Retrieving messages for conversation: {thread_id}")
    
    # Get conversation state
    state = await service.graph_manager.get_state(thread_id)
    
    if not state:
        return not_found_response(
            resource="conversation",
            identifier=thread_id,
            request_id=request_id
        )
    
    # Extract messages from state - simple list of dicts
    messages = state.get("messages", [])
    
    # Ensure all messages are in dict format with role and content
    formatted_messages = []
    for msg in messages:
        if isinstance(msg, dict) and "role" in msg and "content" in msg:
            formatted_messages.append({
                "role": msg["role"],
                "content": msg["content"]
            })
    
    return success_response(
        data={
            "thread_id": thread_id,
            "messages": formatted_messages,
            "total_count": len(formatted_messages),
            "status": state.get("status"),
            "intent": state.get("intent"),
            "is_paused": await service.graph_manager.is_workflow_paused(thread_id)
        },
        request_id=request_id
    )