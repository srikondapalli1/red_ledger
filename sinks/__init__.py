"""RedLedger audit sink (role B, SPEC §13.3). Adds no contract.

emit(payload) stores registered contract payloads unchanged in a collection named after the
contract (e.g. gate_check_response), adding received_at. It never raises, counts failures,
and is a no-op unless RL_SINKS=mongo and MONGODB_URI are set. Files under RL_RUNS_DIR stay
the source of truth.
"""

from sinks.audit import REGISTERED, emit, reset_for_tests, stats

__all__ = ["emit", "stats", "REGISTERED", "reset_for_tests"]
