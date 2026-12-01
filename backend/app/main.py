from fastapi import FastAPI
from app.api.chat_routes import router as chat_router
from app.api.document_routes import router as document_router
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