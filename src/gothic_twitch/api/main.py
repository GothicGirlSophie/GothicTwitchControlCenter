
from fastapi import FastAPI

app = FastAPI(
    title="Gothic Twitch Control Center",
    description="Central streaming control system",
    version="1.0.0-alpha.1",
)


@app.get("/")
async def root():
    return {
        "application": "Gothic Twitch Control Center",
        "version": "1.0.0-alpha.1",
        "status": "online",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "backend",
    }
