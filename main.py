import os
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from config.settings import logger
from api.routes import router

# Ensure required folders exist
os.makedirs("static/audio", exist_ok=True)
os.makedirs("logs", exist_ok=True)

app = FastAPI(
    title="Smartphone Customer Support API",
    description="Backend API for the Multi-Agent Customer Support System featuring LangGraph, FAISS, and SQLite.",
    version="1.0.0"
)

# Enable CORS for frontend flexibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(router)

# Mount the static files directory at root
# Serving Customer Portal, Admin Dashboard, styles, JS, and TTS audio files
app.mount("/", StaticFiles(directory="static", html=True), name="static")

@app.on_event("startup")
async def startup_event():
    logger.info("FastAPI Customer Support System application has started.")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("FastAPI Customer Support System application is shutting down.")

if __name__ == "__main__":
    logger.info("Launching server locally on port 8000...")
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
