from fastapi import FastAPI
from app.api.chat_routes import router as chat_router
from app.api.document_routes import router as document_router

app = FastAPI(
    title="Enterprise AI Document Assistant",
    description="AI-powered document intelligence application",
    version="1.0.0"
)

@app.get("/")
def home():
    return {
        "message": "Welcome to Enterprise AI Document Assistant!"
    }

@app.get("/health")
def health():
    return {
        "status": "healthy"
    }

app.include_router(chat_router)
app.include_router(document_router)