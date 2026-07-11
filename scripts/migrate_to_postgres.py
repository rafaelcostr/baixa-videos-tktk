"""
Migração SQLite → PostgreSQL (zero downtime operacional).

Uso:
  1. Subir Postgres e criar database vazia.
  2. Definir DATABASE_URL=postgresql+asyncpg://user:pass@host/mediaos
  3. Rodar uma vez a API (ou este script) para create_all no Postgres.
  4. Exportar dados do SQLite e importar.

Exemplo com pgloader (recomendado):
  pgloader data/media_collector.db postgresql://user:pass@localhost/mediaos

Ou dump SQL:
  python scripts/migrate_to_postgres.py --dump-only > dump.sql

Durante a migração:
  - Mantenha a API no SQLite (leitura/escrita).
  - Replique para Postgres.
  - Troque DATABASE_URL e reinicie (cutover curto).
  - /api e /api/v1 continuam iguais para o ContentOS.
"""

from __future__ import annotations

import argparse
import asyncio
import sqlite3
from pathlib import Path

from app.config import settings

TABLES = [
    "collections",
    "videos",
    "video_analysis",
    "video_scenes",
    "asset_relationships",
    "video_comments",
    "scheduled_jobs",
    "webhooks",
    "sync_events",
    "source_stats",
    "query_expansions",
    "semantic_cache",
]


def dump_sqlite(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    print("-- MediaOS dump from", db_path)
    for table in TABLES:
        try:
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
        except sqlite3.OperationalError:
            continue
        if not rows:
            continue
        cols = rows[0].keys()
        print(f"-- table {table} ({len(rows)} rows)")
        for row in rows:
            values = []
            for col in cols:
                val = row[col]
                if val is None:
                    values.append("NULL")
                elif isinstance(val, (int, float)):
                    values.append(str(val))
                else:
                    escaped = str(val).replace("'", "''")
                    values.append(f"'{escaped}'")
            print(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(values)});"
            )
    conn.close()


async def init_target() -> None:
    from app.database.db import init_db

    await init_db()
    print("Schema alvo inicializado via create_all:", settings.database_url.split("@")[-1])


def main() -> None:
    parser = argparse.ArgumentParser(description="Migração MediaOS → Postgres")
    parser.add_argument("--dump-only", action="store_true", help="Gera INSERTs do SQLite")
    parser.add_argument(
        "--init-target",
        action="store_true",
        help="Cria schema no DATABASE_URL atual (Postgres)",
    )
    parser.add_argument(
        "--sqlite",
        type=Path,
        default=settings.data_dir / "media_collector.db",
        help="Caminho do SQLite origem",
    )
    args = parser.parse_args()

    if args.init_target:
        asyncio.run(init_target())
        return

    if args.dump_only or True:
        dump_sqlite(args.sqlite)


if __name__ == "__main__":
    main()
