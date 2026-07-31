"""FastAPI web app: dashboard, approvals, strategy editor, positions, settings."""
import hmac
import json
import logging
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer

from . import db
from .broker import dry_run_active, get_broker, get_robinhood
from .broker.robinhood_mcp import AUTH_STATUS_SETTING, AUTH_URL_SETTING
from .config import ET, config
from .engine import executor, scheduler
from .strategy.model import active_params, strategy_history, update_strategy

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

app = FastAPI(title="Trading Assistant", docs_url=None, redoc_url=None, openapi_url=None)
templates = Jinja2Templates(directory=str(Path(__file__).parent / "web" / "templates"))

SESSION_COOKIE = "trader_session"
SESSION_MAX_AGE = 7 * 24 * 3600
PUBLIC_PATHS = ("/login", "/oauth/callback", "/health")


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(config.SECRET_KEY or "dev-only-insecure", salt="trader-session")


def _logged_in(request: Request) -> bool:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return False
    try:
        data = _serializer().loads(token, max_age=SESSION_MAX_AGE)
        return data.get("ok") is True
    except BadSignature:
        return False


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    if path not in PUBLIC_PATHS and not _logged_in(request):
        return RedirectResponse("/login", status_code=303)
    return await call_next(request)


@app.on_event("startup")
def startup():
    db.get_conn()
    problems = config.validate()
    for p in problems:
        log.warning("CONFIG: %s", p)
        db.log_event(f"Config problem: {p}", "warn")
    scheduler.start()


def _ctx(request: Request, **kwargs) -> dict:
    return {
        "request": request,
        "dry_run": dry_run_active(),
        "now_et": datetime.now(ET).strftime("%a %b %d, %I:%M %p ET"),
        **kwargs,
    }


# ---- auth -------------------------------------------------------------------

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", _ctx(request, error=""))


@app.post("/login")
def login(request: Request, password: str = Form(...)):
    if config.APP_PASSWORD and hmac.compare_digest(password, config.APP_PASSWORD):
        token = _serializer().dumps({"ok": True})
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(SESSION_COOKIE, token, max_age=SESSION_MAX_AGE, httponly=True,
                        samesite="lax", secure=config.BASE_URL.startswith("https"))
        return resp
    return templates.TemplateResponse(request, "login.html", _ctx(request, error="Wrong password."),
                                      status_code=401)


@app.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(SESSION_COOKIE)
    return resp


@app.get("/health")
def health():
    return {"ok": True, "dry_run": dry_run_active()}


# ---- dashboard --------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    picks = executor.todays_picks()
    for p in picks:
        p["breakdown"] = json.loads(p["breakdown_json"] or "{}")
    positions = [dict(r) for r in db.get_conn().execute(
        "SELECT * FROM positions WHERE status='open' ORDER BY id DESC").fetchall()]
    broker = get_broker()
    account = None
    try:
        account = broker.get_account()
    except Exception as exc:
        log.warning("account fetch failed: %s", exc)
    for pos in positions:
        try:
            q = broker.get_quote(pos["symbol"])
            pos["last"] = q.price
            pos["pnl"] = (q.price - pos["entry_price"]) * pos["shares"]
        except Exception:
            pos["last"] = None
            pos["pnl"] = None
    events = [dict(r) for r in db.get_conn().execute(
        "SELECT * FROM event_log ORDER BY id DESC LIMIT 12").fetchall()]
    return templates.TemplateResponse(request, "dashboard.html", _ctx(
        request, picks=picks, positions=positions, account=account, events=events))


@app.post("/picks/{pick_id}/approve")
def approve_pick(pick_id: int):
    executor.set_pick_status(pick_id, "approved")
    return RedirectResponse("/", status_code=303)


@app.post("/picks/{pick_id}/reject")
def reject_pick(pick_id: int):
    executor.set_pick_status(pick_id, "rejected")
    return RedirectResponse("/", status_code=303)


@app.post("/picks/approve-all")
def approve_all():
    for p in executor.todays_picks():
        if p["status"] == "pending":
            executor.set_pick_status(p["id"], "approved")
    return RedirectResponse("/", status_code=303)


@app.post("/scan/run")
def run_scan_now():
    scheduler.job_morning_scan()
    return RedirectResponse("/", status_code=303)


@app.post("/orders/place-approved")
def place_approved_now():
    executor.place_approved_buys()
    executor.poll_buy_fills()
    return RedirectResponse("/", status_code=303)


# ---- strategy ---------------------------------------------------------------

@app.get("/strategy", response_class=HTMLResponse)
def strategy_page(request: Request, saved: int = 0):
    params = active_params()
    return templates.TemplateResponse(request, "strategy.html", _ctx(
        request, params_json=json.dumps(params, indent=2), errors=[],
        history=strategy_history(), saved=bool(saved)))


@app.post("/strategy", response_class=HTMLResponse)
def strategy_save(request: Request, name: str = Form(""), params_json: str = Form(...)):
    try:
        params = json.loads(params_json)
        errors = update_strategy(name.strip() or "Custom strategy", params)
    except json.JSONDecodeError as exc:
        errors = [f"Invalid JSON: {exc}"]
    if errors:
        return templates.TemplateResponse(request, "strategy.html", _ctx(
            request, params_json=params_json, errors=errors,
            history=strategy_history(), saved=False), status_code=400)
    return RedirectResponse("/strategy?saved=1", status_code=303)


# ---- positions & history ----------------------------------------------------

@app.post("/positions/{position_id}/close")
def close_position(position_id: int):
    try:
        executor.manual_close(position_id)
    except Exception as exc:
        db.log_event(f"Manual close failed: {exc}", "error")
    return RedirectResponse("/", status_code=303)


@app.get("/history", response_class=HTMLResponse)
def history(request: Request):
    closed = [dict(r) for r in db.get_conn().execute(
        "SELECT * FROM positions WHERE status='closed' ORDER BY exit_date DESC, id DESC LIMIT 200"
    ).fetchall()]
    for pos in closed:
        pos["pnl"] = (pos["exit_price"] - pos["entry_price"]) * pos["shares"] \
            if pos["exit_price"] else 0.0
    total_pnl = sum(p["pnl"] for p in closed)
    wins = sum(1 for p in closed if p["pnl"] > 0)
    snaps = [dict(r) for r in db.get_conn().execute(
        "SELECT * FROM equity_snapshots ORDER BY snap_date ASC LIMIT 365").fetchall()]
    return templates.TemplateResponse(request, "history.html", _ctx(
        request, closed=closed, total_pnl=total_pnl, wins=wins, snaps=snaps))


# ---- settings & OAuth -------------------------------------------------------

@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return templates.TemplateResponse(request, "settings.html", _ctx(
        request,
        rh_status=db.get_setting(AUTH_STATUS_SETTING, "disconnected"),
        rh_auth_url=db.get_setting(AUTH_URL_SETTING, ""),
        events=[dict(r) for r in db.get_conn().execute(
            "SELECT * FROM event_log ORDER BY id DESC LIMIT 50").fetchall()],
    ))


@app.post("/settings/dry-run")
def toggle_dry_run(mode: str = Form(...)):
    db.set_setting("dry_run_override", "1" if mode == "on" else "0")
    db.log_event(f"Trading mode changed: {'DRY RUN (simulated)' if mode == 'on' else 'LIVE'}",
                 "warn")
    return RedirectResponse("/settings", status_code=303)


@app.post("/settings/connect")
def connect_robinhood():
    get_robinhood().connect()
    return RedirectResponse("/settings", status_code=303)


@app.get("/oauth/callback")
def oauth_callback(code: str = "", state: str = ""):
    delivered = get_robinhood().deliver_oauth_code(code, state or None) if code else False
    if delivered:
        return RedirectResponse("/settings", status_code=303)
    return HTMLResponse("OAuth callback received, but no login was in progress. "
                        "Start the connection from Settings first.", status_code=400)
