from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.services.rag_service import RAGService

router = APIRouter(prefix="/api/chat", tags=["Chat"])
rag_service = RAGService()

class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)

@router.post("/ask")
def ask_question(request: ChatRequest):
    try:
        result = rag_service.ask_document(request.question)
        return result
    except Exception as exc:
        raise HTTPException(
            status_code= 500,
            detail= "Unable to process your question."
        ) from exc 