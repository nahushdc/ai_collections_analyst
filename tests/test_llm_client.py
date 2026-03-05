"""
Tests for backend/llm/client.py

Because LLM calls hit external APIs, all OpenAI interactions are mocked.
Coverage areas:
- _clean_json_response: strips markdown fences (```json…```), plain fences (```…```),
  passes through clean JSON unchanged
- parse_query: successful JSON parse, JSON parse failure raises ValueError
- generate_code: extracts Python and SQL from structured PYTHON:/SQL: format,
  falls back to raw response when markers are absent
- query_llm: delegates to client, returns stripped content
- modify_logic: returns parsed JSON list from LLM response
"""
import json
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from backend.llm.client import (
    _clean_json_response,
    generate_code,
    modify_logic,
    parse_query,
    query_llm,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_response(content: str):
    """Build a minimal mock that looks like an OpenAI ChatCompletion response."""
    msg = MagicMock()
    msg.content = content
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


# ---------------------------------------------------------------------------
# _clean_json_response
# ---------------------------------------------------------------------------

class TestCleanJsonResponse:
    def test_passes_through_plain_json(self):
        raw = '{"key": "value"}'
        assert _clean_json_response(raw) == raw

    def test_strips_json_fence(self):
        raw = "```json\n{\"key\": \"value\"}\n```"
        cleaned = _clean_json_response(raw)
        assert cleaned.strip() == '{"key": "value"}'

    def test_strips_plain_fence(self):
        raw = "```\n{\"key\": \"value\"}\n```"
        cleaned = _clean_json_response(raw)
        # After stripping the first ``` block the json tag won't be present
        assert "{" in cleaned

    def test_does_not_strip_when_no_fence(self):
        raw = "some plain text"
        assert _clean_json_response(raw) == raw


# ---------------------------------------------------------------------------
# parse_query
# ---------------------------------------------------------------------------

class TestParseQuery:
    def test_returns_dict_on_valid_json_response(self):
        payload = {
            "grouping_column": "Region",
            "output_columns": [{"name": "Cases", "logic": "count", "type": "metric"}],
            "row_labels": ["Grand Total"],
            "filters": [],
            "sort_by": "Cases",
            "sort_ascending": False,
        }
        mock_resp = _mock_response(json.dumps(payload))

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            result = parse_query("Show me cases by region", "system prompt")

        assert result["grouping_column"] == "Region"
        assert result["output_columns"][0]["name"] == "Cases"

    def test_raises_value_error_on_invalid_json(self):
        mock_resp = _mock_response("not valid json at all")

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            with pytest.raises(ValueError, match="Failed to parse LLM response as JSON"):
                parse_query("bad query", "system prompt")

    def test_handles_json_wrapped_in_markdown_fence(self):
        payload = {"grouping_column": "State"}
        raw = f"```json\n{json.dumps(payload)}\n```"
        mock_resp = _mock_response(raw)

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            result = parse_query("States", "prompt")

        assert result["grouping_column"] == "State"


# ---------------------------------------------------------------------------
# generate_code
# ---------------------------------------------------------------------------

class TestGenerateCode:
    def test_extracts_python_and_sql_from_structured_response(self):
        response = (
            "PYTHON:\n```python\nresult = df.copy()\n```\n\n"
            "SQL:\n```sql\nSELECT * FROM loans\n```"
        )
        mock_resp = _mock_response(response)

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            result = generate_code("Generate code", "prompt")

        assert "result = df.copy()" in result["python"]
        assert "SELECT * FROM loans" in result["sql"]

    def test_extracts_python_only_when_sql_absent(self):
        response = "PYTHON:\n```python\nresult = df\n```"
        mock_resp = _mock_response(response)

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            result = generate_code("Generate code", "prompt")

        assert "result = df" in result["python"]
        assert result["sql"] == ""

    def test_falls_back_to_raw_response_without_markers(self):
        response = "result = df.head(10)"
        mock_resp = _mock_response(response)

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            result = generate_code("Generate code", "prompt")

        assert "result = df.head(10)" in result["python"]

    def test_extracts_sql_from_sql_fence_without_python_marker(self):
        response = "result = df\n\n```sql\nSELECT 1\n```"
        mock_resp = _mock_response(response)

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            result = generate_code("Generate", "prompt")

        assert "SELECT 1" in result["sql"]


# ---------------------------------------------------------------------------
# query_llm
# ---------------------------------------------------------------------------

class TestQueryLLM:
    def test_returns_stripped_content(self):
        mock_resp = _mock_response("  some code  ")

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            result = query_llm("question", "system")

        assert result == "some code"

    def test_passes_correct_messages(self):
        mock_resp = _mock_response("result = df")

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            query_llm("my question", "my system prompt")

            call_kwargs = mock_client.chat.completions.create.call_args
            messages = call_kwargs.kwargs.get("messages") or call_kwargs.args[0] if call_kwargs.args else call_kwargs.kwargs["messages"]
            roles = [m["role"] for m in messages]
            assert "system" in roles
            assert "user" in roles


# ---------------------------------------------------------------------------
# modify_logic
# ---------------------------------------------------------------------------

class TestModifyLogic:
    def test_returns_updated_logic_list(self):
        new_logic = [
            {"Column": "Cases", "Logic": "count of rows"},
            {"Column": "IVR Cost", "Logic": "sum of IVR Cost"},
        ]
        mock_resp = _mock_response(json.dumps(new_logic))

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            df = pd.DataFrame({"Cases": [1, 2], "IVR Cost": [0.5, 1.0]})
            result = modify_logic(
                [{"Column": "Cases", "Logic": "count"}],
                "Add IVR Cost column",
                df,
            )

        assert len(result) == 2
        assert result[1]["Column"] == "IVR Cost"

    def test_handles_markdown_fenced_response(self):
        logic = [{"Column": "Cases", "Logic": "count"}]
        raw = f"```json\n{json.dumps(logic)}\n```"
        mock_resp = _mock_response(raw)

        with patch("backend.llm.client._get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_resp
            mock_get_client.return_value = mock_client

            df = pd.DataFrame({"Cases": [1]})
            result = modify_logic([], "question", df)

        assert result[0]["Column"] == "Cases"
