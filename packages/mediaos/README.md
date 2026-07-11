# packages/mediaos — Destino da arquitetura

Este diretório será o **domínio MediaOS** quando a migração estiver completa.

## Estado atual

O código vive em `app/modules/` com implementação em `app/services/`.  
Não mover para `packages/mediaos/` até a Fase 1 do roadmap estar estável.

## Mapeamento planejado

```
packages/mediaos/
├── domain/           ← models, events, contracts (de app/core + app/database)
├── application/      ← use cases (pipeline, reanalyze, search)
├── infrastructure/   ← sqlite, ffmpeg, yt-dlp, httpx
├── discovery/        ← de app/modules/discovery/
├── intelligence/     ← de app/modules/intelligence/
├── catalog/          ← de app/modules/catalog/
├── integration/      ← de app/modules/integration/
├── api/              ← de app/api/routes/
└── workers/          ← de app/workers/
```

## Regra

Mover **um módulo por vez**. Manter re-exports em `app/` até ContentOS migrar imports.
