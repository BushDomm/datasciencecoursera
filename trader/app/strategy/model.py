"""Strategy access: the active strategy is a versioned JSON params blob in SQLite."""
from .. import db
from .defaults import DEFAULT_PARAMS, DEFAULT_STRATEGY_NAME, validate_params


def active_params() -> dict:
    """Active strategy params, seeding the default on first run.

    Missing keys are backfilled from defaults so older saved versions keep
    working when new parameters are introduced.
    """
    strat = db.get_active_strategy()
    if strat is None:
        db.save_strategy(DEFAULT_STRATEGY_NAME, DEFAULT_PARAMS)
        return dict(DEFAULT_PARAMS)
    params = {**DEFAULT_PARAMS, **strat["params"]}
    params["weights"] = {**DEFAULT_PARAMS["weights"], **strat["params"].get("weights", {})}
    return params


def update_strategy(name: str, params: dict) -> list[str]:
    """Validate and save a new active version. Returns validation errors (empty = saved)."""
    merged = {**DEFAULT_PARAMS, **params}
    merged["weights"] = {**DEFAULT_PARAMS["weights"], **params.get("weights", {})}
    errors = validate_params(merged)
    if not errors:
        db.save_strategy(name or DEFAULT_STRATEGY_NAME, merged)
        db.log_event(f"Strategy updated: {name}")
    return errors


def strategy_history(limit: int = 20) -> list[dict]:
    rows = db.get_conn().execute(
        "SELECT id, name, active, created_at FROM strategy_versions ORDER BY id DESC LIMIT ?",
        (limit,)).fetchall()
    return [dict(r) for r in rows]
