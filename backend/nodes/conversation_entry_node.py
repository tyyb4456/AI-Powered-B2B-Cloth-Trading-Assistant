"""
Greeting Node - AI-Powered Conversational Greeting

This node greets the user warmly based on their input, establishing rapport
and setting the tone for the procurement conversation.
"""


from state import AgentState
from langchain.chat_models import init_chat_model
from datetime import datetime
import os
from dotenv import load_dotenv
load_dotenv()

from langchain.messages import AnyMessage, SystemMessage, AIMessage, HumanMessage

model = init_chat_model("gemini-2.5-flash", model_provider="google_genai", temperature=0.7)

def receive_user_message(state: AgentState):
    """
    Node: AI Greeting Generator
    
    Purpose:
    - Generate a warm, contextual greeting based on user's input
    - Acknowledge the user's request intelligently
    - Set a professional yet friendly tone
    - Transition smoothly to intent classification
    
    Args:
        state: Current agent state with user_input
    
    Returns:
        dict: State updates with greeting message
    """

    messages = state['messages']

    user_input = ""
    if messages:
        # Get the last message
        last_message = messages[-1]
        
        # Handle different message types
        if isinstance(last_message, dict):
            user_input = last_message.get('content', '')
        elif hasattr(last_message, 'content'):
            user_input = last_message.content
        else:
            user_input = str(last_message)

    
    # Get current time context
    current_hour = datetime.now().hour
    time_greeting = "Good morning" if 5 <= current_hour < 12 else \
                   "Good afternoon" if 12 <= current_hour < 17 else \
                   "Good evening"

    greeting_prompt = f"""You are a professional B2B textile procurement assistant. A user has just contacted you with the following message:

{user_input}"

Generate a warm, professional greeting that:
1. Uses an appropriate time-based greeting ({time_greeting})
2. A brief welcome message
3. General readiness to help
4. Conveys that you're here to help with their textile/fabric procurement needs
5. Keeps it brief (2-3 sentences max)
6. Sounds natural and conversational, not robotic

**What to NEVER include:**
- Do NOT acknowledge what they're asking for
- Do NOT mention their specific request (fabric types, quantities, etc.)
- Do NOT say things like "I see you need..." or "You're looking for..."
- Do NOT provide any information or solutions
- Do NOT ask clarifying questions

Return ONLY the greeting text, nothing else."""

    # Get AI greeting
    ai_greeting = model.invoke([
        SystemMessage(content=greeting_prompt),
        HumanMessage(content=user_input) 
    ])


    # Update state
    update_state = {
        'user_input': user_input,
        'messages': [{"role": "assistant", "content": ai_greeting.content}],
        'next_step': 'intent_classification',
        'status': 'received_user_input',
    }

    return update_state