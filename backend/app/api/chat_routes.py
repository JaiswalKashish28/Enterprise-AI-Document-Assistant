from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.api.dependencies import get_current_user
from app.models.user import User
from app.services.rag_service import RAGService
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["Chat"])
rag_service = RAGService()

class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)

@router.post("/ask")
def ask_question(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = rag_service.ask_document(request.question, owner_id=current_user.id)
        return result
    except Exception:
        logger.exception("Error while processing chat question")
        raise HTTPException(status_code=500, detail="Unable to process your question.")