"""Marca o schema atual como baseline.

Revision ID: 20260710_0001
"""

revision = "20260710_0001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    """O schema inicial continua criado por Base.metadata durante a transição."""

def downgrade():
    """Baseline não remove tabelas existentes."""
