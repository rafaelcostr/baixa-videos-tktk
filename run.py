import uvicorn

from app.config import settings

if __name__ == "__main__":
    # reload=False: hot-reload mata o worker no meio da coleta e deixa "PROCESSANDO" eterno.
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )
