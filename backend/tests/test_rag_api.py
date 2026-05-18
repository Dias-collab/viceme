from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_rag_retrieve_endpoint_uses_backend_store():
    response = client.post("/rag/retrieve", json={"query": "specific measurable SMART goal", "top_k": 2})

    assert response.status_code == 200
    payload = response.json()
    assert payload["results"]
    assert {"text", "source", "score"}.issubset(payload["results"][0])


def test_rag_retrieve_endpoint_rejects_empty_query():
    response = client.post("/rag/retrieve", json={"query": "", "top_k": 2})

    assert response.status_code == 422
