"""Axiom Ledger: typed claims, contradiction checks, hash-chained record.

It never says true or false. It says agrees, disagrees, or not comparable.
"""
from .core import (AGREES, DISAGREES, NOT_COMPARABLE, Comparison, Ledger,
                   LedgerEntry, TypedClaim, canonical_temperature, compare,
                   extract_claims, find_disagreements, parse_date, parse_money)

__version__ = "0.1.0"
__all__ = ["AGREES", "DISAGREES", "NOT_COMPARABLE", "Comparison", "Ledger",
           "LedgerEntry", "TypedClaim", "canonical_temperature", "compare",
           "extract_claims", "find_disagreements", "parse_date", "parse_money",
           "__version__"]
