"""
Market Intelligence Agent Node

Provides real-time market insights for informed procurement decisions:
- Real-time price monitoring
- Competitor analysis
- Industry trend tracking
- Currency exchange rates
- Supply chain insights
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage
from loguru import logger
import json
import re
from tavily import TavilyClient
from state import AgentState

# ============================================
# PYDANTIC MODELS FOR STRUCTURED OUTPUT
# ============================================

class PriceAnalysis(BaseModel):
    """Market price analysis"""
    fabric_type: str = Field(description="Type of fabric analyzed")
    current_price_range: Dict[str, float] = Field(
        description="Price range (min/max) in USD per meter/yard"
    )
    average_market_price: float = Field(description="Average market price")
    currency: str = Field(default="USD")
    price_trend: str = Field(description="rising/stable/falling")
    confidence: float = Field(description="Confidence in price data (0-1)", ge=0, le=1)
    data_sources: List[str] = Field(description="Sources of price information")
    last_updated: str = Field(description="When data was collected")


class CompetitorIntelligence(BaseModel):
    """Competitor pricing and positioning"""
    competitor_count: int = Field(description="Number of competitors analyzed")
    price_positioning: str = Field(
        description="Our position: below_market/at_market/above_market"
    )
    key_competitors: List[Dict[str, Any]] = Field(
        description="List of main competitors with pricing"
    )
    competitive_advantages: List[str] = Field(
        description="What makes us competitive"
    )
    market_gaps: List[str] = Field(
        description="Opportunities in the market"
    )


class IndustryTrends(BaseModel):
    """Current industry trends and insights"""
    sustainability_trends: List[str] = Field(
        description="Current sustainability movements"
    )
    certification_demand: Dict[str, str] = Field(
        description="Which certifications are in demand and why"
    )
    supply_chain_status: str = Field(
        description="Current supply chain conditions: tight/normal/surplus"
    )
    emerging_technologies: List[str] = Field(
        description="New technologies affecting the industry"
    )
    regulatory_changes: List[str] = Field(
        description="Recent or upcoming regulations"
    )
    consumer_preferences: List[str] = Field(
        description="Shifting consumer demands"
    )


class CurrencyAnalysis(BaseModel):
    """Currency exchange rate analysis"""
    base_currency: str = Field(default="USD")
    target_currencies: Dict[str, float] = Field(
        description="Exchange rates for relevant currencies"
    )
    volatility_assessment: str = Field(
        description="low/medium/high volatility"
    )
    hedge_recommendation: Optional[str] = Field(
        description="Whether to hedge currency risk"
    )
    impact_on_pricing: str = Field(
        description="How currency affects procurement costs"
    )


class MarketIntelligenceReport(BaseModel):
    """Complete market intelligence report"""
    report_id: str
    generated_at: str
    fabric_type: str
    target_quantity: Optional[float]
    target_location: Optional[str]
    
    price_analysis: PriceAnalysis
    competitor_intelligence: CompetitorIntelligence
    industry_trends: IndustryTrends
    currency_analysis: CurrencyAnalysis
    
    negotiation_leverage: str = Field(
        description="buyer_advantage/neutral/supplier_advantage"
    )
    strategic_recommendations: List[str] = Field(
        description="Actionable recommendations"
    )
    risk_factors: List[str] = Field(
        description="Market risks to be aware of"
    )
    optimal_timing: str = Field(
        description="Best time to negotiate/purchase"
    )
    
    overall_confidence: float = Field(
        description="Overall confidence in the intelligence (0-1)", ge=0, le=1
    )

class SynthesisResponse(BaseModel):
    negotiation_leverage: str = Field(
        description="buyer_advantage/neutral/supplier_advantage - Assessment of negotiation position"
    )
    strategic_recommendations: List[str] = Field(
        description="Top 3-5 actionable recommendations for procurement strategy"
    )
    risk_factors: List[str] = Field(
        description="Market risks to be aware of (supply chain, price volatility, etc.)"
    )
    optimal_timing: str = Field(
        description="Best timing for procurement (immediate/wait_2_weeks/end_of_quarter/etc.)"
    )
    overall_confidence: float = Field(
        description="Overall confidence in the intelligence report (0-1)",
        ge=0,
        le=1
    )
# ============================================
# WEB SEARCH INTEGRATION
# ============================================

def search_fabric_prices(fabric_type: str, web_search_func) -> Dict[str, Any]:
    """
    Search for current fabric prices using web search
    
    Args:
        fabric_type: Type of fabric (cotton, polyester, etc.)
        web_search_func: Your web_search tool function
    
    Returns:
        Dict with search results
    """
    try:
        # Search queries for comprehensive price data
        queries = [
            f"{fabric_type} fabric price per meter 2026",
            f"{fabric_type} textile wholesale price current",
            f"{fabric_type} market price index"
        ]
        
        results = {}
        for query in queries:
            logger.info(f"Searching: {query}")
            search_result = web_search_func(query)
            results[query] = search_result
        
        return results
    
    except Exception as e:
        logger.error(f"Error searching fabric prices: {e}")
        return {}


def search_competitor_analysis(fabric_type: str, location: str, web_search_func) -> Dict[str, Any]:
    """Search for competitor information"""
    try:
        queries = [
            f"{fabric_type} fabric suppliers {location}",
            f"best {fabric_type} textile manufacturers comparison",
            f"{fabric_type} fabric supplier reviews ratings"
        ]
        
        results = {}
        for query in queries:
            logger.info(f"Searching: {query}")
            results[query] = web_search_func(query)
        
        return results
    
    except Exception as e:
        logger.error(f"Error in competitor analysis: {e}")
        return {}


def search_industry_trends(fabric_type: str, web_search_func) -> Dict[str, Any]:
    """Search for industry trends and news"""
    try:
        queries = [
            f"{fabric_type} textile industry trends 2024",
            f"sustainable {fabric_type} fabric certifications demand",
            f"{fabric_type} supply chain latest news",
            f"textile industry regulations 2024"
        ]
        
        results = {}
        for query in queries:
            logger.info(f"Searching: {query}")
            results[query] = web_search_func(query)
        
        return results
    
    except Exception as e:
        logger.error(f"Error searching industry trends: {e}")
        return {}


def search_currency_rates(currencies: List[str], web_search_func) -> Dict[str, Any]:
    """Search for current currency exchange rates"""
    try:
        queries = [
            f"USD to {currency} exchange rate today"
            for currency in currencies
        ]
        queries.append("currency exchange rate volatility textile trade")
        
        results = {}
        for query in queries:
            logger.info(f"Searching: {query}")
            results[query] = web_search_func(query)
        
        return results
    
    except Exception as e:
        logger.error(f"Error searching currency rates: {e}")
        return {}


# ============================================
# ANALYSIS PROMPTS
# ============================================

PRICE_ANALYSIS_PROMPT = """You are a textile market analyst specializing in pricing intelligence.

Analyze the following search results and extract current market pricing data:

**Search Results:**
{search_results}

**Fabric Type:** {fabric_type}
**Target Quantity:** {quantity}

Extract and structure:
1. Current price range (min/max per meter/yard)
2. Average market price
3. Price trend (rising/stable/falling)
4. Factors affecting prices
5. Data source credibility

Be specific with numbers. If exact prices aren't available, provide best estimates with noted confidence levels."""


COMPETITOR_ANALYSIS_PROMPT = """You are a competitive intelligence analyst for B2B textile procurement.

Analyze these search results to understand the competitive landscape:

**Search Results:**
{search_results}

**Fabric Type:** {fabric_type}
**Location:** {location}

Identify:
1. Key competitors (names, locations)
2. Their pricing strategies
3. Market positioning
4. Competitive advantages/disadvantages
5. Market gaps and opportunities

Provide actionable intelligence for negotiation strategy."""


INDUSTRY_TRENDS_PROMPT = """You are a textile industry trends analyst tracking market dynamics.

Analyze these search results for current industry trends:

**Search Results:**
{search_results}

**Focus:** {fabric_type} textiles

Extract:
1. Sustainability trends (organic, recycled, eco-friendly)
2. Certification demand (GOTS, OEKO-TEX, etc.)
3. Supply chain status (tight/normal/surplus)
4. Emerging technologies
5. Regulatory changes
6. Consumer preference shifts

Provide strategic insights for procurement decisions."""


CURRENCY_ANALYSIS_PROMPT = """You are a currency risk analyst for international textile trade.

Analyze currency data from these search results:

**Search Results:**
{search_results}

**Base Currency:** USD
**Target Currencies:** {currencies}

Provide:
1. Current exchange rates
2. Volatility assessment
3. Impact on procurement costs
4. Hedge recommendations
5. Optimal timing considerations

Focus on practical implications for textile purchasing."""


STRATEGIC_SYNTHESIS_PROMPT = """You are a chief procurement strategist synthesizing market intelligence.

Based on this comprehensive market data:

**Price Analysis:**
{price_analysis}

**Competitor Intelligence:**
{competitor_intelligence}

**Industry Trends:**
{industry_trends}

**Currency Analysis:**
{currency_analysis}

**Procurement Context:**
- Fabric: {fabric_type}
- Quantity: {quantity}
- Urgency: {urgency}

Synthesize into strategic recommendations:
1. Negotiation leverage assessment (buyer/neutral/supplier advantage)
2. Top 3-5 strategic recommendations
3. Risk factors to consider
4. Optimal timing for procurement
5. Overall market outlook

Provide actionable, data-driven guidance."""


# ============================================
# MAIN NODE FUNCTION
# ============================================

TAVILY_CLIENT = TavilyClient()

def gather_market_intelligence(state: AgentState) -> Dict[str, Any]:
    """
    Node: Market Intelligence Agent
    
    Purpose:
    - Gather real-time market data via web search
    - Analyze pricing, competition, trends, currency
    - Provide strategic recommendations for negotiation
    - Enhance decision-making with current intelligence
    
    Args:
        state: Current agent state with extracted parameters
    
    Returns:
        dict: State updates with comprehensive market intelligence
    """
    
    try:
        # Extract context from state
        extracted_params = state.get('extracted_parameters', {})
        fabric_details = extracted_params.get('fabric_details', {})
        fabric_type = fabric_details.get('type', 'textile')
        quantity = fabric_details.get('quantity', 'standard order')
        urgency = extracted_params.get('urgency_level', 'medium')
        target_location = extracted_params.get('logistics_details', {}).get('destination', 'international')
        
        logger.info(f"Gathering market intelligence for: {fabric_type}")
        
        # Initialize models
        model = init_chat_model("gemini-2.5-flash", model_provider="google_genai")
        
        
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
                search_results = TAVILY_CLIENT.search(query, max_results=3)
                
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
                logger.error(f"Tavily search failed for query '{query}': {e}", exc_info=True)
                return f"Search temporarily unavailable. Please try again or proceed without web data."
        

        
        # ========================================
        # STEP 1: Price Analysis
        # ========================================
        logger.info("📊 Analyzing market prices...")
        price_search_results = search_fabric_prices(fabric_type, search_textile_info)
        
        price_analysis_model = model.with_structured_output(PriceAnalysis)
        price_analysis = price_analysis_model.invoke([
            SystemMessage(content=PRICE_ANALYSIS_PROMPT.format(
                search_results=json.dumps(price_search_results, indent=2),
                fabric_type=fabric_type,
                quantity=quantity
            )),
            HumanMessage(content="Analyze the market pricing data.")
        ])
        
        # ========================================
        # STEP 2: Competitor Analysis
        # ========================================
        logger.info("🏢 Analyzing competitors...")
        competitor_search_results = search_competitor_analysis(
            fabric_type, target_location, search_textile_info
        )

        competitor_analysis_model = model.with_structured_output(CompetitorIntelligence)
        
        competitor_analysis = competitor_analysis_model.invoke([
            SystemMessage(content=COMPETITOR_ANALYSIS_PROMPT.format(
                search_results=json.dumps(competitor_search_results, indent=2),
                fabric_type=fabric_type,
                location=target_location
            )),
            HumanMessage(content="Analyze the competitive landscape.")
        ])
        
        # ========================================
        # STEP 3: Industry Trends
        # ========================================
        logger.info("Tracking industry trends...")
        trends_search_results = search_industry_trends(fabric_type, search_textile_info)

        trend_analysis_model = model.with_structured_output(IndustryTrends)
        
        trends_analysis = trend_analysis_model.invoke([
            SystemMessage(content=INDUSTRY_TRENDS_PROMPT.format(
                search_results=json.dumps(trends_search_results, indent=2),
                fabric_type=fabric_type
            )),
            HumanMessage(content="Identify key industry trends.")
        ])
    
        # ========================================
        # STEP 4: Currency Analysis
        # ========================================
        logger.info("Analyzing currency rates...")
        relevant_currencies = ["EUR", "CNY", "INR", "TRY"]  # Based on supplier locations
        currency_search_results = search_currency_rates(relevant_currencies, search_textile_info)

        currency_analysis_model = model.with_structured_output(CurrencyAnalysis)
        
        currency_analysis = currency_analysis_model.invoke([
            SystemMessage(content=CURRENCY_ANALYSIS_PROMPT.format(
                search_results=json.dumps(currency_search_results, indent=2),
                currencies=", ".join(relevant_currencies)
            )),
            HumanMessage(content="Analyze currency impact on procurement.")
        ])
        
        
        # ========================================
        # STEP 5: Strategic Synthesis
        # ========================================
        logger.info("Synthesizing strategic recommendations...")

        synthesis_response_model = model.with_structured_output(CurrencyAnalysis)
        
        synthesis_response = synthesis_response_model.invoke([
            SystemMessage(content=STRATEGIC_SYNTHESIS_PROMPT.format(
                price_analysis=price_analysis.model_dump_json(indent=2),
                competitor_intelligence=competitor_analysis.model_dump_json(indent=2),
                industry_trends=trends_analysis.model_dump_json(indent=2),
                currency_analysis=currency_analysis.model_dump_json(indent=2),
                fabric_type=fabric_type,
                quantity=quantity,
                urgency=urgency
            )),
            HumanMessage(content="Provide strategic procurement recommendations.")
        ])
        
        # ========================================
        # STEP 6: Generate Report ID
        # ========================================
        report_id = f"MI-{datetime.now().strftime('%Y%m%d')}-{fabric_type[:3].upper()}"
        
        # ========================================
        # STEP 7: Create Complete Report
        # ========================================
        intelligence_report = MarketIntelligenceReport(
            report_id=report_id,
            generated_at=datetime.now().isoformat(),
            fabric_type=fabric_type,
            target_quantity=quantity,
            target_location=target_location,
            price_analysis=price_analysis,
            competitor_intelligence=synthesis_response,
            industry_trends=trends_analysis,
            currency_analysis=currency_analysis,
            negotiation_leverage=synthesis_response.negotiation_leverage,
            strategic_recommendations=synthesis_response.strategic_recommendations,
            risk_factors=synthesis_response.risk_factors,
            optimal_timing=synthesis_response.optimal_timing,
            overall_confidence=synthesis_response.overall_confidence
        )
        
        # ========================================
        # STEP 8: Generate User-Friendly Summary
        # ========================================
        summary_prompt = f"""Create a concise, executive summary of this market intelligence report:

{intelligence_report.model_dump_json(indent=2)}

Format as a brief 3-4 paragraph summary highlighting:
1. Key market conditions and pricing
2. Competitive landscape
3. Top strategic recommendations
4. Timing and risks

Write for a procurement manager making a buying decision."""
        
        summary = model.invoke([
            SystemMessage(content="You are a business intelligence analyst."),
            HumanMessage(content=summary_prompt)
        ])
        
        # ========================================
        # RETURN STATE UPDATES
        # ========================================
        assistant_message = {
            'role': 'assistant',
            'content': f"""📊 **Market Intelligence Report Generated**

{summary.content}

**Report ID:** {report_id}
**Confidence Level:** {intelligence_report.overall_confidence * 100:.0f}%
**Negotiation Position:** {intelligence_report.negotiation_leverage.replace('_', ' ').title()}

Full detailed report is available in the system. Proceeding with supplier search using these insights..."""
        }
        
        return {
            'market_intelligence_report': intelligence_report.model_dump(),
            'market_leverage': intelligence_report.negotiation_leverage,
            'strategic_recommendations': intelligence_report.strategic_recommendations,
            'current_market_price': price_analysis.average_market_price,
            'price_trend': price_analysis.price_trend,
            'competitor_count': competitor_analysis.competitor_count,
            'supply_chain_status': trends_analysis.supply_chain_status,
            'industry_trends': trends_analysis,
            'market_confidence':intelligence_report.overall_confidence,
            'messages': [assistant_message],
            'status': 'market_intelligence_gathered',
            'next_step': 'search_suppliers'
        }
    
    except Exception as e:
        error_message = f"Error gathering market intelligence: {str(e)}"
        logger.error(error_message)
        
        return {
            "error": str(e),
            "messages": [{
                'role': 'assistant',
                'content': "I encountered an issue gathering market intelligence, but I'll proceed with the supplier search using available data."
            }],
            "status": "market_intelligence_partial",
            "next_step": "search_suppliers"
        }


# ============================================
# HELPER: Scheduled Market Monitoring
# ============================================

async def schedule_market_monitoring(fabric_type: str, user_id: str, frequency: str = "daily"):
    """
    Optional: Schedule background market monitoring
    
    Args:
        fabric_type: Fabric to monitor
        user_id: User to notify
        frequency: daily/weekly/monthly
    
    This would run as a background task and alert users to:
    - Significant price changes
    - New competitor entries
    - Supply chain disruptions
    - Regulatory updates
    """
    logger.info(f"📅 Scheduled {frequency} market monitoring for {fabric_type}")
    # Implementation would use APScheduler or Celery
    pass
