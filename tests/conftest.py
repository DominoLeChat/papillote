import os, sys, tempfile
from pathlib import Path

# Base de données jetable, AVANT tout import de l'application
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="papillote-tests-")
FIXTURES = Path(__file__).parent / "fixtures"
