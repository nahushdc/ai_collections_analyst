"""
Tests for backend/data/loader.py

Focus areas:
- Column mapping / normalization (multiple source-column naming conventions)
- Derived column computation: Conversion Rate, POS Band, DPD Bucket, MOB Bucket
- State → Region mapping
- PTP flag derivation (IVR, WhatsApp, Call, Tara Call)
- Attempt / Contact flag derivation
- Overall PTP / Attempted / Contactable roll-ups
- Edge cases: missing columns, NaN values, zero denominators
"""
import pandas as pd
import pytest

from backend.data.loader import load_and_process_data


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_csv(tmp_path, content: str) -> str:
    """Write CSV text to a temp file and return its path."""
    p = tmp_path / "test_data.csv"
    p.write_text(content)
    return str(p)


def _base_csv(tmp_path, extra_cols: dict | None = None) -> pd.DataFrame:
    """
    Build a minimal valid CSV (4 rows) and run load_and_process_data on it.
    extra_cols: dict of {col_name: [val, val, val, val]} added to the CSV.
    """
    rows = {
        "Loan Number": ["L1", "L2", "L3", "L4"],
        "State": ["Maharashtra", "Delhi", "Karnataka", "West Bengal"],
        "POS": [10000, 5000, 20000, 3000],
        "Collected Amount": [1000, 0, 4000, 600],
        "Status": ["COLLECTED", "PENDING", "COLLECTED", "COLLECTED"],
        "DPD": [-5, 15, 65, 95],
        "Month on Book": [10, 20, 36, 72],
        "Call Sent count": [3, 1, 5, 2],
        "Call Delivered count": [2, 0, 4, 1],
    }
    if extra_cols:
        rows.update(extra_cols)

    df_src = pd.DataFrame(rows)
    csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
    return load_and_process_data(csv_path)


# ---------------------------------------------------------------------------
# Column mapping tests
# ---------------------------------------------------------------------------

class TestColumnMapping:
    def test_resolution_amount_mapped_to_collected_amount(self, tmp_path):
        """'Resolution amount' column should be renamed to 'Collected Amount'."""
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "Resolution amount": [2500],
                "POS": [10000],
                "Status": ["COLLECTED"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert "Collected Amount" in df.columns
        assert df["Collected Amount"].iloc[0] == pytest.approx(2500)

    def test_paid_amount_mapped_to_collected_amount(self, tmp_path):
        df_src = pd.DataFrame(
            {"Loan Number": ["L1"], "paid_amount": [750], "POS": [5000], "Status": ["PENDING"]}
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Collected Amount"].iloc[0] == pytest.approx(750)

    def test_principal_balance_mapped_to_pos(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "Principal Balance Amount": [12000],
                "Collected Amount": [1200],
                "Status": ["COLLECTED"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert "POS" in df.columns
        assert df["POS"].iloc[0] == pytest.approx(12000)

    def test_customer_state_mapped_to_state(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "customer_state": ["Tamil Nadu"],
                "POS": [8000],
                "Collected Amount": [0],
                "Status": ["PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert "State" in df.columns
        assert df["State"].iloc[0] == "Tamil Nadu"

    def test_agent_name_from_allocated_to_agent_name(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "allocated_to_agent_name": ["Agent X"],
                "POS": [5000],
                "Collected Amount": [500],
                "Status": ["COLLECTED"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert "Agent Name" in df.columns
        assert df["Agent Name"].iloc[0] == "Agent X"

    def test_missing_collected_amount_defaults_to_zero(self, tmp_path):
        df_src = pd.DataFrame({"Loan Number": ["L1"], "POS": [5000], "Status": ["PENDING"]})
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert "Collected Amount" in df.columns
        assert df["Collected Amount"].iloc[0] == 0


# ---------------------------------------------------------------------------
# Conversion Rate
# ---------------------------------------------------------------------------

class TestConversionRate:
    def test_conversion_rate_computed_correctly(self, tmp_path):
        df = _base_csv(tmp_path)
        # L1: 1000/10000*100 = 10.0
        assert df["Conversion Rate"].iloc[0] == pytest.approx(10.0)

    def test_conversion_rate_zero_when_pos_is_zero(self, tmp_path):
        df_src = pd.DataFrame(
            {"Loan Number": ["L1"], "POS": [0], "Collected Amount": [500], "Status": ["COLLECTED"]}
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Conversion Rate"].iloc[0] == 0

    def test_conversion_rate_zero_when_no_collection(self, tmp_path):
        df = _base_csv(tmp_path)
        # L2: 0 collected → 0%
        assert df["Conversion Rate"].iloc[1] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# POS Band
# ---------------------------------------------------------------------------

class TestPOSBand:
    @pytest.mark.parametrize(
        "pos,expected_band",
        [
            (0, "<5K"),
            (4999, "<5K"),
            (5000, "5K-10K"),
            (9999, "5K-10K"),
            (10000, "10K-20K"),
            (19999, "10K-20K"),
            (20000, ">20K"),
            (100000, ">20K"),
        ],
    )
    def test_pos_band_boundaries(self, tmp_path, pos, expected_band):
        df_src = pd.DataFrame(
            {"Loan Number": ["L1"], "POS": [pos], "Collected Amount": [0], "Status": ["PENDING"]}
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["POS Band"].iloc[0] == expected_band


# ---------------------------------------------------------------------------
# DPD Bucket
# ---------------------------------------------------------------------------

class TestDPDBucket:
    @pytest.mark.parametrize(
        "dpd,expected_bucket",
        [
            (-10, "Pre-due"),
            (-1, "Pre-due"),
            (0, "0-30"),
            (29, "0-30"),
            (30, "30-60"),
            (59, "30-60"),
            (60, "60-90"),
            (89, "60-90"),
            (90, "90+"),
            (200, "90+"),
        ],
    )
    def test_dpd_bucket_boundaries(self, tmp_path, dpd, expected_bucket):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "DPD": [dpd],
                "POS": [5000],
                "Collected Amount": [0],
                "Status": ["PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["DPD Bucket"].iloc[0] == expected_bucket

    def test_dpd_bucket_not_created_when_dpd_column_absent(self, tmp_path):
        df_src = pd.DataFrame(
            {"Loan Number": ["L1"], "POS": [5000], "Collected Amount": [0], "Status": ["PENDING"]}
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        # DPD Bucket should not be created unless DPD column exists
        assert "DPD Bucket" not in df.columns


# ---------------------------------------------------------------------------
# MOB Bucket
# ---------------------------------------------------------------------------

class TestMOBBucket:
    @pytest.mark.parametrize(
        "mob,expected_bucket",
        [
            (0, "<1.5Years"),
            (17, "<1.5Years"),
            (18, "1.5-2Years"),
            (23, "1.5-2Years"),
            (24, "2-5Years"),
            (59, "2-5Years"),
            (60, ">5Years"),
            (120, ">5Years"),
        ],
    )
    def test_mob_bucket_boundaries(self, tmp_path, mob, expected_bucket):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "Month on Book": [mob],
                "POS": [5000],
                "Collected Amount": [0],
                "Status": ["PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["MOB Bucket"].iloc[0] == expected_bucket


# ---------------------------------------------------------------------------
# State → Region mapping
# ---------------------------------------------------------------------------

class TestStateRegionMapping:
    @pytest.mark.parametrize(
        "state,expected_region",
        [
            ("Delhi", "North"),
            ("Punjab", "North"),
            ("Maharashtra", "West"),
            ("Gujarat", "West"),
            ("Kerala", "South"),
            ("Tamil Nadu", "South"),
            ("Karnataka", "South"),
            ("West Bengal", "East"),
            ("Assam", "East"),
            ("Odisha", "East"),
        ],
    )
    def test_state_maps_to_correct_region(self, tmp_path, state, expected_region):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "State": [state],
                "POS": [5000],
                "Collected Amount": [0],
                "Status": ["PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert "Region" in df.columns
        assert df["Region"].iloc[0] == expected_region

    def test_existing_region_column_is_not_overwritten(self, tmp_path):
        """If Region is already in the data, it should be kept as-is."""
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "State": ["Maharashtra"],
                "Region": ["CustomRegion"],
                "POS": [5000],
                "Collected Amount": [0],
                "Status": ["PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Region"].iloc[0] == "CustomRegion"


# ---------------------------------------------------------------------------
# PTP Flags
# ---------------------------------------------------------------------------

class TestPTPFlags:
    def test_ivr_ptp_flag_set_correctly(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1", "L2"],
                "IVR Interactive Response": ["Promise to pay", "No response"],
                "POS": [5000, 5000],
                "Collected Amount": [0, 0],
                "Status": ["PENDING", "PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["IVR PTP"].iloc[0] == 1
        assert df["IVR PTP"].iloc[1] == 0

    def test_whatsapp_ptp_flag_set_correctly(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1", "L2"],
                "WhatsApp Interactive Response": ["Promise to pay", "Callback requested"],
                "POS": [5000, 5000],
                "Collected Amount": [0, 0],
                "Status": ["PENDING", "PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["WhatsApp PTP"].iloc[0] == 1
        assert df["WhatsApp PTP"].iloc[1] == 0

    def test_call_ptp_valid_dispositions(self, tmp_path):
        valid_dispositions = [
            "Maintain Balance",
            "Promised to Pay",
            "Already Paid",
            "Paid on Call",
            "Claims Paid",
            "Partially Paid",
        ]
        for disposition in valid_dispositions:
            df_src = pd.DataFrame(
                {
                    "Loan Number": ["L1"],
                    "Best Disposition": [disposition],
                    "POS": [5000],
                    "Collected Amount": [0],
                    "Status": ["PENDING"],
                }
            )
            csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
            df = load_and_process_data(csv_path)
            assert df["Call PTP"].iloc[0] == 1, f"Disposition '{disposition}' should set Call PTP=1"

    def test_call_ptp_invalid_disposition(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "Best Disposition": ["Not Reachable"],
                "POS": [5000],
                "Collected Amount": [0],
                "Status": ["PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Call PTP"].iloc[0] == 0

    def test_overall_ptp_is_union_of_channels(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1", "L2", "L3"],
                "IVR Interactive Response": ["Promise to pay", "No response", "No response"],
                "WhatsApp Interactive Response": ["No response", "Promise to pay", "No response"],
                "POS": [5000, 5000, 5000],
                "Collected Amount": [0, 0, 0],
                "Status": ["PENDING", "PENDING", "PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Overall PTP"].iloc[0] == 1   # IVR PTP
        assert df["Overall PTP"].iloc[1] == 1   # WhatsApp PTP
        assert df["Overall PTP"].iloc[2] == 0   # Neither

    def test_ptp_conversion_only_when_collected(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1", "L2"],
                "Best Disposition": ["Promised to Pay", "Promised to Pay"],
                "POS": [5000, 5000],
                "Collected Amount": [500, 0],
                "Status": ["COLLECTED", "PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Call PTP Conversion"].iloc[0] == 1
        assert df["Call PTP Conversion"].iloc[1] == 0


# ---------------------------------------------------------------------------
# Attempt / Contact Flags
# ---------------------------------------------------------------------------

class TestAttemptContactFlags:
    def test_call_attempt_flag_when_sent_count_positive(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1", "L2"],
                "Call Sent count": [3, 0],
                "Call Delivered count": [2, 0],
                "POS": [5000, 5000],
                "Collected Amount": [0, 0],
                "Status": ["PENDING", "PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Call Attempt"].iloc[0] == 1
        assert df["Call Attempt"].iloc[1] == 0

    def test_call_contact_flag_when_delivered_count_positive(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1", "L2"],
                "Call Sent count": [3, 1],
                "Call Delivered count": [2, 0],
                "POS": [5000, 5000],
                "Collected Amount": [0, 0],
                "Status": ["PENDING", "PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Call Contact"].iloc[0] == 1
        assert df["Call Contact"].iloc[1] == 0

    def test_overall_attempted_is_union_of_channels(self, tmp_path):
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1", "L2", "L3"],
                "IVR Sent count": [1, 0, 0],
                "Call Sent count": [0, 2, 0],
                "Call Delivered count": [0, 0, 0],
                "POS": [5000, 5000, 5000],
                "Collected Amount": [0, 0, 0],
                "Status": ["PENDING", "PENDING", "PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert df["Overall Attempted"].iloc[0] == 1   # IVR
        assert df["Overall Attempted"].iloc[1] == 1   # Call
        assert df["Overall Attempted"].iloc[2] == 0   # Neither

    def test_call_delivered_derived_from_percentage(self, tmp_path):
        """When Call Delivered count is absent, it is derived from sent * delivery %."""
        df_src = pd.DataFrame(
            {
                "Loan Number": ["L1"],
                "Call Sent count": [100],
                "Call Delivery Percentage": [75],
                "POS": [5000],
                "Collected Amount": [0],
                "Status": ["PENDING"],
            }
        )
        csv_path = _make_csv(tmp_path, df_src.to_csv(index=False))
        df = load_and_process_data(csv_path)
        assert "Call Delivered count" in df.columns
        assert df["Call Delivered count"].iloc[0] == 75


# ---------------------------------------------------------------------------
# Resolved Flag
# ---------------------------------------------------------------------------

class TestResolvedFlag:
    def test_resolved_flag_for_collected_status(self, tmp_path):
        df = _base_csv(tmp_path)
        # Row 0 is COLLECTED → Resolved=1, Row 1 is PENDING → Resolved=0
        assert df["Resolved"].iloc[0] == 1
        assert df["Resolved"].iloc[1] == 0
