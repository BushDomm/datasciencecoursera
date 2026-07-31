"""Broker selection: DryRunBroker while DRY_RUN, RobinhoodMCPBroker when live."""
from functools import lru_cache


def dry_run_active() -> bool:
    from .. import db
    from ..config import config
    override = db.get_setting("dry_run_override")
    if override is not None:
        return override == "1"
    return config.DRY_RUN


@lru_cache(maxsize=1)
def _robinhood_singleton():
    from .robinhood_mcp import RobinhoodMCPBroker
    return RobinhoodMCPBroker()


@lru_cache(maxsize=1)
def _dry_run_singleton():
    from .dry_run import DryRunBroker
    return DryRunBroker()


def get_broker():
    if dry_run_active():
        return _dry_run_singleton()
    return _robinhood_singleton()


def get_robinhood():
    """The Robinhood adapter regardless of mode (for OAuth setup from the UI)."""
    return _robinhood_singleton()
