from fastapi import FastAPI
from app.api.chat_routes import router as chat_router
from app.api.document_routes import router as document_router
from app.api.auth_routes import router as auth_router
from app.api.protected_test_routes import router as protected_test_router
from app.api.conversation_routes import router as conversation_router
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Enterprise AI Document Assistant",
    description="AI-powered document intelligence application",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware, allow_origins = [
        "http://localhost:5173",
        "http://127.0.0.1:8080",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
app.include_router(auth_router)
app.include_router(protected_test_router)
app.include_router(conversation_router)