import os
import sys
from pathlib import Path

# A máquina pode possuir DEBUG=release ou outro valor usado por ferramentas
# externas. Os testes precisam de configuração determinística da aplicação.
os.environ["DEBUG"] = "false"
os.environ["REQUIRE_API_KEY"] = "false"


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
