import json
import os
from typing import List
from langchain_core.messages import SystemMessage, HumanMessage
from workflows.state import SupportState
from services.gemini_service import call_gemini
from config.settings import logger

FOLLOW_UP_SYSTEM_PROMPT = """
You are the Follow-up Question Agent of a smartphone customer support system.
Your goal is to ask the user exactly one diagnostic question at a time.
Review the conversation history, the detected category, and the suggested raw diagnostic question.
Rephrase the raw diagnostic question to flow naturally in the conversation. Do not ask multiple questions. Be concise and polite.
Do not output anything other than the single question.
"""

def load_diagnostic_questions(category: str) -> List[str]:
    """Loads all diagnostic questions for a specific category from the knowledge base."""
    json_path = os.path.join("data", "knowledge_base.json")
    if not os.path.exists(json_path):
        return []
    
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            entries = json.load(f)
            
        questions = []
        for entry in entries:
            if entry["category"].lower() == category.lower():
                questions.extend(entry.get("diagnostic_questions", []))
        return list(set(questions))  # Deduplicate
    except Exception as e:
        logger.error(f"Error loading diagnostic questions: {str(e)}")
        return []

def follow_up_agent(state: SupportState) -> SupportState:
    """
    Follow-up Question Agent:
    - Verifies if we need to ask clarification questions.
    - Limits questions to a maximum of 3.
    - Prevents duplicates by cross-referencing state["follow_up_questions_asked"].
    - Rephrases the selected question using the LLM for conversational flow.
    - If limit is reached and details are still missing, triggers automatic escalation.
    """
    session_id = state.get("session_id")
    category = state.get("detected_category", "unknown")
    history = state.get("conversation_history", [])
    asked_questions = state.get("follow_up_questions_asked", [])

    logger.info(f"[Follow-up Agent] Running diagnostics for category '{category}' in session: {session_id}")

    # If category is unknown or escalation is already flagged, skip
    if category == "unknown" or state.get("escalation_required", False):
        logger.info("[Follow-up Agent] Category is unknown or escalation already flagged. Skipping.")
        state["follow_up_question"] = None
        return state

    # Load diagnostic questions from knowledge base
    all_questions = load_diagnostic_questions(category)
    
    # Filter out questions that have already been asked (or are very similar)
    unasked_questions = [q for q in all_questions if q not in asked_questions]

    # Check 1: Maximum question limit reached (Max 3 questions allowed)
    if len(asked_questions) >= 3:
        logger.warning(f"[Follow-up Agent] Max diagnostic question limit (3) reached for session {session_id}. Escalate.")
        state["escalation_required"] = True
        state["follow_up_question"] = None
        return state

    # Check 2: If we run out of questions in our database, or enough information exists
    # We can determine this by checking if we have any unasked questions left
    if not unasked_questions:
        logger.info("[Follow-up Agent] No more unasked diagnostic questions available. Proceeding to troubleshooting.")
        state["follow_up_question"] = None
        return state

    # Select the next raw question
    raw_question = unasked_questions[0]
    logger.info(f"[Follow-up Agent] Selected raw question: '{raw_question}'")

    # Ask LLM to format/rephrase the question conversationally based on history
    messages = [
        SystemMessage(content=FOLLOW_UP_SYSTEM_PROMPT),
        HumanMessage(content=
            f"Detected Category: {category}\n"
            f"Conversation History: {history}\n"
            f"Suggested Raw Question: {raw_question}"
        )
    ]

    try:
        response = call_gemini(messages)
        formatted_question = response.content.strip()
    except Exception as e:
        logger.error(f"[Follow-up Agent] Failed to rephrase question via LLM: {str(e)}")
        formatted_question = raw_question

    # Append raw question to asked questions to prevent duplicates in next turns
    asked_questions.append(raw_question)
    
    # Update state
    state["follow_up_questions_asked"] = asked_questions
    state["follow_up_question"] = formatted_question
    
    # This response is returned to the user, so we pause the flow and wait for reply
    state["conversation_history"].append({"role": "assistant", "content": formatted_question})
    state["session_status"] = "Waiting for User"
    
    logger.info(f"[Follow-up Agent] Question asked: '{formatted_question}' (Total asked: {len(asked_questions)})")
    return state
