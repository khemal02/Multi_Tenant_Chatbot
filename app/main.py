from fastapi import FastAPI

app = FastAPI(
    title="Multi-tenant Chatbot API",
    version="0.1.0",
)


@app.get("/", tags=["health"])
async def root() -> dict[str, str]:
    return {"message": "API is running"}


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
