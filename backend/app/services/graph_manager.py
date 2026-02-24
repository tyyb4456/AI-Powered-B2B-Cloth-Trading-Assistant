"""
Graph Manager Service - Bridge between FastAPI and LangGraph

FIXED: Properly handle interrupt patterns matching graph_builder.py
"""
from typing import Optional, AsyncIterator, Any
import aiosqlite
from pathlib import Path
from loguru import logger

from langgraph.graph import StateGraph
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

# Import your existing graph setup
from graph_builder import graph_builder, Config as GraphConfig
from state import AgentState
from app.core.config import settings


class GraphManager:
    """
    Manages LangGraph workflow execution and state management
    """
    
    def __init__(self):
        """Initialize the graph manager with checkpoint database"""
        self._graph = None
        self._checkpointer = None
        self._conn = None
        self._initialized = False
    
    async def _ensure_initialized(self):
        """
        Lazily initialize the LangGraph with async SQLite checkpointing
        """
        if self._initialized:
            return
            
        try:
            checkpoint_db_path = settings.checkpoint_db_path
            
            logger.info(f"Initializing checkpoint database: {checkpoint_db_path}")
            
            # Create async connection using aiosqlite
            self._conn = await aiosqlite.connect(
                database=str(checkpoint_db_path),
                check_same_thread=False
            )
            
            # Create async checkpointer with the connection
            self._checkpointer = AsyncSqliteSaver(conn=self._conn)
            
            # Setup the checkpointer (creates tables if needed)
            await self._checkpointer.setup()
            
            # ✅ FIXED: Compile WITHOUT interrupt_before
            # Interrupts are handled via interrupt() calls inside nodes
            self._graph = graph_builder.compile(
                checkpointer=self._checkpointer,
                debug=settings.GRAPH_DEBUG
            )
            
            self._initialized = True
            logger.success("LangGraph initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize LangGraph: {e}")
            raise
    
    async def execute_workflow(
        self,
        thread_id: str,
        initial_state: dict[str, Any]
    ) -> AsyncIterator[dict[str, Any]]:
        """
        Execute a workflow and stream events
        
        Args:
            thread_id: Unique identifier for this conversation
            initial_state: Initial state to start the workflow
        
        Yields:
            Dict containing workflow events as they occur
        """
        await self._ensure_initialized()
        config = {"configurable": {"thread_id": thread_id}}
        
        try:
            logger.info(f"Starting workflow execution for thread: {thread_id}")
            
            # Stream workflow events using async iterator
            async for event in self._graph.astream(initial_state, config, stream_mode="updates"):
                logger.debug(f"Workflow event: {list(event.keys())}")
                yield event
            
            logger.success(f"Workflow completed for thread: {thread_id}")
            
        except Exception as e:
            logger.error(f"Workflow execution failed for thread {thread_id}: {e}")
            yield {"error": {"message": str(e), "thread_id": thread_id}}
    
    async def get_state(self, thread_id: str) -> Optional[dict[str, Any]]:
        """
        Retrieve the current state for a thread
        
        Args:
            thread_id: Conversation identifier
        
        Returns:
            Current state dictionary or None if not found
        """
        await self._ensure_initialized()
        
        try:
            config = {"configurable": {"thread_id": thread_id}}
            state = await self._graph.aget_state(config)
            
            if state and state.values:
                logger.debug(f"Retrieved state for thread: {thread_id}")
                return state.values
            
            logger.warning(f"No state found for thread: {thread_id}")
            return None
            
        except Exception as e:
            logger.error(f"Failed to retrieve state for thread {thread_id}: {e}")
            return None
    
    async def get_full_state_info(self, thread_id: str) -> Optional[dict[str, Any]]:
        """
        Get complete state information including next nodes and interrupts
        
        Returns:
            Dict with keys: values, next, tasks, metadata
        """
        await self._ensure_initialized()
        
        try:
            config = {"configurable": {"thread_id": thread_id}}
            state = await self._graph.aget_state(config)
            
            if not state:
                return None
            
            # Extract interrupt information
            interrupt_info = None
            if hasattr(state, 'tasks') and state.tasks:
                for task in state.tasks:
                    if hasattr(task, 'interrupts') and task.interrupts:
                        interrupt_info = {
                            "node": state.next[0] if state.next else None,
                            "message": task.interrupts[0].value if task.interrupts else None,
                            "type": state.values.get('interrupt_type') if state.values else None
                        }
                        break
            
            return {
                "values": state.values,
                "next": list(state.next) if state.next else [],
                "is_interrupted": bool(state.next),
                "interrupt_info": interrupt_info,
                "metadata": state.metadata if hasattr(state, 'metadata') else {}
            }
            
        except Exception as e:
            logger.error(f"Failed to get full state for thread {thread_id}: {e}")
            return None
    
    async def update_state(
        self,
        thread_id: str,
        updates: dict[str, Any],
        as_node: Optional[str] = None
    ) -> bool:
        """
        Update the state for a thread (used for resuming paused workflows)
        
        Args:
            thread_id: Conversation identifier
            updates: State updates to apply
            as_node: Optional node name to update as
        
        Returns:
            True if update successful, False otherwise
        """
        await self._ensure_initialized()
        
        try:
            config = {"configurable": {"thread_id": thread_id}}
            
            if as_node:
                await self._graph.aupdate_state(config, updates, as_node=as_node)
            else:
                await self._graph.aupdate_state(config, updates)
            
            logger.info(f"Updated state for thread: {thread_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to update state for thread {thread_id}: {e}")
            return False
    
    async def resume_workflow(
        self,
        thread_id: str,
        resume_value: Any
    ) -> AsyncIterator[dict[str, Any]]:
        """
        Resume a paused workflow with user input (answers interrupt)
        
        This matches the pattern from graph_builder.py:smart_continue_or_resume()
        Uses Command(resume=value) to continue from interrupt point
        
        Args:
            thread_id: Conversation identifier
            resume_value: Value to resume with (answers, confirmation, supplier response, etc.)
        
        Yields:
            Dict containing workflow events as they occur
        """
        await self._ensure_initialized()
        config = {"configurable": {"thread_id": thread_id}}
        
        try:
            # Check if workflow is actually interrupted
            state = await self._graph.aget_state(config)
            
            if not state or not state.next:
                error_msg = f"No interrupted workflow found for thread: {thread_id}"
                logger.error(error_msg)
                yield {"error": {"message": error_msg, "thread_id": thread_id}}
                return
            
            current_node = state.next[0]
            logger.info(f"Resuming workflow from interrupt at: {current_node}")
            
            # ✅ FIXED: Use Command(resume=) pattern matching graph_builder.py
            async for event in self._graph.astream(
                Command(resume=resume_value),
                config,
                stream_mode="updates"
            ):
                logger.debug(f"Resume event: {list(event.keys())}")
                yield event
            
            logger.success(f"Workflow resumed successfully for thread: {thread_id}")
            
        except Exception as e:
            logger.error(f"Failed to resume workflow for thread {thread_id}: {e}")
            yield {"error": {"message": str(e), "thread_id": thread_id}}

    async def continue_workflow(
        self,
        thread_id: str,
        updates: dict[str, Any]
    ) -> AsyncIterator[dict[str, Any]]:
        """
        Continue a workflow with new user message (normal conversation flow)
        
        This matches graph_builder.py's continue pattern:
        - Loads existing checkpoint
        - Merges updates into state
        - Continues execution
        
        Args:
            thread_id: Conversation identifier
            updates: State updates to apply (e.g., {"messages": [...]})
        
        Yields:
            Dict containing workflow events as they occur
        """
        await self._ensure_initialized()
        config = {"configurable": {"thread_id": thread_id}}
        
        try:
            logger.info(f"Continuing workflow with updates for thread: {thread_id}")
            logger.debug(f"Updates: {list(updates.keys())}")
            
            # Stream with updates on existing thread
            async for event in self._graph.astream(
                updates,
                config,
                stream_mode="updates"
            ):
                logger.debug(f"Continue event: {list(event.keys())}")
                yield event
            
            logger.success(f"Workflow continued successfully for thread: {thread_id}")
            
        except Exception as e:
            logger.error(f"Failed to continue workflow for thread {thread_id}: {e}")
            yield {"error": {"message": str(e), "thread_id": thread_id}}
    
    async def smart_resume_or_continue(
        self,
        thread_id: str,
        user_input: Optional[str] = None
    ) -> AsyncIterator[dict[str, Any]]:
        """
        Smart handler that determines whether to resume or continue
        Matches the logic from graph_builder.py:smart_continue_or_resume()
        
        Args:
            thread_id: Conversation identifier
            user_input: User's input (optional for status check)
        
        Yields:
            Dict containing workflow events or status information
        """
        await self._ensure_initialized()
        config = {"configurable": {"thread_id": thread_id}}
        
        try:
            state_info = await self.get_full_state_info(thread_id)
            
            if not state_info:
                yield {"error": {"message": "Thread not found", "thread_id": thread_id}}
                return
            
            is_interrupted = state_info['is_interrupted']
            
            if is_interrupted:
                current_node = state_info['next'][0] if state_info['next'] else None
                interrupt_info = state_info.get('interrupt_info', {})
                
                logger.info(f"Workflow interrupted at: {current_node}")
                
                if current_node == "receive_user_message":
                    if not user_input:
                        yield {"status": "ready", "message": "Send a message to continue"}
                        return
                    
                    # Continue with new user message
                    update_state = {"messages": [{"role": "user", "content": user_input}]}
                    async for event in self.continue_workflow(thread_id, update_state):
                        yield event
                
                # Handle clarification questions interrupt
                if current_node == 'interrupt_to_ask_clarification_questions':
                    if not user_input:
                        yield {
                            "status": "awaiting_clarification",
                            "interrupt_type": "clarification_questions",
                            "message": interrupt_info.get('message'),
                            "node": current_node
                        }
                        return
                    
                    # Resume with answers
                    async for event in self.resume_workflow(thread_id, user_input):
                        yield event
                
                # Handle message dispatch confirmation
                elif current_node == "confirm_message_dispatch_node":
                    if not user_input:
                        yield {
                            "status": "awaiting_confirmation",
                            "interrupt_type": "message_dispatch",
                            "message": interrupt_info.get('message'),
                            "node": current_node
                        }
                        return
                    
                    # Parse confirmation
                    resume_value = "proceed" if user_input.lower() in ['yes', 'y', '1', 'proceed'] else "review"
                    
                    async for event in self.resume_workflow(thread_id, resume_value):
                        yield event
                
                # Handle supplier response interrupt
                elif current_node == "get_supplier_response_inturption":
                    if not user_input:
                        yield {
                            "status": "awaiting_supplier_response",
                            "interrupt_type": "supplier_response",
                            "message": "Waiting for supplier's email response",
                            "node": current_node
                        }
                        return
                    
                    # Resume with supplier response
                    async for event in self.resume_workflow(thread_id, user_input):
                        yield event
                
                else:
                    # Unknown interrupt node
                    yield {
                        "error": {
                            "message": f"Unknown interrupt node: {current_node}",
                            "thread_id": thread_id
                        }
                    }
            
            else:
                # Normal continuation with new message
                if not user_input:
                    yield {"status": "ready", "message": "Send a message to continue"}
                    return
                
                # Continue with new user message
                update_state = {"messages": [{"role": "user", "content": user_input}]}
                async for event in self.continue_workflow(thread_id, update_state):
                    yield event
        
        except Exception as e:
            logger.error(f"Error in smart_resume_or_continue: {e}")
            yield {"error": {"message": str(e), "thread_id": thread_id}}
    
    async def list_threads(self, user_prefix: Optional[str] = None) -> list[str]:
        """
        List all thread IDs in the checkpoint database
        
        Args:
            user_prefix: Optional prefix to filter threads (e.g., "user123_")
        
        Returns:
            List of thread IDs
        """
        await self._ensure_initialized()
        
        try:
            if user_prefix:
                query = "SELECT DISTINCT thread_id FROM checkpoints WHERE thread_id LIKE ?"
                cursor = await self._conn.execute(query, (f"{user_prefix}%",))
            else:
                query = "SELECT DISTINCT thread_id FROM checkpoints"
                cursor = await self._conn.execute(query)
            
            rows = await cursor.fetchall()
            threads = [row[0] for row in rows]
            
            logger.debug(f"Found {len(threads)} threads")
            return threads
            
        except Exception as e:
            logger.error(f"Failed to list threads: {e}")
            return []
    
    async def thread_exists(self, thread_id: str) -> bool:
        """
        Check if a thread exists in the checkpoint database
        
        Args:
            thread_id: Conversation identifier
        
        Returns:
            True if thread exists, False otherwise
        """
        state = await self.get_state(thread_id)
        return state is not None
    
    async def is_workflow_paused(self, thread_id: str) -> bool:
        """
        Check if a workflow is paused (waiting at an interrupt)
        
        Args:
            thread_id: Conversation identifier
        
        Returns:
            True if workflow is paused, False otherwise
        """
        await self._ensure_initialized()
        
        try:
            config = {"configurable": {"thread_id": thread_id}}
            state = await self._graph.aget_state(config)
            
            # If state.next exists, workflow is paused at an interrupt
            return bool(state.next) if state else False
            
        except Exception as e:
            logger.error(f"Failed to check pause status for thread {thread_id}: {e}")
            return False
    
    async def cleanup(self):
        """Clean up resources (call on shutdown)"""
        if self._conn:
            await self._conn.close()
            logger.info("Checkpoint database connection closed")


# Global singleton instance
_graph_manager: Optional[GraphManager] = None


def get_graph_manager() -> GraphManager:
    """
    Get or create the global GraphManager instance
    
    Returns:
        GraphManager singleton
    """
    global _graph_manager
    
    if _graph_manager is None:
        _graph_manager = GraphManager()
    
    return _graph_manager
