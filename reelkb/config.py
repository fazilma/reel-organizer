import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_LLM_MODEL = os.environ.get("OLLAMA_LLM_MODEL", "qwen2.5:7b")
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
DATA_DIR = Path(os.environ.get("DATA_DIR", "./data"))
IG_USERNAME = os.environ.get("IG_USERNAME", "")
IG_PROFILE_DIR = Path(os.environ.get("IG_PROFILE_DIR", "./.ig_profile"))
