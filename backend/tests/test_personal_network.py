import json
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from pydantic import SecretStr

from api.main import app
from api.routes.network import score_upload
from config.settings import settings

CSV = b"""Notes:

First Name,Last Name,URL,Position,Company
Sample,Engineer,https://linkedin.com/in/example-a,Engineer,Robotics
Sample,Reader,https://linkedin.com/in/example-b,,
"""
GOALS = {"target_roles": ["Robotics Engineer"]}


def test_local_ranking_with_enrichment():
    rows = score_upload(CSV, GOALS, None)
    assert rows[0]["goal_alignment"] > 0
    assert rows[1]["action_bucket"] == "INSUFFICIENT_DATA"
    enrichment = (
        "person_key,relationship_strength,last_meaningful_interaction_at\n"
        f"{rows[0]['person_key']},5,2020-01-01\n"
    ).encode()
    enriched = score_upload(CSV, GOALS, enrichment)
    assert enriched[0]["action_bucket"] == "REENGAGE"
    assert enriched[0]["reason"]


def test_single_owner_gate(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", uuid4())
    monkeypatch.setattr(settings, "OWNER_API_TOKEN", SecretStr("test-only"))
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", "test-signature")
    with TestClient(app) as client:
        path = "/api/network/recommendations"
        assert client.get(path).status_code == 401
        assert (
            client.get(path, headers={"Authorization": "Bearer wrong"}).status_code
            == 401
        )
        other = jwt.encode(
            {"sub": str(uuid4()), "aud": "authenticated"}, "test-signature"
        )
        assert (
            client.get(path, headers={"Authorization": f"Bearer {other}"}).status_code
            == 403
        )
        monkeypatch.setattr(settings, "OWNER_USER_ID", None)
        assert (
            client.get(path, headers={"Authorization": "Bearer test-only"}).status_code
            == 503
        )


@pytest.mark.skipif(
    not os.environ.get("CAREEROS_TEST_DATABASE"),
    reason="Requires an explicitly configured disposable owner database",
)
def test_import_review_feedback_and_retry():
    headers = {"Authorization": "Bearer " + settings.OWNER_API_TOKEN.get_secret_value()}
    with TestClient(app, headers=headers) as client:

        def upload(csv):
            return client.post(
                "/api/network/import",
                files={"connections": ("export.csv", csv)},
                data={"goals": json.dumps(GOALS)},
            )

        assert upload(b"bad header").status_code == 422
        assert upload(CSV).json() == {"rows": 2, "contacts_scored": 2}
        first = client.get("/api/network/recommendations").json()["recommendations"]
        contact = first[0]["contact_id"]
        assert client.get(f"/api/contacts/{contact}").json()["id"] == contact
        assert (
            client.put(
                f"/api/contacts/{contact}", json={"status": "contacted"}
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/network/recommendations/{contact}/feedback",
                json={"action": "engaged"},
            ).status_code
            == 201
        )
        assert upload(CSV).status_code == 200
        second = client.get("/api/network/recommendations").json()["recommendations"]
        assert [r["contact_id"] for r in second] == [r["contact_id"] for r in first]
        assert client.get(f"/api/contacts/{contact}").json()["status"] == "contacted"
        assert (
            client.get("/api/network/feedback").json()["feedback"][0]["metadata"][
                "contact_id"
            ]
            == contact
        )
        sparse = client.get(
            "/api/network/recommendations", params={"bucket": "INSUFFICIENT_DATA"}
        ).json()
        assert len(sparse["recommendations"]) == 1
