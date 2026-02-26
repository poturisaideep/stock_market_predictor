"""
Fundamental Safety Filter Module

Screens stocks on financial health before allowing buy signals.
Provides hard-reject (fast pre-filter) and full safety analysis.
"""

from typing import Tuple, List


# ==========================================================================
# HARD REJECT — Lightweight Pre-Filter
# ==========================================================================

def is_hard_reject(metrics: dict) -> bool:
    """
    Fast pre-filter for fundamentally unsafe companies.

    Returns True if the company should be immediately rejected.
    Designed to run on a large universe before any heavy processing.

    Uses only:
        promoter_pledge_percent, interest_coverage, debt_to_equity,
        free_cash_flow_5y_positive, roe, roce
    """
    if metrics.get("promoter_pledge_percent", 0) > 25:
        return True
    if metrics.get("interest_coverage", 999) < 2:
        return True
    if metrics.get("debt_to_equity", 0) > 2.0:
        return True
    if metrics.get("free_cash_flow_5y_positive", True) is False:
        return True

    roe = metrics.get("roe", 1.0)
    roce = metrics.get("roce", 1.0)
    if roe < 0.10 and roce < 0.10:
        return True

    return False


# ==========================================================================
# FULL SAFETY ANALYSIS
# ==========================================================================

def is_safe_company(metrics: dict) -> Tuple[bool, List[str]]:
    """
    Comprehensive fundamental safety filter.

    Args:
        metrics: dict with the following keys (all floats unless noted):
            revenue_growth_5y       – 5-year revenue CAGR (e.g. 0.12 = 12%)
            eps_growth_5y           – 5-year EPS CAGR
            roe                     – Return on Equity
            roce                    – Return on Capital Employed
            debt_to_equity          – Debt / Equity ratio
            interest_coverage       – EBIT / Interest expense
            operating_margin        – Operating profit margin
            free_cash_flow_5y_positive (bool) – FCF positive in all 5 years?
            fcf_to_net_income_ratio – FCF / Net Income
            current_ratio           – Current Assets / Current Liabilities
            promoter_pledge_percent – % of promoter holding pledged
            pe_ratio                – Price / Earnings
            pe_vs_sector_avg        – PE / Sector-average PE
            price_to_book           – Price / Book value
            avg_daily_turnover_in_cr– Avg daily traded value in ₹ crores
            is_bank_or_nbfc (bool, optional) – True for banks/NBFCs
            refinance_ratio (optional)       – Refinancing exposure ratio

    Returns:
        (is_safe, reasons):
            is_safe  – True only if zero reasons found
            reasons  – list of human-readable failure descriptions
    """
    reasons: List[str] = []

    # ------------------------------------------------------------------
    # HARD REJECT checks — any trigger → immediate return
    # ------------------------------------------------------------------
    hard_reasons: List[str] = []

    if metrics.get("promoter_pledge_percent", 0) > 25:
        hard_reasons.append(
            f"Promoter pledge {metrics['promoter_pledge_percent']:.1f}% > 25%"
        )

    if metrics.get("interest_coverage", 999) < 2:
        hard_reasons.append(
            f"Interest coverage {metrics.get('interest_coverage', 0):.2f}x < 2x"
        )

    if metrics.get("debt_to_equity", 0) > 2.0:
        hard_reasons.append(
            f"Debt/Equity {metrics['debt_to_equity']:.2f} > 2.0"
        )

    if metrics.get("free_cash_flow_5y_positive", True) is False:
        hard_reasons.append("Negative free cash flow in last 5 years")

    if metrics.get("avg_daily_turnover_in_cr", 999) < 2:
        hard_reasons.append(
            f"Avg daily turnover ₹{metrics.get('avg_daily_turnover_in_cr', 0):.1f}cr < ₹2cr"
        )

    if hard_reasons:
        return (False, hard_reasons)

    # ------------------------------------------------------------------
    # SOFT CHECKS — accumulate reasons
    # ------------------------------------------------------------------

    rev_growth = metrics.get("revenue_growth_5y", 0)
    eps_growth = metrics.get("eps_growth_5y", 0)

    if rev_growth < 0.08:
        reasons.append(f"Revenue growth {rev_growth*100:.1f}% < 8%")

    if eps_growth < 0.08:
        reasons.append(f"EPS growth {eps_growth*100:.1f}% < 8%")

    if metrics.get("roe", 0) < 0.12:
        reasons.append(f"ROE {metrics.get('roe', 0)*100:.1f}% < 12%")

    if metrics.get("roce", 0) < 0.12:
        reasons.append(f"ROCE {metrics.get('roce', 0)*100:.1f}% < 12%")

    if metrics.get("operating_margin", 0) < 0.10:
        reasons.append(
            f"Operating margin {metrics.get('operating_margin', 0)*100:.1f}% < 10%"
        )

    if metrics.get("fcf_to_net_income_ratio", 0) < 0.6:
        reasons.append(
            f"FCF/Net-Income {metrics.get('fcf_to_net_income_ratio', 0)*100:.0f}% < 60%"
        )

    if metrics.get("current_ratio", 0) < 1.2:
        reasons.append(
            f"Current ratio {metrics.get('current_ratio', 0):.2f} < 1.2"
        )

    if metrics.get("pe_vs_sector_avg", 0) > 1.8:
        reasons.append(
            f"PE {metrics.get('pe_vs_sector_avg', 0):.1f}x sector avg (> 1.8x)"
        )

    pe = metrics.get("pe_ratio", 0)
    if pe > 40 and rev_growth < 0.15:
        reasons.append(
            f"PE {pe:.0f} > 40 with revenue growth only {rev_growth*100:.1f}%"
        )

    is_bank = metrics.get("is_bank_or_nbfc", False)
    if not is_bank and metrics.get("price_to_book", 0) > 6:
        reasons.append(
            f"P/B {metrics.get('price_to_book', 0):.1f} > 6 (non-BFSI)"
        )

    refinance = metrics.get("refinance_ratio")
    if refinance is not None and refinance > 0.5:
        reasons.append(
            f"Refinance ratio {refinance*100:.0f}% > 50%"
        )

    # ------------------------------------------------------------------
    # FINAL VERDICT
    # ------------------------------------------------------------------
    if reasons:
        return (False, reasons)

    return (True, ["Passes all safety filters"])


# ==========================================================================
# LOGGING HELPER
# ==========================================================================

def format_fundamental_reasons(symbol: str, reasons: List[str]) -> str:
    """
    Format rejection reasons into a single human-readable log line.

    Example output:
        "FUNDAMENTAL REJECT | INFY.NS | ROE 8.0% < 12%; FCF/Net-Income 45% < 60%"

    Args:
        symbol:  Stock ticker (e.g. "INFY.NS")
        reasons: List of reason strings from is_safe_company()

    Returns:
        Formatted single-line string for logging.
    """
    return f"FUNDAMENTAL REJECT | {symbol} | {'; '.join(reasons)}"
