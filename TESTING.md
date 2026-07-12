# Testes e versões do Python

## Versões suportadas

- Python 3.11, 3.12 e 3.13: suportados e recomendados.
- Python 3.14: experimental; a suíte deve passar, mas dependências assíncronas ainda podem emitir avisos de compatibilidade.
- Python 3.15 ou superior: ainda não suportado.

Para desenvolvimento previsível, use um ambiente virtual com Python 3.13.

## Instalação

```powershell
python -m pip install -r requirements-dev.txt
```

## Comandos

Testes rápidos:

```powershell
python -m pytest tests/unit
```

Suíte sem integrações externas:

```powershell
python -m pytest -m "not external and not redis and not postgres and not smoke"
```

Cobertura obrigatória:

```powershell
python -m pytest --cov=app --cov-branch --cov-report=term-missing --cov-report=html
```

Smoke test real mínimo (internet, download, FFmpeg, YOLO e banco):

```powershell
python scripts/smoke_real_collection.py `
  --theme "smoke pipeline real" `
  --source smoke `
  --url "https://samplelib.com/lib/preview/mp4/sample-5s.mp4"
```

O comando cria uma coleta e um item reais na biblioteca configurada. Use uma URL pública
pequena e execute conscientemente em ambientes de desenvolvimento ou homologação.

O piso obrigatório atual é 41%, alcançado após a cobertura dos fluxos críticos de pipeline, inteligência, catálogo e plugins. Ele deve subir junto com as próximas etapas e nunca ser reduzido para acomodar regressões.

## Marcadores

- `unit`: isolado, rápido e sem infraestrutura; a pasta `tests/unit` também pode ser executada diretamente.
- `integration`: API, banco ou múltiplos componentes.
- `external`: usa rede ou serviço externo.
- `redis`: exige Redis.
- `postgres`: exige PostgreSQL.
- `smoke`: validação real controlada do fluxo principal.
