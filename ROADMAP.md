# Roadmap Técnico — Media Collector → MediaOS

Estratégia: **evolução incremental**, reutilizando 100% do que já existe.  
Cada fase entrega valor sem quebrar a API atual.

---

## Visão das fases

```
Fase 0 ✅  Auditoria + modularização + segurança
Fase 1 ✅  Discovery Engine avançado
Fase 2 ✅  MediaScore + License + Ranking
Fase 3 ✅  Fingerprint visual completo + /similar
Fase 4 ✅  Scene Graph + Asset Relationships
Fase 5 ✅  API Agentes expandida + Semantic Cache
Fase 6 ✅  ML avançado (plugins opcionais)
Fase 7 ✅  Escala (Postgres, S3, Redis, workers)
```

---

## Fase 0 — Fundação ✅ (esta entrega)

**Objetivo:** Organizar, proteger e documentar sem recriar funcionalidades.

### Entregas
- [x] `app/core/` — auth, security, events, text
- [x] `app/modules/` — discovery real + facades por domínio
- [x] Hardening: API key, SSRF webhooks, headers, validação de tema
- [x] Código morto removido, bugs corrigidos
- [x] Português na UI/API
- [x] `AUDIT.md` + `ROADMAP.md`

### Arquivos-chave
| Novo | Função |
|------|--------|
| `app/core/auth.py` | `require_api_key`, `optional_api_key` |
| `app/core/security.py` | SSRF, validação de tema |
| `app/modules/discovery/*` | Adapters isolados por fonte |

### Critério de aceite
- `python -c "from app.main import app"` sem erros
- Coleta + busca + ContentOS funcionando
- Rotas mutáveis exigem key quando `REQUIRE_API_KEY=true`

---

## Fase 1 — Discovery Engine ✅ (implementada)

**Objetivo:** Motor de descoberta inteligente com reputação e expansão de query.

### Entregas
- [x] `contracts.py` — Protocol `SourceAdapter`
- [x] `registry.py` — registro dinâmico de adapters
- [x] `reputation.py` — score por fonte + auto-ranking
- [x] `query_expansion.py` — sinônimos, traduções, subcategorias
- [x] Adapters: Unsplash, Videvo, Reddit
- [x] Tabelas `source_stats`, `query_expansions`
- [x] `GET /api/discovery/sources`
- [x] `POST /api/discovery/preview`
- [x] Pipeline integrado com expansão + reputação
- [x] UI: novas fontes + prévia de descoberta

### Reutilizar
- `app/modules/discovery/engine.py`
- Todos os adapters existentes

### Implementar
```
app/modules/discovery/
├── reputation.py      # score por fonte (sucesso, latência, qualidade)
├── query_expansion.py # sinônimos, traduções, subcategorias
├── registry.py        # registro dinâmico de adapters (base do plugin system)
└── contracts.py       # Protocol SourceAdapter
```

### Novos adapters (prioridade)
1. Unsplash (imagens, API)
2. Videvo (stock)
3. Reddit (yt-dlp)

### DB
```sql
source_stats (source, success_rate, avg_latency_ms, reputation_score, updated_at)
query_expansions (theme, expanded_terms_json)
```

### API
- `GET /api/discovery/sources` — fontes + reputation
- `POST /api/discovery/preview` — preview de URLs sem baixar

### Critério de aceite
- Engine escolhe fontes automaticamente por reputation
- Query "Dubai" expande para ≥5 variações configuráveis

---

## Fase 2 — MediaScore + License ✅ (implementada)

**Objetivo:** Score unificado e inteligência de licença.

### Entregas
- [x] `license.py` — detecção por fonte + metadados
- [x] `media_score.py` — score composto (visual, áudio, engajamento, resolução, completude, licença)
- [x] `scoring.py` — aplicação no pipeline
- [x] Colunas `media_score`, `license_type`, `license_details`, `media_score_details`
- [x] `GET /api/media/quality/{id}`
- [x] `GET /api/media/license`
- [x] Filtros `license_type`, `min_media_score`, `commercial_only` em ContentOS

### Reutilizar
- `parse_stats`, análise IA, perceptual hash
- Filtros ContentOS existentes

### Implementar
```
app/modules/intelligence/
├── media_score.py     # score composto (visual, áudio, engajamento, licença)
└── license.py         # CC, Royalty Free, Editorial, Unknown, Restricted
```

### DB
```sql
videos.media_score FLOAT
videos.license_type VARCHAR(32)
videos.license_details TEXT
```

### API
- `GET /api/media/quality/{id}`
- `GET /api/media/license` — distribuição
- Filtro `license_type` em `/api/contentos/clips`

### Critério de aceite
- Todo item indexado tem `media_score` e `license_type`
- ContentOS pode filtrar só conteúdo comercial

---

## Fase 3 — Visual Fingerprint + Similar ✅ (implementada)

**Objetivo:** Encontrar mídias parecidas cross-platform.

### Entregas
- [x] `fingerprint.py` — CLIP + pHash + histograma de cores + objetos + motion
- [x] `similarity.py` — busca por vizinhos com score composto
- [x] Coluna `fingerprint_json` em `videos`
- [x] Clustering visual cross-platform
- [x] Dedup cross-source via fingerprint
- [x] `GET /api/media/similar/{id}`
- [x] `GET /api/media/clusters`
- [x] UI: botão Similares + Explorer de clusters

### Reutilizar
- `embeddings.py` (CLIP)
- `perceptual_hash.py`
- `clustering.py`

### Implementar
```
app/modules/catalog/
├── fingerprint.py     # CLIP + pHash + cores + motion básico
└── similarity.py      # busca por vizinhos
```

### API
- `GET /api/media/similar/{id}`
- `GET /api/media/clusters`

### Critério de aceite
- Similar funciona entre TikTok e Pexels para mesmo tema visual
- Duplicados cross-source detectados

---

## Fase 4 — Scene Graph + Relationships ✅ (implementada)

**Objetivo:** Vídeo como grafo; relacionamentos entre ativos.

### Entregas
- [x] `scene_graph.py` — nós (objetos, emoções, cores, motion, texto, tags)
- [x] `relationships.py` — similar_to, same_author, same_theme, same_source, same_cluster, same_music, same_person
- [x] Tabela `asset_relationships`
- [x] `graph_json` em `videos` e `video_scenes`
- [x] `GET /api/media/graph/{id}`
- [x] `GET /api/media/relationships/{id}`
- [x] UI: botão Grafo na biblioteca

### Reutilizar
- `VideoScene`, `intelligence.py`, `clustering.py`

### Implementar
```
app/modules/intelligence/
├── scene_graph.py     # nós: objetos, emoções, cores, movimento, texto
└── relationships.py   # similar_to, same_author, same_theme, same_person

app/database/models.py
├── AssetRelationship
└── SceneGraphNode (ou JSON em video_scenes.graph_json)
```

### API
- `GET /api/media/graph/{id}`
- `GET /api/media/relationships/{id}`

### Critério de aceite
- Cena exporta objetos + emoção + embedding
- Relacionamentos `similar_to` automáticos

---

## Fase 5 — API Agentes + Cache (3 semanas) ✅

**Objetivo:** ContentOS consome tudo via API; cache semântico.

### Reutilizar
- Toda API `/api/contentos/*`
- `semantic_search.py`

### Implementar
```
app/modules/catalog/
├── semantic_cache.py  # cache de queries semânticas
└── agent_api.py       # recommend / objects / styles

app/api/routes/media.py  # endpoints unificados
app/core/event_bus.py    # emit_event → sync_events + webhooks
```

### Endpoints
| Endpoint | Função | Status |
|----------|--------|--------|
| `POST /api/media/recommend` | Sugestões por tema | ✅ |
| `GET /api/media/styles` | Distribuição de estilos | ✅ |
| `GET /api/media/objects` | Explorer de objetos | ✅ |
| `POST /api/media/reprocess` | Fila de reprocessamento | ✅ |
| `GET /api/media/cache/stats` | Stats do cache | ✅ |

### Event Bus
Emitir `MediaEvent` via `emit_event` (webhooks + `sync_events`): downloaded, cleaned, analyzed, indexed, reprocessed, collection.completed.

### Critério de aceite
- [x] ContentOS nunca acessa arquivos diretamente
- [x] Query repetida usa cache semântico (`ENABLE_SEMANTIC_CACHE`)
- [x] UI: Recomendar + Estilos/Objetos/Cache no dashboard

---

## Fase 6 — ML Avançado (contínuo, por plugin) ✅

Cada feature = plugin opcional com flag `ENABLE_*` (**desligado por default**).

| Plugin | Flag | Status |
|--------|------|--------|
| `hook_detection` | `ENABLE_HOOK_DETECTION` | ✅ heurística (cenas + ritmo) |
| `motion_analysis` | `ENABLE_MOTION_ANALYSIS` | ✅ ffmpeg + Pillow |
| `music_intelligence` | `ENABLE_MUSIC_INTELLIGENCE` | ✅ ffmpeg volumedetect (BPM via librosa futuro) |
| `cinematic_style` | `ENABLE_CINEMATIC_STYLE` | ✅ heurística |
| `face_clustering` | `ENABLE_FACE_CLUSTERING` | ⏳ stub (LGPD / face_recognition) |
| `logo_detection` | `ENABLE_LOGO_DETECTION` | ⏳ stub + hints OCR |
| `viral_pattern` | `ENABLE_VIRAL_PATTERN` | ✅ heurística R&D |

### Estrutura
```
app/modules/plugins/
├── contracts.py
├── registry.py
├── runner.py / enrich.py
├── hook_detection/
├── motion_analysis/
├── music_intelligence/
├── cinematic_style/
├── face_clustering/
├── logo_detection/
└── viral_pattern/
```

### API
- `GET /api/media/plugins` — status dos plugins
- `GET /api/media/plugins/{video_id}` — resultados em `plugin_json`

### Critério de aceite
- [x] Plugins carregam sem alterar núcleo
- [x] Desabilitados por default
- [x] Pipeline + reanalyze aplicam plugins habilitados

---

## Fase 7 — Escala (quando necessário) ✅

**Gatilho:** >100k ativos ou múltiplos workers.  
**Default:** SQLite + `media/` local + fila em memória — app sobe sem Postgres/Redis/S3.

| Componente | Default | Produção (env) |
|------------|---------|----------------|
| Banco | SQLite | `DATABASE_URL=postgresql+asyncpg://...` |
| Arquivos | `STORAGE_BACKEND=local` | `STORAGE_BACKEND=s3` + MinIO/S3 |
| Fila | `JOB_QUEUE_BACKEND=memory` | `JOB_QUEUE_BACKEND=redis` + worker |
| Embeddings | JSON | `EMBEDDING_BACKEND=json` (pgvector reservado) |
| API | `/api/*` | `/api/v1/*` alias estável |

### Entregas
- [x] `DATABASE_URL` respeitado (não força mais SQLite)
- [x] `app/storage/` — local | s3
- [x] Fila memory | redis + `python -m app.workers.redis_worker`
- [x] `/api/v1/*` alias de `/api/*`
- [x] `GET /health/scale`
- [x] `scripts/migrate_to_postgres.py`

### Critério de aceite
- [x] App inicia sem serviços externos
- [x] Mesmos endpoints ContentOS (`/api` e `/api/v1`)

---

## Dashboards futuros (pós Fase 3)

| Dashboard | Fase |
|-----------|------|
| Discovery (fontes, falhas, score) | 1 |
| License | 2 |
| Quality | 2 |
| Cluster Explorer | 3 |
| Object Explorer | 5 |
| Knowledge Graph visual | 4 |
| Face Explorer | 6 |

---

## Regras de ouro (todas as fases)

1. **Nunca recriar** — estender módulos existentes
2. **Nunca duplicar** — um score (`media_score`), um bus de eventos
3. **MediaOS não cria/publica** — só entende e serve mídia
4. **API estável** — ContentOS depende dela
5. **Testes de regressão** — coleta pequena após cada fase

---

## Estimativa total

| Fases | Duração estimada |
|-------|------------------|
| 0 ✅ | 1 semana |
| 1–2 | 6–8 semanas |
| 3–4 | 8–9 semanas |
| 5 | 3 semanas |
| 6 | contínuo |
| 7 | 4–6 semanas (quando escalar) |

**MVP MediaOS (Fases 0–3):** ~12–14 semanas  
**MediaOS completo (Fases 0–5):** ~18–22 semanas
