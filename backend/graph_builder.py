import os
import uuid
from typing import Optional

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command 
from loguru import logger

import sqlite3

from nodes.conversation_entry_node import receive_user_message
from nodes.intent_analysis_node import analyze_user_intent, route_by_intent
from nodes.requirement_extraction_node import extract_parameters, route_based_on_extraction, interrupt_to_ask_clarification_questions
from nodes.parameter_refinement_node import extract_parameters_with_clarification
from nodes.supplier_sourcer_node import search_suppliers_direct_sql
from nodes.quote_generator_node import generate_quote
from nodes.negotiation_starter_node import start_negotiation
from nodes.negotiation_message_drafter_node import draft_negotiation_message, confirm_message_dispatch_node, route_based_on_send_approval
from nodes.message_validator_node import validate_and_enhance_message
from nodes.negotiation_message_sender import send_negotiation_message, get_supplier_response_inturption


from langchain.messages import HumanMessage

from state import AgentState

# Configuration
class Config:
    """Configuration management for the procurement graph"""
    DEFAULT_THREAD_ID = os.getenv("GRAPH_THREAD_ID", str(uuid.uuid4()))
    ENABLE_DEBUG = os.getenv("GRAPH_DEBUG", "false").lower() == "true"
    DEFAULT_NEGOTIATION_INPUT = os.getenv("DEFAULT_NEGOTIATION_INPUT", '''
        Can you improve the lead time from 60 to 45 days?,
        The quoted price is too high, can we discuss?,
        Need better payment terms than 100% advance,
        Your competitor quoted 10% lower, can you match?
    ''')  
    DEFAULT_GET_QUOTE_INPUT = os.getenv("DEFAULT_GET_QUOTE_INPUT", '''
        I need a quote for 5,000 meters of organic cotton canvas,
        What's your price for 10k yards of denim fabric?,
        Cost for cotton poplin 120gsm, GOTS certified?,
        Price check: polyester blend, 50/50, 150gsm, quantity 20,000m
    ''')

    


# Initialize graph
graph_builder = StateGraph(AgentState)

# Add nodes to the graph
graph_builder.add_node('receive_user_message', receive_user_message)
graph_builder.add_node('analyze_user_intent', analyze_user_intent)
graph_builder.add_node('extract_parameters' , extract_parameters)
graph_builder.add_node('interrupt_to_ask_clarification_questions', interrupt_to_ask_clarification_questions)
graph_builder.add_node('extract_parameters_with_clarification', extract_parameters_with_clarification)
graph_builder.add_node('search_suppliers', search_suppliers_direct_sql)
graph_builder.add_node('generate_quote', generate_quote)
graph_builder.add_node('start_negotiation', start_negotiation)
graph_builder.add_node('draft_negotiation_message', draft_negotiation_message)
graph_builder.add_node('confirm_message_dispatch_node', confirm_message_dispatch_node)
graph_builder.add_node('validate_and_enhance_message', validate_and_enhance_message)
graph_builder.add_node('send_negotiation_message', send_negotiation_message)
graph_builder.add_node('get_supplier_response_inturption', get_supplier_response_inturption)

# Add edges between nodes
graph_builder.add_edge(START, 'receive_user_message')
graph_builder.add_edge('receive_user_message', 'analyze_user_intent')
graph_builder.add_conditional_edges(
    'analyze_user_intent',
    route_by_intent,
    {
        'extract_parameters': 'extract_parameters',
        'search_suppliers': 'extract_parameters',
        'start_negotiation': 'start_negotiation',
        # 'request_info': 'chat_with_faq_bot',
        # 'other': "chat_with_faq_bot"
    }
)

graph_builder.add_conditional_edges(
    'extract_parameters',
    route_based_on_extraction,
    {
        'interrupt_to_ask_clarification_questions': 'interrupt_to_ask_clarification_questions',
        'search_suppliers': "search_suppliers"
    }
)
graph_builder.add_edge('interrupt_to_ask_clarification_questions', "extract_parameters_with_clarification")
graph_builder.add_edge('extract_parameters_with_clarification', "search_suppliers")
graph_builder.add_edge('search_suppliers', 'generate_quote')
graph_builder.add_edge('generate_quote', END)

graph_builder.add_edge('start_negotiation', "draft_negotiation_message")
graph_builder.add_edge('draft_negotiation_message', 'confirm_message_dispatch_node')

graph_builder.add_conditional_edges(
    'confirm_message_dispatch_node',
    route_based_on_send_approval,
    {
        'send_negotiation_message': "send_negotiation_message",
        'validate_and_enhance_message': 'validate_and_enhance_message'
    }
)

graph_builder.add_edge('validate_and_enhance_message', 'send_negotiation_message')
graph_builder.add_edge('send_negotiation_message', "get_supplier_response_inturption")




def get_compiled_graph():
    """
    Compile graph with synchronous checkpointer
    """
    conn = sqlite3.connect(database='B2B-texttile-assistant.db', check_same_thread=False)
    checkpointer = SqliteSaver(conn=conn)
    graph = graph_builder.compile(
        checkpointer=checkpointer,
        debug=Config.ENABLE_DEBUG
    )

    return conn, graph


def get_saved_state(thread_id: str):
    """
    Retrieve the saved state for a specific thread_id
    
    Returns:
        The saved state dictionary or None if no state exists
    """
    conn, graph = get_compiled_graph()
    
    try:
        config = {"configurable": {"thread_id": thread_id}}
        state = graph.get_state(config)
        
        if state and state.values:
            print(f"Found saved state for thread: {thread_id}")
            print(f"State keys: {list(state.values.keys())}")
            return state.values
        else:
            print(f"No saved state found for thread: {thread_id}")
            return None
    except Exception as e:
        print(f"Error retrieving state: {e}")
        return None
    finally:
        conn.close() 


def list_all_threads():
    """
    List all thread IDs that have saved states
    """
    conn, _ = get_compiled_graph()
    
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT thread_id FROM checkpoints")
        threads = cursor.fetchall()
        
        print(f"\n📋 Found {len(threads)} saved threads:")
        for i, (thread_id,) in enumerate(threads, 1):
            print(f"  {i}. {thread_id}")
        
        return [t[0] for t in threads]
    except Exception as e:
        print(f"Error listing threads: {e}")
        return []
    finally:
        conn.close()

def run_new_workflow():
    """
    Run a NEW workflow (starts fresh)
    """
    conn, graph = get_compiled_graph()
    
    # Generate new thread_id for new conversation
    thread_id = str(uuid.uuid4())
    quote_input_text = Config.DEFAULT_GET_QUOTE_INPUT  # FIXED: Use class attribute
    
    config = {"configurable": {"thread_id": thread_id}}
    
    try:
        for message_chunk, metadata in graph.stream(
            {
                "messages": [{"role": "user", "content": "I need a quote for 5,000 meters of organic cotton canvas,"}],  # FIXED: Use correct variable
                "recipient_email": "tybhsn001@gmail.com", 
                "thread_id": thread_id
            },
            config=config,
            stream_mode="messages",  
        ):
            if message_chunk.content:
                print(message_chunk.content, end="|", flush=True)
    finally:
        conn.close()  # ADDED: Close connection

    return thread_id



def smart_continue_or_resume(thread_id: str, user_input: str = None):
    """
    Smart function that handles all resume scenarios including supplier responses
    """
    conn, graph = get_compiled_graph()
    config = {"configurable": {"thread_id": thread_id}}
    
    try:
        state = graph.get_state(config)
        
        if not state or not state.values:
            logger.error(f"No state found for thread: {thread_id}")
            return {"error": "Thread not found"}
        
        is_interrupted = state.next and state.next != ()
        
        if is_interrupted:

            user_input = input(">> ")
            current_node = state.next[0]
            logger.info(f"Workflow interrupted at: {current_node}")
            
            # Handle clarification questions
            if current_node == 'interrupt_to_ask_clarification_questions':

                # Check for interrupt details in tasks
                interrupt_message = None
                if hasattr(state, 'tasks') and state.tasks:
                    for task in state.tasks:
                        if hasattr(task, 'interrupts') and task.interrupts:
                            # Get the actual interrupt message
                            for intr in task.interrupts:
                                if hasattr(intr, 'value'):
                                    interrupt_message = intr.value
                                    logger.info(f"\n{interrupt_message}\n")
                
                if not user_input:
                    return {
                        "status": "awaiting_clarification",
                        "interrupt_type": "clarification_questions",
                        "message": state.tasks[0].interrupts[0].value if state.tasks else None
                    }
                
                # Resume with clarification answers
                return _stream_resume(graph, config, user_input)
            
            # Handle message dispatch confirmation
            elif current_node == "confirm_message_dispatch_node":

                # Check for interrupt details in tasks
                interrupt_message = None
                if hasattr(state, 'tasks') and state.tasks:
                    for task in state.tasks:
                        if hasattr(task, 'interrupts') and task.interrupts:
                            # Get the actual interrupt message
                            for intr in task.interrupts:
                                if hasattr(intr, 'value'):
                                    interrupt_message = intr.value
                                    logger.info(f"\n{interrupt_message}\n")

                if not user_input:
                    return {
                        "status": "awaiting_confirmation",
                        "interrupt_type": "message_dispatch",
                        "message": "Do you want to send this negotiation message?"
                    }
                if user_input in ['yes', 'y', '1', 'proceed']:
                    resume_value = "proceed"
                elif user_input in ['no', 'n', '2', 'review']:
                    resume_value = "review"
                else:
                    print("Invalid input. Defaulting to 'proceed'.")
                    resume_value = "proceed"

                return _stream_resume(graph, config, resume_value)
            
            # Handle supplier response - CRITICAL DIFFERENCE
            elif current_node == "get_supplier_response_inturption":

                # Check for interrupt details in tasks
                interrupt_message = None
                if hasattr(state, 'tasks') and state.tasks:
                    for task in state.tasks:
                        if hasattr(task, 'interrupts') and task.interrupts:
                            # Get the actual interrupt message
                            for intr in task.interrupts:
                                if hasattr(intr, 'value'):
                                    interrupt_message = intr.value
                                    logger.info(f"\n{interrupt_message}\n")

                if not user_input:
                    return {
                        "status": "awaiting_supplier_response",
                        "interrupt_type": "supplier_response",
                        "message": "Waiting for supplier's email response",
                        "notification": "You'll be notified when supplier responds"
                    }
                
                # This should ONLY be called by the supplier response endpoint
                logger.info(f"Resuming with supplier response: {user_input[:100]}...")
                return _stream_resume(graph, config, user_input)
        
        else:
            # Normal continuation with new user message

            user_input = input(">> ")
            if not user_input:
                return {"status": "ready", "message": "Send a message to continue"}
            
            update_state = {"messages": [{"role": "user", "content": user_input}]}
            return _stream_update(graph, config, update_state)
    
    except Exception as e:
        logger.error(f"Error in smart_continue_or_resume: {e}")
        return {"error": str(e)}
    finally:
        conn.close()


def _stream_resume(graph, config, resume_value):
    """Helper to stream resume command"""
    messages = []
    for message_chunk, metadata in graph.stream(
        Command(resume=resume_value),
        config=config,
        stream_mode="messages",
    ):
        if hasattr(message_chunk, 'content') and message_chunk.content:
            print(message_chunk.content, end="|", flush=True)
    
    return {"status": "success", "messages": messages}


def _stream_update(graph, config, update_state):
    """Helper to stream state update"""
    messages = []
    for message_chunk, metadata in graph.stream(
        update_state,
        config=config,
        stream_mode="messages"
    ):
        if hasattr(message_chunk, 'content') and message_chunk.content:
            print(message_chunk.content, end="|", flush=True)
    
    return {"status": "success", "messages": messages}


# Example usage with smart function
if __name__ == "__main__":
    # Start new workflow
    # thread_id = run_new_workflow()
    
    while True:
        # Later, just call smart function - it figures out what to do
        smart_continue_or_resume("demo_user_79cd9f1b-8240-44eb-932a-bee32480474a")