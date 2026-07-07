import os
from dotenv import load_dotenv

load_dotenv()

# Centralized Google Gemini Configuration
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.1"))
MAX_OUTPUT_TOKENS = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "1000"))
TOP_P = float(os.getenv("GEMINI_TOP_P", "0.95"))
TOP_K = int(os.getenv("GEMINI_TOP_K", "40"))
TIMEOUT = float(os.getenv("GEMINI_TIMEOUT", "30.0"))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
