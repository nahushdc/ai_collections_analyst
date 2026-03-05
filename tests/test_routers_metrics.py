"""
Tests for backend/routers/metrics.py and backend/routers/query.py

All tests use FastAPI's TestClient with the data loader monkey-patched so no
real CSV file or OpenAI API key is needed.

Coverage areas:
- GET /api/metrics: correct field computation, fallback when columns absent
- GET /api/regions: grouping, conversion rate, sorts by case_percentage desc
- GET /api/buckets: DPD bucket ordering, unknown buckets appended at end
- POST /api/query: LLM error path, CANNOT_ANSWER path, execution error path, success path
- POST /api/query/preview: success path delegates to parse_query
- POST /api/query/confirm: success and execution-error paths
- POST /api/query/modify-logic: success path
"""
import json
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.main import app


# ---------------------------------------------------------------------------
# Shared fixture: override get_dataframe dependency
# ---------------------------------------------------------------------------

@pytest.fixture
def client_with_df(minimal_df):
    """Return a TestClient whose get_dataframe() returns minimal_df."""
    with patch("backend.routers.metrics.get_dataframe", return_value=minimal_df), \
         patch("backend.routers.query.get_dataframe", return_value=minimal_df):
        with TestClient(app) as client:
            yield client


# minimal_df is defined in conftest.py (5 rows, core columns present)


# ---------------------------------------------------------------------------
# GET /api/metrics
# ---------------------------------------------------------------------------

class TestGetMetrics:
    def test_returns_200(self, client_with_df):
        resp = client_with_df.get("/api/metrics")
        assert resp.status_code == 200

    def test_total_cases(self, client_with_df):
        data = client_with_df.get("/api/metrics").json()
        assert data["total_cases"] == 5

    def test_collection_rate_computed_correctly(self, client_with_df):
        data = client_with_df.get("/api/metrics").json()
        # total_collection = 1500+0+5000+600+0 = 7100
        # total_aum = 15000+8000+25000+3000+12000 = 63000
        # rate = 7100/63000*100 ≈ 11.27
        assert data["collection_rate"] == pytest.approx(7100 / 63000 * 100, rel=1e-2)

    def test_active_states_counts_unique_states(self, client_with_df):
        data = client_with_df.get("/api/metrics").json()
        # minimal_df has 5 unique states
        assert data["active_states"] == 5

    def test_avg_attempts_computed(self, client_with_df):
        data = client_with_df.get("/api/metrics").json()
        # Call Sent count: [3,1,5,2,0] → mean = 2.2
        assert data["avg_attempts"] == pytest.approx(2.2)

    def test_avg_connects_computed(self, client_with_df):
        data = client_with_df.get("/api/metrics").json()
        # Call Delivered count: [2,0,4,1,0] → mean = 1.4
        assert data["avg_connects"] == pytest.approx(1.4)

    def test_active_states_fallback_to_region_count(self):
        df = pd.DataFrame(
            {
                "Region": ["North", "North", "South"],
                "POS": [5000.0, 5000.0, 8000.0],
                "Collected Amount": [500.0, 0.0, 800.0],
            }
        )
        with patch("backend.routers.metrics.get_dataframe", return_value=df):
            with TestClient(app) as client:
                data = client.get("/api/metrics").json()
        assert data["active_states"] == 2

    def test_no_call_columns_returns_zero_for_attempts(self):
        df = pd.DataFrame(
            {
                "State": ["Maharashtra"],
                "POS": [5000.0],
                "Collected Amount": [500.0],
            }
        )
        with patch("backend.routers.metrics.get_dataframe", return_value=df):
            with TestClient(app) as client:
                data = client.get("/api/metrics").json()
        assert data["avg_attempts"] == 0.0
        assert data["avg_connects"] == 0.0


# ---------------------------------------------------------------------------
# GET /api/regions
# ---------------------------------------------------------------------------

class TestGetRegions:
    def test_returns_200(self, client_with_df):
        resp = client_with_df.get("/api/regions")
        assert resp.status_code == 200

    def test_regions_present(self, client_with_df):
        data = client_with_df.get("/api/regions").json()
        names = {r["name"] for r in data["regions"]}
        # minimal_df has West, North, South, East
        assert names == {"WEST", "NORTH", "SOUTH", "EAST"}

    def test_regions_sorted_by_case_percentage_descending(self, client_with_df):
        data = client_with_df.get("/api/regions").json()
        percentages = [r["case_percentage"] for r in data["regions"]]
        assert percentages == sorted(percentages, reverse=True)

    def test_conversion_rate_is_collection_over_aum(self, client_with_df):
        data = client_with_df.get("/api/regions").json()
        west = next(r for r in data["regions"] if r["name"] == "WEST")
        # minimal_df West rows: Maharashtra(15000, 1500) + Gujarat(12000, 0)
        expected_rate = 1500 / 27000 * 100
        assert west["conversion_rate"] == pytest.approx(expected_rate, rel=1e-2)

    def test_no_region_column_returns_empty_list(self):
        df = pd.DataFrame({"POS": [5000.0], "Collected Amount": [500.0]})
        with patch("backend.routers.metrics.get_dataframe", return_value=df):
            with TestClient(app) as client:
                data = client.get("/api/regions").json()
        assert data["regions"] == []

    def test_zero_aum_region_has_zero_conversion_rate(self):
        df = pd.DataFrame(
            {
                "Region": ["Mystery"],
                "POS": [0.0],
                "Collected Amount": [0.0],
            }
        )
        with patch("backend.routers.metrics.get_dataframe", return_value=df):
            with TestClient(app) as client:
                data = client.get("/api/regions").json()
        assert data["regions"][0]["conversion_rate"] == 0.0


# ---------------------------------------------------------------------------
# GET /api/buckets
# ---------------------------------------------------------------------------

class TestGetBuckets:
    def test_returns_200(self, client_with_df):
        resp = client_with_df.get("/api/buckets")
        assert resp.status_code == 200

    def test_standard_bucket_order_preserved(self, client_with_df):
        data = client_with_df.get("/api/buckets").json()
        names = [b["name"] for b in data["buckets"]]
        # minimal_df has 0-30, 30-60, 60-90, 90+
        standard_order = ["Pre-due", "0-30", "30-60", "60-90", "90+"]
        # Only buckets present should appear, in standard order
        present_standard = [n for n in standard_order if n in names]
        in_data_order = [n for n in names if n in standard_order]
        assert present_standard == in_data_order

    def test_total_cases_matches_df_length(self, client_with_df):
        data = client_with_df.get("/api/buckets").json()
        assert data["total_cases"] == 5

    def test_case_percentages_sum_to_100(self, client_with_df):
        data = client_with_df.get("/api/buckets").json()
        total = sum(b["case_percentage"] for b in data["buckets"])
        assert total == pytest.approx(100.0, abs=0.2)

    def test_no_dpd_bucket_column_returns_empty_buckets(self):
        df = pd.DataFrame({"POS": [5000.0], "Collected Amount": [500.0]})
        with patch("backend.routers.metrics.get_dataframe", return_value=df):
            with TestClient(app) as client:
                data = client.get("/api/buckets").json()
        assert data["buckets"] == []


# ---------------------------------------------------------------------------
# POST /api/query
# ---------------------------------------------------------------------------

class TestPostQuery:
    def test_llm_error_returns_failure_response(self, client_with_df):
        with patch("backend.routers.query.query_llm", side_effect=Exception("API down")):
            resp = client_with_df.post("/api/query", json={"question": "Total cases?"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False
        assert "LLM error" in data["error"]

    def test_cannot_answer_marker_returns_failure(self, client_with_df):
        with patch(
            "backend.routers.query.query_llm",
            return_value="# CANNOT_ANSWER: This question is out of scope",
        ):
            resp = client_with_df.post("/api/query", json={"question": "What is the weather?"})
        data = resp.json()
        assert data["success"] is False
        assert "out of scope" in data["error"]

    def test_execution_error_returns_failure(self, client_with_df):
        with patch("backend.routers.query.query_llm", return_value="result = 1 / 0"):
            resp = client_with_df.post("/api/query", json={"question": "Divide by zero?"})
        data = resp.json()
        assert data["success"] is False
        assert "Execution error" in data["error"]

    def test_successful_query_returns_data(self, client_with_df):
        good_code = "result = df[['POS', 'Collected Amount']].sum().to_frame().T"
        with patch("backend.routers.query.query_llm", return_value=good_code):
            resp = client_with_df.post("/api/query", json={"question": "Total POS?"})
        data = resp.json()
        assert data["success"] is True
        assert data["row_count"] >= 1
        assert "POS" in data["columns"]

    def test_question_echoed_in_response(self, client_with_df):
        with patch("backend.routers.query.query_llm", side_effect=Exception("fail")):
            resp = client_with_df.post("/api/query", json={"question": "echo this"})
        assert resp.json()["question"] == "echo this"


# ---------------------------------------------------------------------------
# POST /api/query/preview
# ---------------------------------------------------------------------------

class TestPostQueryPreview:
    def test_preview_returns_structure_from_llm(self, client_with_df):
        payload = {
            "grouping_column": "Region",
            "output_columns": [{"name": "Cases", "logic": "count", "type": "metric"}],
            "row_labels": ["Grand Total"],
            "filters": [],
            "sort_by": "Cases",
            "sort_ascending": False,
        }
        with patch("backend.routers.query.parse_query", return_value=payload):
            resp = client_with_df.post(
                "/api/query/preview", json={"question": "Cases by region"}
            )
        data = resp.json()
        assert data["grouping_column"] == "Region"
        assert data["output_columns"][0]["name"] == "Cases"

    def test_preview_defaults_for_missing_fields(self, client_with_df):
        # Minimal payload from LLM
        with patch("backend.routers.query.parse_query", return_value={}):
            resp = client_with_df.post(
                "/api/query/preview", json={"question": "Something"}
            )
        data = resp.json()
        assert data["grouping_column"] == ""
        assert data["output_columns"] == []


# ---------------------------------------------------------------------------
# POST /api/query/confirm
# ---------------------------------------------------------------------------

class TestPostQueryConfirm:
    def _confirm_payload(self):
        return {
            "question": "Cases by region",
            "confirmed_logic": [{"Column": "Cases", "Logic": "count"}],
            "preview_data": {"grouping_column": "Region"},
        }

    def test_successful_confirm_returns_data(self, client_with_df):
        good_code = {
            "python": "result = df.groupby('Region').size().reset_index(name='Cases')",
            "sql": "SELECT Region, COUNT(*) AS Cases FROM loans GROUP BY Region",
        }
        with patch("backend.routers.query.generate_code", return_value=good_code):
            resp = client_with_df.post(
                "/api/query/confirm", json=self._confirm_payload()
            )
        data = resp.json()
        assert data["success"] is True
        assert "Cases" in data["columns"]
        assert data["sql_code"] != ""

    def test_llm_error_returns_failure(self, client_with_df):
        with patch(
            "backend.routers.query.generate_code", side_effect=Exception("timeout")
        ):
            resp = client_with_df.post(
                "/api/query/confirm", json=self._confirm_payload()
            )
        data = resp.json()
        assert data["success"] is False
        assert "LLM error" in data["error"]

    def test_execution_error_returns_failure(self, client_with_df):
        bad_code = {"python": "result = bad_variable_name", "sql": ""}
        with patch("backend.routers.query.generate_code", return_value=bad_code):
            resp = client_with_df.post(
                "/api/query/confirm", json=self._confirm_payload()
            )
        data = resp.json()
        assert data["success"] is False
        assert "Execution error" in data["error"]


# ---------------------------------------------------------------------------
# POST /api/query/modify-logic
# ---------------------------------------------------------------------------

class TestPostModifyLogic:
    def test_returns_updated_logic(self, client_with_df):
        updated = [
            {"Column": "Cases", "Logic": "count"},
            {"Column": "IVR Cost", "Logic": "sum"},
        ]
        with patch("backend.routers.query.modify_logic", return_value=updated):
            resp = client_with_df.post(
                "/api/query/modify-logic",
                json={
                    "current_logic": [{"Column": "Cases", "Logic": "count"}],
                    "followup": "Add IVR Cost",
                },
            )
        data = resp.json()
        assert len(data["updated_logic"]) == 2
        assert data["updated_logic"][1]["Column"] == "IVR Cost"
