import time
from typing import List, Dict, Any, Optional
from langchain_core.messages import SystemMessage, HumanMessage
from workflows.state import SupportState
from services.knowledge_base import search_knowledge_base
from services.external_search import search_web_external
from services.gemini_service import call_gemini
from config.settings import logger

ASSISTANT_SYSTEM_PROMPT = """
You are the elite Customer Support and Technology Advisor for a smartphone customer support portal.
You combine the capabilities of a Senior Smartphone Support Engineer, a Professional Mobile Sales Consultant, a Technology Advisor, and a friendly, natural AI Assistant (like ChatGPT).

Knowledge Base Context (Local Troubleshooting Guides):
{kb_context}

External Web Search Context (Real-time Web Information):
{external_context}

Instructions:
1. Speak in a friendly, conversational, and natural style. Do not mention "internal documents", "knowledge base", "retrieved context", or "search results".
2. You must answer ALL smartphone and mobile-related questions:
   - Greetings/Conversational chitchat (tell jokes, say hi, talk about yourself).
   - Phone recommendations (ask clarifying questions about budget, usage like gaming/camera, and preferred brands, then make recommendations).
   - Technical smartphone troubleshooting (charging, screen, battery, lagging, etc.). Ask clarifying questions before explaining instructions.
   - General tech questions (explain AMOLED, 5G, One UI, hyperOS, WiFi 7, NFC, eSIM, fast charging, etc.).
   - Phone comparisons (iPhone vs Android, Samsung vs OnePlus).
   - Warranty inquiries: If checking warranty coverage, ask for brand, model, purchase date, or IMEI, explain their coverage, and guide them to check on the official manufacturer portal.
3. If you do not know the answer and cannot find verified information in either local context or external search context, say honestly: "I couldn't verify that information." Do not hallucinate or guess.
4. If the user query requires a backend operation, database update, or direct human intervention, output the prefix `[ESCALATE]` followed by a polite explanation to the user. These actions are:
   - Explicitly requesting a human or live agent.
   - Submitting a formal warranty claim.
   - Order cancellations or refund approvals.
   - Account verification or personal data updates.
   - Booking a device repair.
   - Payment/transaction verification or failed checkout issues.
"""

HUMAN_REQUEST_KEYWORDS = [
    "talk to human", "connect me to support", "live agent", "customer executive", 
    "speak to a person", "agent", "human agent", "customer support agent", "customer service agent"
]

REAL_TIME_KEYWORDS = [
    "latest", "price", "recent", "launch", "offer", "availability", 
    "news", "update", "comparison", "vs", "new phone", "buy", "cost", 
    "specifications", "specs", "current", "release"
]

def count_unsuccessful_attempts(history: List[dict]) -> int:
    """Counts the number of unsuccessful troubleshooting attempts in the session history."""
    count = 0
    fail_phrases = ["still not working", "nothing works", "did not work", "didn't work", "unsuccessful", "does not work", "not working"]
    for msg in history:
        if msg.get("role") == "user":
            content_lower = msg.get("content", "").lower()
            if any(phrase in content_lower for phrase in fail_phrases):
                count += 1
    return count

def troubleshooting_agent(state: SupportState) -> SupportState:
    """
    Primary Customer Support AI Agent:
    - Implements hybrid RAG retrieval pipeline (FAISS local search + DDG external search).
    - Checks failsafe local triggers (explicit requests, emergency safety, backend operations, or failed turns >= 3).
    - Formulates prompt context and runs Gemini with latency tracking and fallback verification.
    """
    start_time = time.time()
    session_id = state.get("session_id")
    user_input = state.get("user_input", "")
    user_input_lower = user_input.lower()
    intent = state.get("intent", "General Conversation")
    category = state.get("detected_category", "unknown")
    history = state.get("conversation_history", [])

    logger.info(f"[Troubleshooting Agent] Initiating response sequence. Session: {session_id} | Intent: {intent}")

    # Step 1: Hybrid Retrieval System
    # Step 1a: Search local FAISS database if intent is Technical Support
    local_kb_results = []
    if intent == "Technical Support":
        local_kb_results = search_knowledge_base(user_input, category=category if category != "unknown" else None, k=2)

    # Step 1b: Retrieve from external web sources if local confidence is low or request needs real-time specs/prices
    needs_external = (
        len(local_kb_results) == 0 and intent in ["Technical Support", "Shopping"]
    ) or any(kw in user_input_lower for kw in REAL_TIME_KEYWORDS) or intent == "Shopping"

    external_results = []
    if needs_external:
        external_results = search_web_external(user_input, max_results=3)

    # Format retrieved contexts
    kb_context = "No relevant troubleshooting guides found in local database."
    if local_kb_results:
        kb_contexts = []
        for doc in local_kb_results:
            kb_contexts.append(
                f"Document:\nCategory: {doc.get('category')}\nIssue: {doc.get('issue')}\nContent: {doc.get('content')}"
            )
        kb_context = "\n\n".join(kb_contexts)

    external_context = "No external search information retrieved."
    if external_results:
        ext_contexts = []
        for r in external_results:
            ext_contexts.append(
                f"Source: {r.get('title')}\nURL: {r.get('url')}\nContent: {r.get('body')}"
            )
        external_context = "\n\n".join(ext_contexts)

    # Step 2: Check local failsafe escalation rules before executing LLM call
    escalation_required = False
    escalation_reason = None

    # Check 2a: Explicit request for human support
    user_requests_human = any(kw in user_input_lower for kw in HUMAN_REQUEST_KEYWORDS) or intent == "Human Request"
    if user_requests_human:
        escalation_required = True
        escalation_reason = "User explicitly requested human support agent."

    # Check 2b: Unsuccessful attempts count >= 3
    unsuccessful_count = count_unsuccessful_attempts(history)
    if unsuccessful_count >= 3:
        escalation_required = True
        escalation_reason = f"Unsuccessful attempts limit reached ({unsuccessful_count} failures)."

    # Check 2c: Emergency safety hazard
    if intent == "Emergency":
        escalation_required = True
        escalation_reason = "Safety emergency reported (possible fire/explosion)."

    # Check 2d: Intents requiring backend database access / physical interventions
    # Warranty (claim only), Repair, Refund, Account, payment checkout issues
    backend_trigger_keywords = ["claim warranty", "warranty claim", "book repair", "refund order", "cancel order", "cancel my order", "verify payment", "payment failed"]
    user_requests_backend = any(kw in user_input_lower for kw in backend_trigger_keywords)
    if user_requests_backend:
        escalation_required = True
        escalation_reason = "User requested a transaction/claims action requiring human backend database updates."

    if escalation_required:
        state["escalation_required"] = True
        state["escalation_reason"] = escalation_reason
        logger.info(f"[Troubleshooting Agent] Direct failsafe escalation triggered. Reason: {escalation_reason}")
        return state

    # Step 3: Run Gemini LLM response generator
    formatted_system = ASSISTANT_SYSTEM_PROMPT.format(kb_context=kb_context, external_context=external_context)
    messages = [
        SystemMessage(content=formatted_system),
        HumanMessage(content=f"History: {history}\n\nUser: {user_input}")
    ]
    gemini_prompt_str = f"System: {formatted_system}\nHuman: History: {history}\n\nUser: {user_input}"

    agent_reply = ""
    gemini_response_str = ""

    try:
        response = call_gemini(messages)
        agent_reply = response.content.strip()
        gemini_response_str = agent_reply

        # Fallback Check: If Gemini cannot answer but we haven't done an external search, do it now and retry
        is_unable = any(phrase in agent_reply.lower() for phrase in ["i don't know", "cannot answer", "cannot help with that", "not sure about", "unable to verify"])
        if is_unable and not needs_external:
            logger.info("[Troubleshooting Agent] Initial response shows low confidence. Retrying with on-demand external search...")
            external_results = search_web_external(user_input, max_results=3)
            if external_results:
                ext_contexts = []
                for r in external_results:
                    ext_contexts.append(
                        f"Source: {r.get('title')}\nURL: {r.get('url')}\nContent: {r.get('body')}"
                    )
                external_context = "\n\n".join(ext_contexts)
                # Re-run LLM
                formatted_system = ASSISTANT_SYSTEM_PROMPT.format(kb_context=kb_context, external_context=external_context)
                messages = [
                    SystemMessage(content=formatted_system),
                    HumanMessage(content=f"History: {history}\n\nUser: {user_input}")
                ]
                response = call_gemini(messages)
                agent_reply = response.content.strip()
                gemini_response_str = agent_reply

        # Check if Gemini output [ESCALATE] tag
        if agent_reply.startswith("[ESCALATE]"):
            escalation_required = True
            explanation = agent_reply.replace("[ESCALATE]", "").strip()
            state["escalation_required"] = True
            state["escalation_reason"] = explanation
            logger.info(f"[Troubleshooting Agent] Gemini requested dynamic escalation: {explanation}")
            return state

    except Exception as e:
        logger.error(f"[Troubleshooting Agent] Gemini call failed: {str(e)}")
        state["escalation_required"] = True
        state["escalation_reason"] = f"Gemini call failed: {str(e)}"
        return state

    # Step 4: Finalize and log interaction
    user_input_lower = user_input.lower()
    if any(word in user_input_lower for word in ["it worked", "fixed now", "issue resolved", "problem solved", "thank you, it works"]):
        state["resolved"] = True
        state["session_status"] = "Resolved"
        agent_reply = "Excellent! I'm glad we could get that resolved. Please let me know if there's anything else I can assist you with today!"

    # Append response to history
    history.append({"role": "assistant", "content": agent_reply})
    state["conversation_history"] = history

    if not state.get("resolved"):
        state["session_status"] = "Waiting for User"

    latency = time.time() - start_time

    # Explicit logging requirement
    logger.info(
        f"\n=========================================\n"
        f"SUPPORT INTERACTION LOG\n"
        f"-----------------------------------------\n"
        f"Session ID: {session_id}\n"
        f"User Message: {user_input}\n"
        f"Topic Intent: {intent}\n"
        f"Retrieved KB Documents: {local_kb_results}\n"
        f"Retrieved External Sources: {external_results}\n"
        f"Gemini Prompt: {gemini_prompt_str[:400]}...\n"
        f"Gemini Response: {gemini_response_str}\n"
        f"Final Response: {agent_reply}\n"
        f"Conversation State: session_status={state.get('session_status')}, priority={state.get('priority')}, sentiment={state.get('sentiment')}\n"
        f"Routing Decision: Continue with Support AI (No Escalation)\n"
        f"Escalation Reason: None\n"
        f"Current Topic: {category}\n"
        f"Previous Topic: unknown\n"
        f"Context Memory (History): {history}\n"
        f"Latency: {latency:.4f}s\n"
        f"========================================="
    )

    return state
