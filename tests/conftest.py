import os, sys, tempfile
from pathlib import Path

# Base de données jetable, AVANT tout import de l'application
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="papillote-tests-")
os.environ["PAPILLOTE_CUPS"] = "0"            # pas de CUPS pendant les tests
FIXTURES = Path(__file__).parent / "fixtures"
os.environ.setdefault("PAPILLOTE_AUTH", "0")      # tests sans connexion, sauf test_comptes
