from state import AgentState
from composio import Composio
from composio_langchain import LangchainProvider
from langchain.chat_models import init_chat_model
from langchain.agents import create_agent

from loguru import logger


def run_email_agent(recipient_email: str, drafted_message: str) -> tuple:
    """
    Run the email agent synchronously.
    This is called via asyncio.to_thread to avoid blocking the async event loop.
    """
    model = init_chat_model("google_genai:gemini-2.5-flash")

    composio = Composio(provider=LangchainProvider())

    tool_list = composio.tools.get(
        user_id="tyb111",
        tools=["GMAIL_SEND_EMAIL"],
    )

    EMAIL_AGENT_PROMPT = (
        "You are an email assistant specialized in sending professional messages. "
        "You have access to Gmail sending tools. "
        "Your task is to:\n"
        "1. Use GMAIL_SEND_EMAIL to send the email with the provided message content\n"
        "2. Compose professional emails with appropriate subject lines based on the message content\n"
        "3. Always confirm what was sent in your final response."
    )

    email_agent = create_agent(
        model,
        tools=tool_list,
        system_prompt=EMAIL_AGENT_PROMPT,
    )

    query = f"""
    Please send the following message to {recipient_email}:
    
    Message Content:
    {drafted_message}
    
    Instructions:
    - Use GMAIL_SEND_EMAIL tool
    - Recipient: {recipient_email}
    - Subject: Create an appropriate professional subject line based on the message content
    - Email Body: Use the message content provided above
    
    Please execute and confirm completion.
    """

    messages_log = []
    final_message_text = ""
    
    for step in email_agent.stream(
        {"messages": [{"role": "user", "content": query}]}
    ):
        for update in step.values():
            for message in update.get("messages", []):
                if hasattr(message, 'content'):
                    if isinstance(message.content, str):
                        text_content = message.content
                    elif isinstance(message.content, list):
                        text_content = ""
                        for block in message.content:
                            if isinstance(block, dict) and block.get('type') == 'text':
                                text_content += block.get('text', '')
                            elif hasattr(block, 'text'):
                                text_content += block.text
                    else:
                        text_content = str(message.content)
                    
                    print(text_content)
                    messages_log.append(text_content)
                    
                    if text_content:
                        final_message_text = text_content
    
    return messages_log, final_message_text


def send_negotiation_message(state: AgentState):
    """
    Node to send the drafted message to the user's email.
    Uses asyncio.to_thread to run synchronous email agent code without blocking.
    """


    # Extract necessary information from state
    recipient_email = state.get('active_supplier_email', 'igntayyab@gmail.com')
    drafted_message = state.get('drafted_message', '')

    logger.info(f"Sending negotiation message to {recipient_email}")

    # Run the synchronous email agent in a thread pool to avoid blocking async event loop
    messages_log, final_message_text = run_email_agent(
        recipient_email=recipient_email,
        drafted_message=drafted_message
    )

    # Update state to reflect email was sent
    state['email_sent'] = True
    state['drafted_message_sender_agent'] = messages_log
    state['messages'] = [final_message_text]
    state['status'] = 'email_sent'
    state['next_step'] = 'end'
    state['interrupt_type'] = "supplier_response_waiting"
    
    return state

from langgraph.types import interrupt, Command

def get_supplier_response_inturption():
    
    supplier_response = interrupt("Waiting for supplier response")

    return {"supplier_response": supplier_response, "negotiation_messages" : [{"role": "supplier", "content": supplier_response}]}