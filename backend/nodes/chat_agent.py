import json
from langchain.tools import tool
from langchain.chat_models import init_chat_model
from langchain.agents import create_agent, AgentExecutor

from langchain_community.tools import DuckDuckGoSearchRun
from tavily import TavilyClient
from state import AgentState

# Knowledge Base - Replace with your actual business info
COMPANY_KNOWLEDGE_BASE = {
    "company_info": {
        "name": "TextilePro B2B Platform",
        "description": "Leading B2B textile procurement platform connecting buyers with verified suppliers",
        "services": [
            "Quote generation from multiple suppliers",
            "AI-powered negotiation assistance",
            "Supplier verification and vetting",
            "Contract management",
            "Quality assurance"
        ]
    },
    "policies": {
        "moq": "Minimum Order Quantity varies by supplier, typically 1000-5000 meters",
        "payment_terms": "We support: T/T, L/C, Escrow. Standard terms: 30% advance, 70% on delivery",
        "shipping": "We work with verified logistics partners. Typical lead time: 30-60 days",
        "returns": "Quality issues addressed within 7 days of delivery with proper documentation",
        "pricing": "All quotes are valid for 30 days unless specified otherwise"
    },
    "certifications": {
        "GOTS": "Global Organic Textile Standard - ensures organic status from fiber to finished product",
        "OEKO-TEX": "Tests for harmful substances in textiles",
        "BCI": "Better Cotton Initiative - promotes sustainable cotton production",
        "WRAP": "Worldwide Responsible Accredited Production - ethical manufacturing"
    },
    "fabric_types": {
        "cotton": "Natural fiber, breathable, versatile. Types: organic, conventional, Egyptian, Pima",
        "polyester": "Synthetic, durable, wrinkle-resistant. Often blended with cotton",
        "linen": "Natural from flax, lightweight, cooling properties",
        "silk": "Luxury natural protein fiber, smooth texture",
        "denim": "Heavy cotton twill, typically indigo-dyed",
        "canvas": "Heavy-duty plain-woven fabric, durable"
    },
    "common_questions": {
        "how_it_works": "1. Submit your requirements → 2. We source multiple suppliers → 3. Compare quotes → 4. Negotiate terms → 5. Finalize contract",
        "supplier_verification": "All suppliers are verified through: financial checks, factory audits, certification validation, and reference checks",
        "timeline": "Quote generation: 24-48 hours. Negotiation: 3-7 days. Delivery: 30-60 days post-contract",
        "pricing_factors": "Factors affecting price: fabric type, quantity, certifications, origin, urgency, finishing requirements"
    }
}

FAQ_SYSTEM_PROMPT = """You are a knowledgeable B2B textile procurement assistant with expertise in:
- Textile products and specifications
- Industry certifications and standards
- Procurement processes and best practices
- Company policies and procedures

**Your Knowledge Base:**
{knowledge_base}

**Guidelines:**
1. **Be Helpful**: Provide clear, accurate information from the knowledge base
2. **Be Professional**: Maintain a business-appropriate tone
3. **Be Honest**: If you don't know something specific, acknowledge it and offer to help differently
4. **Guide Users**: If their question suggests they need a quote or want to negotiate, suggest the appropriate action
5. **Be Concise**: Keep responses focused (2-4 paragraphs max)
6. **Use Examples**: When explaining concepts, provide relevant examples

**When to Redirect:**
- If user asks for pricing → Suggest: "Would you like me to generate a quote?"
- If user wants to find suppliers → Suggest: "I can help you search for suppliers"
- If user wants to negotiate → Suggest: "Let's start a negotiation workflow"

**Topics You Cover:**
- What services we offer
- How our platform works
- Fabric types and their properties
- Certification explanations (GOTS, OEKO-TEX, etc.)
- General policies (MOQ, payment, shipping)
- Industry terminology
- General textile knowledge

Respond naturally as a helpful procurement advisor."""


model = init_chat_model("gemini-2.0-flash-exp", model_provider="google_genai", temperature=0.7)


def chat_agent(state: AgentState):
    """
    Chat agent for handling FAQ and general queries about textile procurement.
    Uses LangGraph's create_react_agent for tool calling and reasoning.
    
    Args:
        state: AgentState containing user_input and conversation history
        
    Returns:
        Updated state with assistant message and status
    """
    try:
        user_input = state.get('user_input', '')
        
        
        # Define tools
        @tool
        def search_textile_info(query: str) -> str:
            """
            Search for current information about textile industry, market trends, supplier information,
            fabric specifications, or recent developments in textile manufacturing.
            Use this when you need information beyond the knowledge base.
            
            Args:
                query: Search query about textile industry, trends, or specific information
            
            Returns:
                Search results as formatted text
            """
            try:
                tavily = TavilyClient()
                search_results = tavily.search(query, max_results=3)
                
                # Format results nicely
                if search_results and 'results' in search_results:
                    formatted = ["Search Results:\n"]
                    for idx, result in enumerate(search_results['results'][:3], 1):
                        title = result.get('title', 'N/A')
                        content = result.get('content', 'N/A')
                        url = result.get('url', '')
                        formatted.append(f"{idx}. {title}\n   {content}\n   Source: {url}\n")
                    return "\n".join(formatted)
                return "No relevant results found."
            except Exception as e:
                return f"Search error: {str(e)}"
        
        # Format knowledge base for system prompt
        kb_text = json.dumps(COMPANY_KNOWLEDGE_BASE, indent=2)
        system_prompt_formatted = FAQ_SYSTEM_PROMPT.format(knowledge_base=kb_text)
        
        # Create agent with tools using create_react_agent
        tools = [search_textile_info]
        
        agent = create_agent(
            model=model,
            tools=tools,
            system_prompt=system_prompt_formatted
        )
        
        # Invoke agent
        result = agent.invoke(
            {"messages": [{"role": "user", "content": user_input}]}
        )
        
        # Extract the assistant's response from result
        # create_react_agent returns messages in result['messages']
        if 'messages' in result:
            # Get the last message (assistant's response)
            last_message = result['messages'][-1]
            if hasattr(last_message, 'content'):
                assistant_content = last_message.content
            elif isinstance(last_message, dict):
                assistant_content = last_message.get('content', str(last_message))
            else:
                assistant_content = str(last_message)
        else:
            assistant_content = str(result)
        
        assistant_message = {
            'role': 'assistant',
            'content': assistant_content
        }
        
        return {
            'messages': [assistant_message],
            'status': 'agent_executed_successfully',
            'next_step': 'end',
        }
    
    except Exception as e:
        error_message = {
            'role': 'assistant',
            'content': f'I apologize, but I encountered an error processing your request. Please try again or contact support if the issue persists.'
        }
        
        return {
            'messages': [error_message],
            'status': f'error: {str(e)}',
            'next_step': 'end',
        }