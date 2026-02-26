"""
Fundamentals Data Fetcher Module

Provides fundamental metrics for a stock symbol to feed into
the is_safe_company() safety filter.

Current implementation is a stub with dummy data.
TODO: Plug into Screener.in API, Trendlyne, or local CSV/JSON source.
"""

from typing import Optional, Tuple


class FundamentalsNotAvailableError(Exception):
    """Raised when fundamental data cannot be retrieved for a symbol."""

    def __init__(self, symbol: str, reason: str = "Data not found"):
        self.symbol = symbol
        self.reason = reason
        super().__init__(f"Fundamentals unavailable for {symbol}: {reason}")


def get_fundamentals(symbol: str) -> dict:
    """
    Fetch fundamental metrics for a given stock symbol.

    Returns a dict with all keys required by ``is_safe_company()``:
        revenue_growth_5y, eps_growth_5y, roe, roce, debt_to_equity,
        interest_coverage, operating_margin, free_cash_flow_5y_positive,
        fcf_to_net_income_ratio, current_ratio, promoter_pledge_percent,
        pe_ratio, pe_vs_sector_avg, price_to_book, avg_daily_turnover_in_cr,
        is_bank_or_nbfc (optional), refinance_ratio (optional).

    Args:
        symbol: Stock ticker, e.g. "INFY.NS"

    Raises:
        FundamentalsNotAvailableError: If data is not available for the symbol.

    Returns:
        dict of fundamental metrics.
    """
    # ------------------------------------------------------------------
    # TODO: Replace this stub with a real data source.
    #
    # Option A – Read from a local JSON / CSV file:
    #     import json
    #     with open("cache/fundamentals.json") as f:
    #         data = json.load(f)
    #     if symbol not in data:
    #         raise FundamentalsNotAvailableError(symbol)
    #     return data[symbol]
    #
    # Option B – Call Screener.in / Trendlyne API:
    #     response = requests.get(f"https://api.screener.in/...", params={...})
    #     ...
    # ------------------------------------------------------------------

    # Stub: return dummy "healthy company" values for any symbol
    # This lets the pipeline run end-to-end during development.
    _STUB_DATA = {
        "revenue_growth_5y": 0.12,
        "eps_growth_5y": 0.10,
        "roe": 0.15,
        "roce": 0.16,
        "debt_to_equity": 0.8,
        "interest_coverage": 5.0,
        "operating_margin": 0.18,
        "free_cash_flow_5y_positive": True,
        "fcf_to_net_income_ratio": 0.75,
        "current_ratio": 1.8,
        "promoter_pledge_percent": 2.0,
        "pe_ratio": 22.0,
        "pe_vs_sector_avg": 1.1,
        "price_to_book": 3.5,
        "avg_daily_turnover_in_cr": 45.0,
        "is_bank_or_nbfc": False,
        "refinance_ratio": 0.0,
    }

    return _STUB_DATA.copy()


def safe_get_fundamentals(symbol: str) -> Tuple[Optional[dict], Optional[str]]:
    """
    Non-raising wrapper around ``get_fundamentals()``.

    Returns:
        (metrics_dict, None)         on success
        (None, reason_string)        on failure — caller can log and skip
    """
    try:
        metrics = get_fundamentals(symbol)
        return (metrics, None)
    except FundamentalsNotAvailableError as e:
        return (None, str(e))
    except Exception as e:
        return (None, f"Unexpected error fetching fundamentals for {symbol}: {e}")
