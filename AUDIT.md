# Auditoria do Media Collector → MediaOS

Data: julho/2026  
Objetivo: inventariar o que já existe para **não recriar** na evolução para MediaOS.

---

## 1. Inventário funcional (o que JÁ existe)

| Capacidade | Status | Localização |
|------------|--------|-------------|
| Descoberta multi-fonte (7 fontes) | ✅ Produção | `app/modules/discovery/` |
| Download vídeo + imagem | ✅ | `engine.py` |
| Pipeline de coleta assíncrono | ✅ | `app/workers/pipeline.py` |
| Fila de jobs concorrente | ✅ | `app/workers/job_queue.py` |
| Normalização 1080×1920 | ✅ | `app/services/normalizer.py` |
| Limpeza metadados + watermark | ✅ | `app/services/cleaner.py` |
| OCR + transcrição | ✅ | `ocr.py`, `transcriber.py` |
| Análise IA textual | ✅ | `ai_analyzer.py`, `ai_knowledge.py` |
| Visão CLIP + YOLO opcional | ✅ | `vision_analyzer.py` |
| Divisão em cenas | ✅ | `scene_splitter.py` |
| Embeddings texto + visual | ✅ | `embeddings.py` |
| Busca FTS + semântica híbrida | ✅ | `search.py`, `semantic_search.py` |
| Dedup hash + perceptual | ✅ | `dedup.py`, `perceptual_dedup.py` |
| Clustering + duplicados | ✅ | `clustering.py` |
| API ContentOS | ✅ | `app/api/routes/contentos.py` |
| Webhooks + sync events | ✅ | `webhooks.py`, `SyncEvent` |
| Agendamentos cron | ✅ | `scheduler_service.py` |
| Dashboard | ✅ | `dashboard.py` + UI |
| UI web completa | ✅ | `static/` |

---

## 2. Nova organização modular (implementada)

```
app/
├── core/                    # Auth, segurança, eventos, utilitários
│   ├── auth.py
│   ├── security.py
│   ├── events.py
│   └── text.py
├── modules/
│   ├── discovery/           # Adapters por fonte + engine (CÓDIGO REAL)
│   ├── processing/          # Facade → services de pós-processamento
│   ├── intelligence/        # Facade → IA, visão, cenas
│   ├── catalog/             # Facade → busca, dedup, clustering
│   └── integration/         # Facade → webhooks, scheduler, organizer
├── services/                # Implementação (compatibilidade; migração gradual)
├── workers/                 # Pipeline e fila
├── api/routes/              # REST
└── database/                # ORM + migrações
```

`app/services/` permanece como camada de implementação. Os módulos em `app/modules/` são a **fronteira de domínio** — novos recursos devem entrar pelos módulos, não duplicando em `services/`.

---

## 3. Mapeamento MediaOS (prompt futuro → código atual)

| Conceito MediaOS | Já temos | Falta |
|------------------|----------|-------|
| Discovery Engine | `discovery/engine.py` + adapters | Reputation, ranking, query expansion |
| License Intelligence | — | Módulo novo |
| Visual Fingerprint | pHash + CLIP embedding | Motion, audio fingerprint |
| Scene Graph | `VideoScene` básico | Grafo rico, transições |
| Face/Logo Detection | YOLO genérico | Modelos dedicados, clustering de faces |
| Music Intelligence | áudio extraído | BPM, gênero, energia |
| Hook/Viral Analyzer | — | Pesquisa ML |
| Knowledge Graph | tags + embeddings | Grafo de entidades |
| Semantic Cache | embeddings em SQLite | Redis/cache layer |
| Recommendation Engine | busca semântica | Sugestões proativas |
| Plugin System | adapters por arquivo | Registry dinâmico `plugins/` |
| Event Bus | `MediaEvent` + sync/webhooks | Bus interno completo |
| Escala Postgres/S3/Redis | SQLite local | Infra produção |

---

## 4. Código morto removido / corrigido

| Item | Ação |
|------|------|
| `import json` em downloader | Removido (shim) |
| `import Path` em dashboard | Removido |
| `index_video_fts` import no pipeline | Removido |
| `SearchQuery` schema não usado | Removido |
| `PHASH_THRESHOLD` constante morta | Removido |
| `_merge_objects` duplicado | Unificado em `core/text.py` |
| `_base_opts` duplicado | Unificado em `discovery/base.py` |
| FTS rebuild a cada boot | Corrigido: só cria se não existir |
| `save_stats` ignorado | Corrigido: respeitado no pipeline |
| Reanalyze só vídeo | Corrigido: suporta imagens |
| Threshold hardcoded `8` em clustering | Usa `settings.perceptual_hash_threshold` |

---

## 5. Segurança (pentest / hardening)

### Corrigido nesta auditoria

| Risco | Severidade | Mitigação |
|-------|------------|-----------|
| API aberta (coletas, webhooks, admin) | Alta | `require_api_key` em rotas mutáveis |
| Webhook SSRF | Alta | `validate_external_url()` bloqueia IPs privados/localhost |
| Secret exposto em GET webhooks | Média | `WebhookPublicResponse` sem secret |
| Headers de segurança ausentes | Média | `SecurityHeadersMiddleware` |
| Tema sem validação | Baixa | `validate_theme()` |
| FTS drop a cada restart | Baixa (DoS local) | Migração incremental |

### Pendente (roadmap)

| Risco | Recomendação |
|-------|--------------|
| `/media` público sem auth | URLs assinadas ou proxy autenticado |
| `debug=True` default | `DEBUG=false` em produção |
| Sem rate limiting | Middleware por IP/API key |
| Sem CORS restrito | Configurar se expor externamente |
| `languages` não aplicado no pipeline | Implementar filtro ou remover da UI |
| Path traversal via DB poisoned | Validar paths contra `media_dir` |

### Configuração recomendada produção

```env
CONTENTOS_API_KEY=<chave-forte>
REQUIRE_API_KEY=true
DEBUG=false
```

Na UI: Dashboard → campo **API Key** (salvo em `sessionStorage`).

---

## 6. Dependências

| Pacote | Usado? | Nota |
|--------|--------|------|
| fastapi, uvicorn, sqlalchemy, aiosqlite | ✅ | Core |
| yt-dlp, httpx, Pillow, imagehash | ✅ | Download/processamento |
| fastembed, pytesseract | ✅ | IA/OCR |
| apscheduler | ✅ | Cron |
| aiofiles | ❌ | Remover ou usar em streaming futuro |
| python-multipart | ❌ | Remover até haver upload |
| ultralytics | Opcional | YOLO quando `ENABLE_YOLO=true` |
| openai-whisper | Opcional | Não listado em requirements |

---

## 7. Português corrigido

- UI (`index.html`, `app.js`): acentuação completa
- API: mensagens de erro com acentos
- Logs internos: mantidos sem acento (padrão dev) — pode padronizar depois

---

## 8. O que NÃO recriar

Ao evoluir para MediaOS, **reutilizar**:

1. `app/modules/discovery/` — base do Discovery Engine
2. `app/workers/pipeline.py` — orquestração de ingestão
3. `app/services/embeddings.py` — base do fingerprint semântico
4. `app/services/intelligence.py` — orquestrador de análise
5. `app/services/semantic_search.py` — busca híbrida
6. `app/api/routes/contentos.py` — contrato ContentOS
7. `app/core/events.py` — base do Event Bus
8. `app/database/models.py` — expandir, não substituir

---

## 9. Próximo passo

Ver `ROADMAP.md` para fases técnicas detalhadas.
