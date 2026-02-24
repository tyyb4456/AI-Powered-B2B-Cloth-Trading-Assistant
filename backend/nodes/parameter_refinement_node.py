from langchain.chat_models import init_chat_model
from models.paremeter_extractor_model import ExtractedRequest
from langchain_core.messages import SystemMessage, HumanMessage
from state import AgentState
from loguru import logger
from dotenv import load_dotenv
from langgraph.types import interrupt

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

REFINEMENT_PROMPT = """You are refining a previous parameter extraction based on user's answers to clarification questions.

ORIGINAL EXTRACTION:
{original_extraction}

CLARIFICATION QUESTIONS ASKED:
{clarification_questions}

USER'S ANSWERS:
{user_answers}

Your task:
1. Merge the user's answers with the original extraction
2. Update any fields that were previously missing or unclear
3. Improve the confidence score if more information is now available
4. Check if any information still needs clarification

Extract the COMPLETE updated parameters incorporating both original and new information."""


def extract_parameters_with_clarification(state: AgentState) -> dict:
    """
    Node 3: extract_parameters - Extract structured data from user input
    """
    
    current_intent = state.get('intent', 'unknown')
    # messages = state.get('messages', [])

    user_answers = state.get('answers_for_clarification_questions', None)

    logger.info(f"user_answers: {user_answers}")

    previous_extraction = state.get('extracted_parameters')
    previous_questions = state.get('clarification_questions', [])
    
    if user_answers:
        # RESUME PATH: Process answers to clarification questions
        logger.info("RESUME PATH: Processing answers to clarification questions")
        
        
        logger.info(f" User's answers: {user_answers}")
        
        # Create refinement messages
        refinement_messages = [
            SystemMessage(content=PARAMETER_EXTRACTION_PROMPT.format(intent=current_intent)),
            HumanMessage(content=REFINEMENT_PROMPT.format(
                original_extraction=previous_extraction,
                clarification_questions='\n'.join(f"- {q}" for q in previous_questions),
                user_answers=user_answers
            ))
        ]
        
        # Get refined extraction
        extraction_result: ExtractedRequest = structured_model.invoke(refinement_messages)
        logger.info(f"REFINEMENT COMPLETE. New confidence: {extraction_result.confidence}")
        

        # Generate summary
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
    Destination: {extraction_result.logistics_details.destination or 'Not specified'}
    Width: {extraction_result.fabric_details.width or 'Not specified'}
    Urgency: {extraction_result.urgency_level}

    **Confidence Score:** {extraction_result.confidence}

    Now write a natural conversational response summarizing ALL the details you've captured.
    {"Thank them for providing the additional information and confirm you now have COMPLETE information including destination, timeline, width, certifications, and pricing."}
    """)
        ])

        assistant_message = {
            'role': 'assistant',
            'content': summary.content
        }

        # Final updates - CLEAR THE FLAG
        updates = {
            'extracted_parameters': extraction_result.model_dump(),
            'messages': [assistant_message],
            'needs_clarification': False,
            'clarification_questions': extraction_result.clarification_questions,
            'missing_info': extraction_result.missing_info,
        }

        return updates
    
    else:
        # INITIAL EXTRACTION PATH
        logger.info("INITIAL EXTRACTION PATH: No answers provided, cannot refine extraction.")
        return {}