"""
Tests for fundamentals_filter module.

Covers:
  - Strong company passes all filters
  - Each hard-reject condition individually returns False
  - Soft checks accumulate reasons correctly
  - Missing optional fields (is_bank_or_nbfc, refinance_ratio) don't crash
  - is_hard_reject lightweight function
  - format_fundamental_reasons output format
"""

import pytest
from fundamentals_filter import is_safe_company, is_hard_reject, format_fundamental_reasons


# ---------------------------------------------------------------
# Fixture: baseline "healthy company" metrics
# ---------------------------------------------------------------

@pytest.fixture
def healthy_metrics() -> dict:
    """A company that should pass every check."""
    return {
        "revenue_growth_5y": 0.15,
        "eps_growth_5y": 0.12,
        "roe": 0.18,
        "roce": 0.20,
        "debt_to_equity": 0.5,
        "interest_coverage": 8.0,
        "operating_margin": 0.22,
        "free_cash_flow_5y_positive": True,
        "fcf_to_net_income_ratio": 0.80,
        "current_ratio": 2.0,
        "promoter_pledge_percent": 3.0,
        "pe_ratio": 25.0,
        "pe_vs_sector_avg": 1.1,
        "price_to_book": 3.0,
        "avg_daily_turnover_in_cr": 50.0,
        "is_bank_or_nbfc": False,
        "refinance_ratio": 0.1,
    }


# ---------------------------------------------------------------
# 1. STRONG COMPANY PASSES ALL FILTERS
# ---------------------------------------------------------------

class TestStrongCompanyPasses:

    def test_passes_all_filters(self, healthy_metrics):
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is True
        assert reasons == ["Passes all safety filters"]


# ---------------------------------------------------------------
# 2. HARD REJECT – each condition individually
# ---------------------------------------------------------------

class TestHardRejects:

    def test_promoter_pledge_too_high(self, healthy_metrics):
        healthy_metrics["promoter_pledge_percent"] = 30.0
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("Promoter pledge" in r for r in reasons)

    def test_interest_coverage_too_low(self, healthy_metrics):
        healthy_metrics["interest_coverage"] = 1.5
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("Interest coverage" in r for r in reasons)

    def test_debt_to_equity_too_high(self, healthy_metrics):
        healthy_metrics["debt_to_equity"] = 3.0
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("Debt/Equity" in r for r in reasons)

    def test_negative_fcf(self, healthy_metrics):
        healthy_metrics["free_cash_flow_5y_positive"] = False
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("Negative free cash flow" in r for r in reasons)

    def test_low_liquidity(self, healthy_metrics):
        healthy_metrics["avg_daily_turnover_in_cr"] = 1.0
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("turnover" in r.lower() for r in reasons)


# ---------------------------------------------------------------
# 3. SOFT CHECKS
# ---------------------------------------------------------------

class TestSoftChecks:

    def test_low_roe_fails(self, healthy_metrics):
        healthy_metrics["roe"] = 0.08
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("ROE" in r for r in reasons)

    def test_expensive_pe_vs_sector(self, healthy_metrics):
        healthy_metrics["pe_vs_sector_avg"] = 2.5
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("sector" in r.lower() for r in reasons)

    def test_high_pe_low_growth(self, healthy_metrics):
        healthy_metrics["pe_ratio"] = 50
        healthy_metrics["revenue_growth_5y"] = 0.10
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("PE" in r and "revenue growth" in r for r in reasons)

    def test_high_pb_non_bank(self, healthy_metrics):
        healthy_metrics["price_to_book"] = 8.0
        healthy_metrics["is_bank_or_nbfc"] = False
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("P/B" in r for r in reasons)

    def test_high_pb_bank_ok(self, healthy_metrics):
        """Banks/NBFCs are exempt from the P/B > 6 check."""
        healthy_metrics["price_to_book"] = 8.0
        healthy_metrics["is_bank_or_nbfc"] = True
        is_safe, reasons = is_safe_company(healthy_metrics)
        # Should NOT have P/B reason
        assert not any("P/B" in r for r in reasons)

    def test_refinance_ratio_high(self, healthy_metrics):
        healthy_metrics["refinance_ratio"] = 0.7
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is False
        assert any("Refinance" in r for r in reasons)


# ---------------------------------------------------------------
# 4. MISSING OPTIONAL FIELDS DON'T CRASH
# ---------------------------------------------------------------

class TestMissingOptionals:

    def test_missing_is_bank_or_nbfc(self, healthy_metrics):
        del healthy_metrics["is_bank_or_nbfc"]
        # Should run without error (defaults to False)
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert isinstance(is_safe, bool)

    def test_missing_refinance_ratio(self, healthy_metrics):
        del healthy_metrics["refinance_ratio"]
        # Should run without error (treated as not provided → skip)
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert isinstance(is_safe, bool)

    def test_missing_both_optionals(self, healthy_metrics):
        del healthy_metrics["is_bank_or_nbfc"]
        del healthy_metrics["refinance_ratio"]
        is_safe, reasons = is_safe_company(healthy_metrics)
        assert is_safe is True
        assert reasons == ["Passes all safety filters"]


# ---------------------------------------------------------------
# 5. is_hard_reject FUNCTION
# ---------------------------------------------------------------

class TestIsHardReject:

    def test_healthy_passes(self, healthy_metrics):
        assert is_hard_reject(healthy_metrics) is False

    def test_high_debt_rejects(self, healthy_metrics):
        healthy_metrics["debt_to_equity"] = 3.0
        assert is_hard_reject(healthy_metrics) is True

    def test_low_roe_and_roce_rejects(self, healthy_metrics):
        healthy_metrics["roe"] = 0.05
        healthy_metrics["roce"] = 0.05
        assert is_hard_reject(healthy_metrics) is True

    def test_low_roe_but_good_roce_passes(self, healthy_metrics):
        healthy_metrics["roe"] = 0.05
        healthy_metrics["roce"] = 0.15
        assert is_hard_reject(healthy_metrics) is False


# ---------------------------------------------------------------
# 6. format_fundamental_reasons
# ---------------------------------------------------------------

class TestFormatReasons:

    def test_format_output(self):
        result = format_fundamental_reasons("INFY.NS", ["ROE 8.0% < 12%", "FCF/Net-Income 45% < 60%"])
        assert result.startswith("FUNDAMENTAL REJECT | INFY.NS |")
        assert "ROE" in result
        assert "FCF" in result
        assert ";" in result  # reasons joined with semicolons
