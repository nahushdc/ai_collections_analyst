"""
Tests for backend/query/executor.py

Coverage areas:
- execute_pandas_code: successful execution, missing 'result' variable, non-DataFrame result,
  Series-to-DataFrame conversion, markdown fence stripping, tab normalization
- detect_chart_type: single-value, table_only, horizontal_bar (>20 rows), line (temporal),
  pie (2-6 rows, 1 amount col, no rate col), bar (mixed cols)
- sanitize_for_json: numpy int/float types, NaN → None, pd.Timestamp → ISO string, pd.NaT → None
"""
import numpy as np
import pandas as pd
import pytest

from backend.query.executor import detect_chart_type, execute_pandas_code, sanitize_for_json


# ---------------------------------------------------------------------------
# execute_pandas_code
# ---------------------------------------------------------------------------

class TestExecutePandasCode:
    def _df(self):
        return pd.DataFrame({"A": [1, 2, 3], "B": [4.0, 5.0, 6.0]})

    def test_basic_code_returns_dataframe(self):
        code = "result = df[df['A'] > 1]"
        out = execute_pandas_code(code, self._df())
        assert isinstance(out, pd.DataFrame)
        assert len(out) == 2

    def test_code_strips_markdown_backticks(self):
        code = "```python\nresult = df.head(1)\n```"
        out = execute_pandas_code(code, self._df())
        assert len(out) == 1

    def test_code_strips_backticks_no_language_tag(self):
        code = "```\nresult = df\n```"
        out = execute_pandas_code(code, self._df())
        assert len(out) == 3

    def test_tab_normalized_to_spaces(self):
        # Tabs inside an indented block (e.g. a for loop) should be converted
        # to 4 spaces so exec() does not choke on mixed indentation.
        code = "result = df.copy()\nfor col in ['A']:\n\tresult[col] = result[col] * 2"
        out = execute_pandas_code(code, self._df())
        assert list(out["A"]) == [2, 4, 6]

    def test_raises_when_result_not_defined(self):
        with pytest.raises(ValueError, match="did not produce a 'result'"):
            execute_pandas_code("x = 1", self._df())

    def test_raises_when_result_is_not_dataframe_or_series(self):
        with pytest.raises(ValueError, match="not a DataFrame"):
            execute_pandas_code("result = 42", self._df())

    def test_series_result_converted_to_dataframe(self):
        code = "result = df['A']"
        out = execute_pandas_code(code, self._df())
        assert isinstance(out, pd.DataFrame)

    def test_original_df_not_mutated(self):
        original_df = self._df()
        original_cols = list(original_df.columns)
        execute_pandas_code("result = df\ndf['NEW'] = 1", original_df)
        assert list(original_df.columns) == original_cols

    def test_groupby_aggregation(self):
        df = pd.DataFrame({"Region": ["North", "South", "North"], "POS": [100, 200, 150]})
        code = "result = df.groupby('Region')['POS'].sum().reset_index()"
        out = execute_pandas_code(code, df)
        assert "Region" in out.columns
        assert out[out["Region"] == "North"]["POS"].values[0] == 250


# ---------------------------------------------------------------------------
# detect_chart_type
# ---------------------------------------------------------------------------

class TestDetectChartType:
    def _make_df(self, n_rows: int, cols: dict) -> pd.DataFrame:
        data = {k: v * (n_rows // len(v) + 1) for k, v in cols.items()}
        return pd.DataFrame({k: v[:n_rows] for k, v in data.items()})

    def test_single_value_for_one_row_one_numeric(self):
        df = pd.DataFrame({"Metric": ["Total"], "Value": [42.0]})
        result = detect_chart_type(df, "Total AUM?")
        assert result["chart_type"] == "single_value"

    def test_single_value_for_one_row_two_numerics(self):
        df = pd.DataFrame({"Metric": ["Total"], "AUM": [1000.0], "Rate": [12.5]})
        result = detect_chart_type(df, "Summary")
        assert result["chart_type"] == "single_value"

    def test_table_only_for_one_row_many_numerics(self):
        df = pd.DataFrame(
            {"Metric": ["Total"], "A": [1.0], "B": [2.0], "C": [3.0], "D": [4.0]}
        )
        result = detect_chart_type(df, "Summary")
        assert result["chart_type"] == "table_only"

    def test_horizontal_bar_for_more_than_20_rows(self):
        cats = [f"Cat{i}" for i in range(25)]
        df = pd.DataFrame(
            {
                "Category": cats,
                "Conversion Rate": [float(i) for i in range(25)],
            }
        )
        result = detect_chart_type(df, "All categories")
        assert result["chart_type"] == "horizontal_bar"

    def test_table_only_for_many_rows_no_numeric_cols(self):
        # >20 rows but no numeric columns at all → table_only
        cats = [f"Cat{i}" for i in range(25)]
        df = pd.DataFrame({"Category": cats, "Label": cats})
        result = detect_chart_type(df, "Labels")
        assert result["chart_type"] == "table_only"

    def test_line_chart_for_temporal_category(self):
        df = pd.DataFrame(
            {
                "Month": ["Jan", "Feb", "Mar"],
                "Conversion Rate": [10.0, 12.0, 11.5],
            }
        )
        result = detect_chart_type(df, "Trend over months")
        assert result["chart_type"] == "line"

    def test_line_chart_prefers_rate_cols(self):
        df = pd.DataFrame(
            {
                "Date": ["2024-01", "2024-02", "2024-03"],
                "Conversion Rate": [10.0, 12.0, 11.5],
                "Amount": [1000.0, 1200.0, 1100.0],
            }
        )
        result = detect_chart_type(df, "Monthly data")
        assert result["chart_type"] == "line"
        assert "Conversion Rate" in result["y_keys"]

    def test_pie_chart_for_2_to_6_rows_single_amount_col(self):
        df = pd.DataFrame(
            {"Region": ["North", "South", "East"], "Count": [100.0, 200.0, 150.0]}
        )
        result = detect_chart_type(df, "Region distribution")
        assert result["chart_type"] == "pie"

    def test_bar_chart_default_for_moderate_rows_with_rate_cols(self):
        df = pd.DataFrame(
            {
                "Agent": [f"A{i}" for i in range(10)],
                "Conversion Rate": [float(i) for i in range(10)],
                "Call Count": [float(i * 5) for i in range(10)],
            }
        )
        result = detect_chart_type(df, "Agent performance")
        assert result["chart_type"] == "bar"
        assert "Conversion Rate" in result["y_keys"]

    def test_grand_total_row_excluded_from_row_count(self):
        """A Grand Total row should not count towards num_rows for chart type logic."""
        df = pd.DataFrame(
            {
                "Region": ["North", "South", "Grand Total"],
                "Count": [100.0, 200.0, 300.0],
            }
        )
        # Without Grand Total we have 2 rows → might be pie candidate
        result = detect_chart_type(df, "Region count")
        # The Grand Total row is excluded from display_df (2 real rows + 0 grand)
        # 2 rows, 1 amount col → pie
        assert result["chart_type"] == "pie"

    def test_title_set_to_question(self):
        df = pd.DataFrame({"Region": ["North"], "Rate": [5.0]})
        result = detect_chart_type(df, "My question?")
        assert result["title"] == "My question?"

    def test_x_key_is_first_column(self):
        df = pd.DataFrame(
            {"Agent": ["Alice", "Bob"], "Conversion Rate": [10.0, 12.0]}
        )
        result = detect_chart_type(df, "Q")
        assert result["x_key"] == "Agent"


# ---------------------------------------------------------------------------
# sanitize_for_json
# ---------------------------------------------------------------------------

class TestSanitizeForJson:
    def test_numpy_int_converted_to_python_int(self):
        data = [{"val": np.int64(42)}]
        result = sanitize_for_json(data)
        assert isinstance(result[0]["val"], int)
        assert result[0]["val"] == 42

    def test_numpy_float_converted_to_python_float(self):
        data = [{"val": np.float64(3.14)}]
        result = sanitize_for_json(data)
        assert isinstance(result[0]["val"], float)
        assert result[0]["val"] == pytest.approx(3.14)

    def test_numpy_nan_converted_to_none(self):
        data = [{"val": np.float64("nan")}]
        result = sanitize_for_json(data)
        assert result[0]["val"] is None

    def test_python_float_nan_converted_to_none(self):
        data = [{"val": float("nan")}]
        result = sanitize_for_json(data)
        assert result[0]["val"] is None

    def test_pandas_timestamp_to_iso_string(self):
        ts = pd.Timestamp("2024-01-15")
        data = [{"date": ts}]
        result = sanitize_for_json(data)
        assert isinstance(result[0]["date"], str)
        assert "2024-01-15" in result[0]["date"]

    def test_nat_converted_to_none(self):
        data = [{"date": pd.NaT}]
        result = sanitize_for_json(data)
        assert result[0]["date"] is None

    def test_regular_python_types_unchanged(self):
        data = [{"a": "hello", "b": 42, "c": 3.14, "d": True}]
        result = sanitize_for_json(data)
        assert result[0] == {"a": "hello", "b": 42, "c": 3.14, "d": True}

    def test_empty_list_returns_empty_list(self):
        assert sanitize_for_json([]) == []

    def test_multiple_rows(self):
        data = [
            {"v": np.int32(1)},
            {"v": np.float32(2.5)},
            {"v": None},
        ]
        result = sanitize_for_json(data)
        assert isinstance(result[0]["v"], int)
        assert isinstance(result[1]["v"], float)
        assert result[2]["v"] is None
