import pytest


@pytest.fixture
def client(monkeypatch, tmp_path):
    import comptes, app as A
    monkeypatch.setenv("PAPILLOTE_AUTH", "1")
    monkeypatch.setattr(comptes, "DB_PATH", tmp_path / "comptes.db")
    monkeypatch.setattr(comptes, "_CONN", None)
    return A.app.test_client()


def _post(c, url, json=None, **kw):
    return c.post(url, json=json, headers={"Sec-Fetch-Site": "same-origin", **kw.pop("headers", {})}, **kw)


def test_premier_compte_puis_connexion(client):
    c = client
    r = c.get("/")
    assert r.status_code == 302 and r.headers["Location"].startswith("/connexion")
    assert c.get("/api/recettes").status_code == 401
    assert b"Cr\xc3\xa9er le compte" in c.get("/connexion").data
    assert _post(c, "/api/premier-compte", {"nom": "clement", "mdp": "court"}).status_code == 400
    r = _post(c, "/api/premier-compte", {"nom": "clement", "mdp": "une-phrase-longue"})
    assert r.json["user"]["admin"] is True
    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert c.get("/api/recettes").status_code == 200
    # Personne d'autre ne peut plus « créer le premier compte »
    assert _post(c, "/api/premier-compte", {"nom": "pirate", "mdp": "12345678"}).status_code == 400
    _post(c, "/api/deconnexion")
    assert c.get("/api/recettes").status_code == 401
    r = _post(c, "/api/connexion", {"nom": "CLEMENT", "mdp": "une-phrase-longue", "suite": "//evil.test"})
    assert r.json["ok"] and r.json["suite"] == "/"


def test_cookie_secure_derriere_proxy_https(client):
    r = _post(client, "/api/premier-compte", {"nom": "a", "mdp": "x" * 10},
              headers={"X-Forwarded-Proto": "https"})
    assert r.status_code == 400                                  # nom trop court
    r = _post(client, "/api/premier-compte", {"nom": "admin", "mdp": "x" * 10},
              headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in r.headers["Set-Cookie"]


def test_anti_brute_force(client):
    _post(client, "/api/premier-compte", {"nom": "admin", "mdp": "bon-mot-de-passe"})
    _post(client, "/api/deconnexion")
    for _ in range(5):
        assert _post(client, "/api/connexion", {"nom": "admin", "mdp": "faux"}).status_code == 401
    r = _post(client, "/api/connexion", {"nom": "admin", "mdp": "bon-mot-de-passe"})
    assert r.status_code == 401 and "Trop d'essais" in r.json["error"]


def test_csrf_et_roles(client):
    c = client
    _post(c, "/api/premier-compte", {"nom": "admin", "mdp": "bon-mot-de-passe"})
    # Requête d'écriture venue d'un autre site : refusée
    r = c.post("/api/recettes", json={"titre": "x"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    r = c.post("/api/recettes", json={"titre": "x"}, headers={"Origin": "https://evil.test"})
    assert r.status_code == 403
    # Compte simple : pas d'accès aux réglages ni aux comptes
    uid = _post(c, "/api/comptes", {"nom": "invite", "mdp": "mot-de-passe-2"}).json["compte"]["id"]
    assert _post(c, "/api/comptes", {"nom": "invite", "mdp": "mot-de-passe-2"}).status_code == 400
    _post(c, "/api/deconnexion")
    _post(c, "/api/connexion", {"nom": "invite", "mdp": "mot-de-passe-2"})
    assert c.get("/api/reglages").status_code == 200
    assert _post(c, "/api/reglages", {"meteo_ville": "Lyon"}).status_code == 403
    assert c.get("/api/comptes").status_code == 403
    # Plus de jetons ni de routes Home Assistant
    assert c.post("/api/moi/jetons", json={}, headers={"Sec-Fetch-Site": "same-origin"}).status_code in (404, 405)
    _post(c, "/api/deconnexion")
    sans = c.__class__(c.application)
    assert sans.get("/api/recettes", headers={"Authorization": "Bearer pap_x"}).status_code == 401
    _post(c, "/api/connexion", {"nom": "admin", "mdp": "bon-mot-de-passe"})
    assert _post(c, "/ticket/wifi", {}).status_code == 404
    # Le dernier administrateur ne peut pas disparaître
    import comptes
    with pytest.raises(comptes.ErreurCompte):
        comptes.supprimer(1)
    comptes.supprimer(uid)
    assert len(comptes.liste()) == 1


def test_changement_mdp_deconnecte_partout(client):
    import comptes
    u = comptes.creer_premier_admin("admin", "ancien-mdp-123")
    t1 = comptes.ouvrir_session(u["id"]); t2 = comptes.ouvrir_session(u["id"])
    assert comptes.session(t1) and comptes.session(t2)
    comptes.changer_mdp(u["id"], "ancien-mdp-123", "nouveau-mdp-456")
    assert comptes.session(t1) is None and comptes.session(t2) is None
    with pytest.raises(comptes.ErreurCompte):
        comptes.changer_mdp(u["id"], "mauvais", "nouveau-mdp-789")


def test_premier_compte_seulement_en_local(client):
    h = {"CF-Connecting-IP": "8.8.8.8"}               # visiteur via Cloudflare Tunnel
    assert b"r\xc3\xa9seau local" in client.get("/connexion", headers=h).data
    r = _post(client, "/api/premier-compte", {"nom": "pirate", "mdp": "12345678"}, headers=h)
    assert r.status_code == 403
    r = _post(client, "/api/premier-compte", {"nom": "admin", "mdp": "12345678"},
              headers={"X-Forwarded-For": "192.168.1.20"})
    assert r.json["ok"]


def test_sante_publique(client):
    assert client.get("/api/sante").json == {"ok": True}
