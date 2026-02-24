from langchain.chat_models import init_chat_model
from models.paremeter_extractor_model import ExtractedRequest
from langchain_core.messages import SystemMessage, HumanMessage
from state import AgentState
from loguru import logger
from dotenv import load_dotenv
load_dotenv()

from prompt import UNIVERSAL_SUMMARY_PROMPT
# Load model with structured output
model = init_chat_model("gemini-2.5-flash", model_provider="google_genai")
structured_model = model.with_structured_output(ExtractedRequest)

# Define the extraction prompt
PARAMETER_EXTRACTION_PROMPT = """You are an expert parameter extraction system for B2B textile trading.

Your task is to extract structured parameters from user messages about fabric/textile requests.

EXTRACTION RULES:
1. Extract ONLY information explicitly stated or clearly implied
2. Convert quantities to numbers (10k = 10000, 5.5k = 5500)
3. Standardize units (prefer meters over yards unless specified)
4. Normalize certifications to standard names (GOTS, OEKO-TEX, BCI, etc.)
5. If deadline is relative (e.g., "in 60 days"), note it but don't calculate exact dates
6. Be conservative - if unsure, mark as missing rather than guess

INTENT CONTEXT: {intent}
- If intent is "get_quote": Focus on quantity, fabric specs, and delivery requirements
- If intent is "find_supplier": Focus on fabric type, certifications, and quality specs  
- If intent is "negotiate": Look for reference to existing quotes or specific terms
- If intent is "request_info": Focus on product specifications being asked about

CONFIDENCE SCORING:
- High (0.8-1.0): All key parameters clearly stated
- Medium (0.6-0.8): Most parameters clear, some ambiguity
- Low (0.3-0.6): Limited information, many assumptions
- Very Low (0.0-0.3): Unclear request, mostly missing info"""

def extract_parameters(state: AgentState) -> dict:
    """
    Node 3: extract_parameters - Extract structured data from user input
    
    Purpose:
    - Parse unstructured text into structured parameters
    - Validate and normalize extracted values
    - Identify missing critical information
    - Prepare data for downstream processing agents
    
    Args:
        state: Current agent state with user input and intent
    
    Returns:
        dict: State updates with extracted parameters and routing info
    """
    
    try:

        user_input = state['user_input']

        current_intent = state['intent'] or "unknown"
        
        # Create messages list
        messages = [
            SystemMessage(content=PARAMETER_EXTRACTION_PROMPT.format(intent=current_intent)),
            HumanMessage(content=f"Extract parameters from this message:\n\n{user_input}")
        ]
        
        # Get structured extraction from LLM
        extraction_result: ExtractedRequest = structured_model.invoke(messages)

        if extraction_result.missing_info:
            logger.warning(f"Missing information identified: {extraction_result.missing_info}")

        if extraction_result.confidence < 0.6:
            logger.warning(f"Low confidence in extraction: {extraction_result.confidence}")


        if extraction_result.needs_clarification:
            logger.warning("Extraction indicates need for clarification.")
        
        if extraction_result.clarification_questions:
            logger.info(f"Clarification questions generated: {extraction_result.clarification_questions}")
            logger.warning("Missing critical information, clarification needed.")

        summary = model.invoke([
            SystemMessage(content=UNIVERSAL_SUMMARY_PROMPT),
            HumanMessage(content=f"""
        **Parameter Extraction Results:**

        Fabric Type: {extraction_result.fabric_details.type or 'Not specified'}
        Quantity: {extraction_result.fabric_details.quantity or 'Not specified'} {extraction_result.fabric_details.unit or ''}
        Quality Specs: {', '.join(extraction_result.fabric_details.quality_specs) if extraction_result.fabric_details.quality_specs else 'None specified'}
        Certifications: {', '.join(extraction_result.fabric_details.certifications) if extraction_result.fabric_details.certifications else 'None required'}
        Max Price: {extraction_result.price_constraints.max_price or 'Not specified'} {extraction_result.price_constraints.currency or ''}
        Timeline: {extraction_result.logistics_details.timeline or 'Not specified'}
        Urgency: {extraction_result.urgency_level}

        **Confidence Score:** {extraction_result.confidence}

        **Missing Information:** {', '.join(extraction_result.missing_info) if extraction_result.missing_info else 'None'}

        **Needs Clarification:** {'Yes' if extraction_result.needs_clarification else 'No'}

        Now write a natural conversational response summarizing what details you've captured from their request.
        Remember: Use first person. Be clear about what you understood and what might need clarification.
        """)
        ])

        assistant_message = {
            'role': 'assistant',
            'content': summary.content
        }

        updates = {
            'extracted_parameters' : extraction_result.model_dump(),
            'messages': [assistant_message],
            'needs_clarification': extraction_result.needs_clarification,
            'clarification_questions': extraction_result.clarification_questions,
            'missing_info': extraction_result.missing_info,
            'extraction_confidence': extraction_result.confidence,
            'interrupt_type' : 'clarification' if extraction_result.needs_clarification or extraction_result.confidence < 0.6 or extraction_result.clarification_questions or extraction_result.missing_info else None
        }
        return updates

    except Exception as e:
        # Handle errors gracefully
        return {
            "error": str(e),
            "messages": ["Sorry, I encountered an error while processing your request."]
        }
    


from state import AgentState
from loguru import logger
from langgraph.types import interrupt

def interrupt_to_ask_clarification_questions(state: AgentState):
    clarification_questions = state.get('clarification_questions')


    messages = state.get('messages', [])

    print(messages)

    if messages:
        last_message = messages[-1]
        if isinstance(last_message, dict):
            questions_text = last_message.get('content', '')
        elif hasattr(last_message, 'content'):
            questions_text = last_message.content
        else:
            questions_text = str(last_message)
    else:
        questions_text = "No question provided, give some clarification by yourself."


    if clarification_questions:
        questions_text = "\n".join(f"{i+1}. {q}" for i, q in enumerate(clarification_questions))
        
        
        
    answers = interrupt(f"""I need some additional information to process your request:

# {questions_text}

# Please provide answers to these questions.""")

    return {"messages" : [{"role" : "user", "content" : answers}], "answers_for_clarification_questions":  answers}

def route_based_on_extraction(state: AgentState) -> str:
    """
    Routing function to determine next node based on extraction confidence and clarification need
    """
    needs_clarification = state.get('needs_clarification', False)
    extraction_confidence = state.get('extraction_confidence', 1.0)
    miss_info = state.get('missing_info', [])
    questions_to_ask = state.get('clarification_questions', [])

    if needs_clarification or extraction_confidence < 0.6 or miss_info or questions_to_ask:
        return 'interrupt_to_ask_clarification_questions'
    else:
        return 'search_suppliers'