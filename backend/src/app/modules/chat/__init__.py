"""Chat interno: uno por evento y uno general, con menciones y "sin leer"."""

from app.modules.chat.models import ChatMessage, ChatRead
from app.modules.chat.router import router

__all__ = ["ChatMessage", "ChatRead", "router"]
