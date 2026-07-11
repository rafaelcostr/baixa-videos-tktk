import asyncio
import logging

from app.pipeline.contracts import StageResult

logger = logging.getLogger(__name__)

class DiscoveryStage:
    name = "discovery"

    def __init__(self, *, timeout_seconds: float = 180):
        self.timeout_seconds = timeout_seconds

    async def run(self, session, context, *, limit: int, require_theme_relevance: bool):
        from app.modules.discovery.service import run_discovery
        try:
            result = await asyncio.wait_for(run_discovery(
                session, theme=context.theme, limit=limit, sources=context.sources,
                languages=context.languages, media_filter=context.media_filter,
                require_theme_relevance=require_theme_relevance,
            ), timeout=self.timeout_seconds)
        except TimeoutError:
            return StageResult.failed("Busca demorou demais e foi interrompida.", retryable=True)
        except Exception as exc:
            logger.exception("Discovery falhou na coleta %s", context.collection_id)
            return StageResult.failed(f"Falha na busca: {exc}", retryable=True)
        candidates = context.register_candidates(result.items)
        return StageResult.success(candidates) if candidates else StageResult.skipped("Nenhum candidato novo encontrado")
