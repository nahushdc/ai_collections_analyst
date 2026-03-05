"""
Shared pytest fixtures for the ai_collections_analyst test suite.
"""
import pandas as pd
import pytest


@pytest.fixture
def minimal_df():
    """A small DataFrame with the core columns present after data loading."""
    return pd.DataFrame(
        {
            "Loan Number": ["LN001", "LN002", "LN003", "LN004", "LN005"],
            "State": ["Maharashtra", "Delhi", "Karnataka", "West Bengal", "Gujarat"],
            "Region": ["West", "North", "South", "East", "West"],
            "POS": [15000.0, 8000.0, 25000.0, 3000.0, 12000.0],
            "Collected Amount": [1500.0, 0.0, 5000.0, 600.0, 0.0],
            "Conversion Rate": [10.0, 0.0, 20.0, 20.0, 0.0],
            "DPD": [10, 45, 95, 5, 75],
            "DPD Bucket": ["0-30", "30-60", "90+", "0-30", "60-90"],
            "POS Band": ["10K-20K", "5K-10K", ">20K", "<5K", "10K-20K"],
            "Status": ["COLLECTED", "PENDING", "COLLECTED", "COLLECTED", "PENDING"],
            "Call Sent count": [3.0, 1.0, 5.0, 2.0, 0.0],
            "Call Delivered count": [2.0, 0.0, 4.0, 1.0, 0.0],
            "Agent Name": ["Alice", "Bob", "Alice", "Charlie", "Bob"],
        }
    )


@pytest.fixture
def multi_region_df():
    """DataFrame with rows spread across multiple regions for aggregation tests."""
    rows = []
    regions = ["North", "South", "East", "West"]
    for i, region in enumerate(regions):
        for j in range(5):
            rows.append(
                {
                    "Region": region,
                    "POS": 10000.0 * (i + 1),
                    "Collected Amount": 1000.0 * (j + 1),
                    "DPD Bucket": "0-30",
                }
            )
    return pd.DataFrame(rows)
