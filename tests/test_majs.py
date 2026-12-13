import majs


def _faux_get(reponses):
    def get(url):
        for k, v in reponses.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v
        raise AssertionError(url)
    return get


def test_maj_disponible(monkeypatch):
    monkeypatch.setattr(majs, "VERSION", "aaaaaaa1111")
    monkeypatch.setattr(majs, "_get", _faux_get({
        "/runs": {"workflow_runs": [{"head_sha": "bbbbbbb2222", "updated_at": "2026-12-14T10:00:00Z"}]},
        "/compare/": {"ahead_by": 3, "status": "ahead", "commits": [
            {"commit": {"message": "Comptes utilisateurs\n\ndétails"}},
            {"commit": {"message": "Merge pull request #9"}},
            {"commit": {"message": "Cache des vignettes"}}]}}))
    e = majs.verifier(forcer=True)
    assert e["disponible"] and e["nombre"] == 2
    assert e["nouveautes"] == ["Cache des vignettes", "Comptes utilisateurs"]


def test_a_jour_et_hors_ligne(monkeypatch):
    monkeypatch.setattr(majs, "VERSION", "bbbbbbb2222")
    monkeypatch.setattr(majs, "_get", _faux_get({
        "/runs": {"workflow_runs": [{"head_sha": "bbbbbbb2222"}]}}))
    assert majs.verifier(forcer=True)["disponible"] is False
    monkeypatch.setattr(majs, "_get", _faux_get({"/runs": OSError("hors ligne")}))
    e = majs.verifier(forcer=True)
    assert e["erreur"] and e["disponible"] is False


def test_version_dev(monkeypatch):
    monkeypatch.setattr(majs, "VERSION", "")
    assert "développement" in majs.verifier(forcer=True)["erreur"]
    from app import app
    assert app.test_client().get("/api/majs").json["version"] == "dev"
