"""Auto-découverte des plugins de tickets. Contrat d'un plugin :
  PLUGIN = {"id", "name", "icon", "desc", "params": [
      {"id", "label", "type": "select"|"number"|"text",
       "options": [...], "default": ...}, ...]}
  build(params: dict) -> bytes   # flux ESC/POS complet (INIT ... FEED_CUT)
"""
import pkgutil, importlib, logging

log = logging.getLogger("plugins")

def charger_plugins() -> dict:
    plugins = {}
    for m in pkgutil.iter_modules(__path__):
        if m.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module(f"{__name__}.{m.name}")
            meta = getattr(mod, "PLUGIN", None)
            if meta and callable(getattr(mod, "build", None)):
                plugins[meta["id"]] = {"meta": meta, "build": mod.build}
                log.info("Plugin chargé : %s", meta["id"])
        except Exception as exc:   # un plugin cassé ne tue pas le serveur
            log.error("Plugin %s ignoré : %s", m.name, exc)
    return plugins
