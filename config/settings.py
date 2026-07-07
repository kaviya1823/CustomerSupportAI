import os
import logging
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Centralized settings
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.75"))
DB_PATH = os.getenv("DB_PATH", "support.db")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
SECURE_TOKEN = f"admin-session-token-{ADMIN_PASSWORD}"
LOG_LEVEL_STR = os.getenv("LOG_LEVEL", "INFO").upper()

# Ensure logs directory exists
os.makedirs("logs", exist_ok=True)
os.makedirs("static/audio", exist_ok=True)

# Map string level to logging level
log_level = getattr(logging, LOG_LEVEL_STR, logging.INFO)

# Setup logging configuration
logger = logging.getLogger("freshcust")
logger.setLevel(log_level)

# Clear existing handlers
if logger.hasHandlers():
    logger.handlers.clear()

# File handler for logs/app.log
file_handler = logging.FileHandler("logs/app.log", encoding="utf-8")
file_handler.setLevel(log_level)

# Console handler for terminal output
console_handler = logging.StreamHandler()
console_handler.setLevel(log_level)

# Common Formatter
formatter = logging.Formatter(
    "%(asctime)s [%(levelname)s] %(name)s - %(filename)s:%(lineno)d - %(message)s"
)
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

# Add handlers
logger.addHandler(file_handler)
logger.addHandler(console_handler)

logger.info("Centralized settings and logging system initialized successfully.")
