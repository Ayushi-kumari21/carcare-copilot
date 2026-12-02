"""CarCare Copilot backend: the FastAPI app.

Run it from the backend/ folder with:
    uvicorn app.main:app --reload
Then open http://localhost:8000/docs to see and try every endpoint.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config

app = FastAPI(
    title="CarCare Copilot API",
    description="Honest car-care advice for owners, and decline intelligence for dealers.",
    version="0.1.0",
)

# Let the React apps (customer app, dealer console) call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health-check", tags=["system"])
def health_check():
    """Quick check that the server is running."""
    return {"status": "ok", "service": "carcare-copilot-backend"}
