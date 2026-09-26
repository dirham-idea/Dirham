from agno.models.ollama import Ollama
from app.config import settings


gpt = Ollama(
	id=settings.OLLAMA_MODEL,
	host=settings.OLLAMA_BASE_URL,
	options={"temperature": 0.4},
)

AGENT_RESPONSE_KEYS = {
    "agent": ["answer"],
}