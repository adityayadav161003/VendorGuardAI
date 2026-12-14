from tests.conftest import anon_client


def test_database_readiness():
    response = anon_client().get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "sqlite"}
