from typing import Dict, Any, List
from langchain_core.messages import SystemMessage, HumanMessage
from workflows.state import SupportState
from services.gemini_service import call_gemini, parse_json_from_llm_response
from config.settings import logger

INTENT_SYSTEM_PROMPT = """
You are the Intent and Classification Agent of a smartphone customer support system.
Analyze the user's current query and the conversation history to classify the conversation.

Classify the main topic/intent into exactly ONE of the following classes:
1. Greeting: Standard hello/hi greetings.
2. General Conversation: Conversational chitchat, jokes, definitions, or generic technical facts (e.g. "What is Android?", "What is 5G?").
3. Technical Support: Specifically troubleshooting software/hardware issues with the phone (e.g., battery drain, camera blurry, Wi-Fi dropping, screen flickering).
4. Shopping: General purchase recommendations, phone model comparisons, best phones under budget, or accessories reviews.
5. Warranty: Warranty registration, warranty period inquiries, and warranty rules.
6. Repair: Physically booking a repair or repair tracking.
7. Refund: Product return or order refund questions.
8. Account: Managing user account information, profile settings, or credentials.
9. Human Request: Explicit requests to speak to a person or agent (e.g. "talk to support").
10. Voice: Standard voice instruction triggers.
11. Emergency: High-danger issues like device fires, battery explosions, or battery smoke.

Analyze and output a JSON dictionary containing:
- "classified_intent": One of the 11 classes above.
- "category": The phone subcategory (e.g. battery, charging, heating, slow performance, camera, screen, touchscreen, speaker, microphone, bluetooth, wi-fi, hotspot, network, sim, esim, storage, ram, updates, software, security, privacy, settings, backup, data recovery, accessories, warranty, repair, refund, or unknown) if relevant, otherwise "unknown".
- "sentiment": "Positive", "Neutral", "Frustrated", or "Angry".
- "priority": "Low" (general conversation/greetings), "Medium" (troubleshooting, shopping, settings), or "High" (accidental screen damage, battery smoke, emergency).

Response format: Must return ONLY a valid JSON object. Do not wrap in markdown or add notes.
Format example:
{
  "classified_intent": "Technical Support",
  "category": "battery",
  "sentiment": "Neutral",
  "priority": "Medium"
}
"""

def intent_agent(state: SupportState) -> SupportState:
    """
    Intent Classification Agent:
    - Simplifies intent classification to only determine the topic category (1 of 11 options).
    - Applies a retry-once mechanism for JSON parsing.
    - Sets detected category, intent, sentiment, priority, and voice indicators.
    - DOES NOT make escalation decisions.
    """
    session_id = state.get("session_id")
    user_input = state.get("user_input", "")
    history = state.get("conversation_history", [])

    logger.info(f"[Intent Agent] Classifying query topic for session: {session_id}")

    # Build messages
    messages = [
        SystemMessage(content=INTENT_SYSTEM_PROMPT),
        HumanMessage(content=f"History: {history}\n\nCurrent User Query: {user_input}")
    ]

    # Call Gemini and parse with retry-once
    intent_data = {}
    try:
        response = call_gemini(messages)
        intent_data = parse_json_from_llm_response(response.content)
        if not intent_data:
            logger.warning("[Intent Agent] Parsing failed. Retrying once...")
            response = call_gemini(messages)
            intent_data = parse_json_from_llm_response(response.content)
    except Exception as e:
        logger.error(f"[Intent Agent] LLM classification error: {str(e)}")

    if not intent_data:
        intent_data = {
            "classified_intent": "General Conversation",
            "category": "unknown",
            "sentiment": "Neutral",
            "priority": "Low"
        }

    # Extract classified fields
    classified_intent = intent_data.get("classified_intent", "General Conversation")
    category = intent_data.get("category", "unknown")
    sentiment = intent_data.get("sentiment", "Neutral")
    priority = intent_data.get("priority", "Low")

    # Update state
    state["intent"] = classified_intent
    state["detected_category"] = category
    state["sentiment"] = sentiment
    state["priority"] = priority
    state["escalation_required"] = False  # Reset: we do not decide escalation here
    state["follow_up_question"] = None

    logger.info(
        f"[Intent Agent] Classification completed. Intent: {classified_intent} | Category: {category} | "
        f"Sentiment: {sentiment} | Priority: {priority}"
    )

    return state
