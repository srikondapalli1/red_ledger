"""RedLedger counterparty adapter (role B). Imports nothing from engine/."""

from .adapter import check, clear_cache, selected_provider


def sample_outputs(providers: tuple[str, ...] = ("stub", "local")) -> dict:
    """Responses for every valid request fixture (see enrichment.verify_provider)."""
    from .verify_provider import sample_outputs as _sample

    return _sample(providers)


__all__ = ["check", "clear_cache", "selected_provider", "sample_outputs"]
