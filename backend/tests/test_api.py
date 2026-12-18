"""API smoke tests (skipped when data/ is not present)."""
import pytest
from fastapi.testclient import TestClient

from app.db import DATA_DIR

pytestmark = pytest.mark.skipif(not (DATA_DIR / "tables").exists(), reason="data pack not present")


@pytest.fixture(scope="module")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_summary_and_chase_agree(client):
    s = client.get("/api/summary").json()
    chase = client.get("/api/chase?limit=500").json()
    assert 0 < s["kpi"]["score"] < 1
    # Nothing on the chase list can bring back more than is at risk.
    assert max(c["value_unlocked"] or 0 for c in chase) <= s["kpi"]["value_at_risk"] + 1


def test_whatif_part_arrival_never_lowers_score(client):
    r = client.post("/api/whatif", json={"overrides": [
        {"type": "po_line_arrives", "po_line_id": "PO-4785-1", "date": "2026-12-16"}]}).json()
    assert r["after"]["expected_value"] >= r["before"]["expected_value"]


def test_bad_inputs_are_rejected(client):
    assert client.get("/api/summary?month=2030-01").status_code == 400
    assert client.get("/api/summary?as_of=2026-09-01").status_code == 400
    assert client.get("/api/line/NOPE").status_code == 404


def test_every_chase_action_has_a_gain(client):
    # Every row is re-simulated, so none shows "–" and none is wrongly tagged "also needs other parts".
    for month in ["2026-12", "2027-01"]:
        chase = client.get(f"/api/chase?month={month}&limit=500").json()
        assert chase and all(c["value_unlocked"] is not None and c["score_gain_pts"] is not None for c in chase)
        gains = [c["value_unlocked"] for c in chase]
        assert gains == sorted(gains, reverse=True)   # ranked by value brought back


def test_line_counts_split_cleanly(client):
    k = client.get("/api/summary").json()["kpi"]
    assert k["lines_built"] + k["lines_on_track"] + k["lines_at_risk"] + k["lines_unlikely"] == k["lines"]
