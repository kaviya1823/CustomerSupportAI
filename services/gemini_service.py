import os
import time
import re
import json
from typing import List, Dict, Any, Optional, Generator
from google import genai
from google.genai import types
from google.genai.errors import APIError
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from config.config import (
    MODEL_NAME, TEMPERATURE, MAX_OUTPUT_TOKENS, TOP_P, TOP_K, TIMEOUT, GEMINI_API_KEY
)
from config.settings import logger

_client: Optional[genai.Client] = None

def get_gemini_client() -> genai.Client:
    global _client
    if _client is None:
        api_key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            logger.warning("GEMINI_API_KEY is not set. API calls will fail.")
        _client = genai.Client(api_key=api_key)
    return _client

def convert_messages_for_gemini(messages: List[BaseMessage]):
    """
    Converts LangChain messages to Gemini SDK contents format.
    Extracts system prompt and regular content.
    """
    system_instruction = []
    contents = []
    
    for msg in messages:
        if isinstance(msg, SystemMessage):
            system_instruction.append(msg.content)
        elif isinstance(msg, HumanMessage):
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=msg.content)]
                )
            )
        elif isinstance(msg, AIMessage):
            contents.append(
                types.Content(
                    role="model",
                    parts=[types.Part.from_text(text=msg.content)]
                )
            )
        else:
            role = "user" if getattr(msg, "type", "human") == "human" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg.content)]
                )
            )
            
    system_instruction_str = "\n".join(system_instruction) if system_instruction else None
    return system_instruction_str, contents

def call_gemini(
    messages: List[BaseMessage],
    temperature: Optional[float] = None,
    max_output_tokens: Optional[int] = None,
) -> AIMessage:
    """
    Calls the Google Gemini API with retries and exponential backoff.
    Returns an AIMessage containing the response content to keep agent compatibility.
    """
    client = get_gemini_client()
    temp = temperature if temperature is not None else TEMPERATURE
    max_tokens = max_output_tokens if max_output_tokens is not None else MAX_OUTPUT_TOKENS
    
    system_instruction, contents = convert_messages_for_gemini(messages)
    
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temp,
        max_output_tokens=max_tokens,
        top_p=TOP_P,
        top_k=TOP_K,
    )
    
    max_retries = 3
    base_delay = 2.0
    last_error = None
    
    for attempt in range(1, max_retries + 1):
        logger.info(f"Attempting Gemini call using model: '{MODEL_NAME}' (Attempt {attempt}/{max_retries})")
        start_time = time.time()
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=contents,
                config=config,
            )
            
            latency = time.time() - start_time
            logger.info(f"Gemini call succeeded. Latency: {latency:.3f}s | Model: {MODEL_NAME}")
            
            if not response or not response.text:
                raise ValueError("Received empty or safety-blocked response from Gemini API.")
                
            return AIMessage(content=response.text)
            
        except APIError as e:
            latency = time.time() - start_time
            last_error = e
            logger.error(
                f"Gemini API failure on attempt {attempt}/{max_retries}. Latency: {latency:.3f}s. Error: {str(e)}"
            )
            if attempt < max_retries:
                sleep_time = base_delay * (2 ** (attempt - 1))
                logger.info(f"Retrying in {sleep_time:.2f} seconds...")
                time.sleep(sleep_time)
        except Exception as e:
            latency = time.time() - start_time
            last_error = e
            logger.error(
                f"Unexpected error on attempt {attempt}/{max_retries}. Latency: {latency:.3f}s. Error: {str(e)}"
            )
            if attempt < max_retries:
                sleep_time = base_delay * (2 ** (attempt - 1))
                logger.info(f"Retrying in {sleep_time:.2f} seconds...")
                time.sleep(sleep_time)
                
    logger.critical("All Gemini API attempts failed.")
    raise RuntimeError(f"All Gemini API retries failed. Last error: {str(last_error)}")

def call_gemini_stream(
    messages: List[BaseMessage],
    temperature: Optional[float] = None,
    max_output_tokens: Optional[int] = None,
) -> Generator[str, None, None]:
    """
    Calls the Google Gemini API with streaming responses.
    """
    client = get_gemini_client()
    temp = temperature if temperature is not None else TEMPERATURE
    max_tokens = max_output_tokens if max_output_tokens is not None else MAX_OUTPUT_TOKENS
    
    system_instruction, contents = convert_messages_for_gemini(messages)
    
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temp,
        max_output_tokens=max_tokens,
        top_p=TOP_P,
        top_k=TOP_K,
    )
    
    logger.info(f"Initiating streaming Gemini call using model: '{MODEL_NAME}'")
    start_time = time.time()
    try:
        response_stream = client.models.generate_content_stream(
            model=MODEL_NAME,
            contents=contents,
            config=config,
        )
        for chunk in response_stream:
            if chunk.text:
                yield chunk.text
        latency = time.time() - start_time
        logger.info(f"Gemini streaming completed. Latency: {latency:.3f}s")
    except Exception as e:
        logger.error(f"Gemini streaming call failed: {str(e)}", exc_info=True)
        raise e

def parse_json_from_llm_response(text: str) -> Dict[str, Any]:
    """
    Helper to extract and parse JSON content from an LLM response string.
    Supports parsing raw JSON or JSON wrapped in markdown code blocks.
    """
    if not text:
        return {}
        
    text_stripped = text.strip()
    try:
        return json.loads(text_stripped)
    except json.JSONDecodeError:
        pass
        
    pattern = r"```(?:json)?\s*(\{.*?\})\s*```"
    match = re.search(pattern, text_stripped, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass
            
    start = text_stripped.find("{")
    end = text_stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text_stripped[start:end+1].strip())
        except json.JSONDecodeError:
            pass
            
    logger.error(f"Failed to parse JSON from LLM response text: '{text[:150]}...'")
    return {}

def test_gemini_connection() -> str:
    """Tests the Gemini connection and returns the name of the active model."""
    test_msg = [SystemMessage(content="You are a helper."), HumanMessage(content="Hello. Respond with 'ok'.")]
    try:
        response = call_gemini(test_msg)
        return MODEL_NAME
    except Exception as e:
        logger.error(f"Gemini test connection failed: {str(e)}")
        raise e
