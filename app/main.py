import os
import secrets
import sqlite3
from datetime import date
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.domain.calculation import current_month_total
from app.domain.dates import next_payment_date
from app.domain.duplicates import is_duplicate, normalize_service_name
from app.domain.llm_parser import ParseMetrics, chatkhu_call_from_env, parse_payment_text
from app.domain.validation import validate_amount
from app.storage import connect, hash_password, init_db, verify_password
from app.web import HTML

app = FastAPI(title="Fixed Cost Radar")
sessions: dict[str, int] = {}
llm_call_provider = chatkhu_call_from_env


class Credentials(BaseModel):
    email: str
    password: str = Field(min_length=8)


class ParseRequest(BaseModel):
    text: str = Field(min_length=1)


class ExpenseInput(BaseModel):
    service_name: str = Field(min_length=1)
    amount: int
    payment_day: int | None = Field(default=None, ge=1, le=31)
    cycle: str


def current_user(authorization: str | None = Header(default=None)) -> int:
    if not authorization or not authorization.startswith("Bearer ") or authorization[7:] not in sessions:
        raise HTTPException(401, "인증이 필요합니다")
    return sessions[authorization[7:]]


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return HTML


@app.get("/health")
def health() -> dict:
    db_ok = True
    try:
        with connect() as connection:
            connection.execute("SELECT 1")
    except sqlite3.Error:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "llm_key_configured": bool(os.getenv("FACTCHAT_API_KEY")), "git_sha": os.getenv("GIT_SHA")}


@app.post("/api/auth/signup")
def signup(credentials: Credentials) -> dict:
    try:
        with connect() as connection:
            cursor = connection.execute("INSERT INTO users(email,password_hash) VALUES(?,?)", (credentials.email, hash_password(credentials.password)))
            connection.execute("INSERT INTO llm_stats(user_id) VALUES(?)", (cursor.lastrowid,))
            user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "이미 가입된 이메일입니다")
    token = secrets.token_urlsafe(32)
    sessions[token] = int(user_id)
    return {"token": token}


@app.post("/api/auth/login")
def login(credentials: Credentials) -> dict:
    with connect() as connection:
        row = connection.execute("SELECT id,password_hash FROM users WHERE email=?", (credentials.email,)).fetchone()
    if not row or not verify_password(credentials.password, row["password_hash"]):
        raise HTTPException(401, "이메일 또는 비밀번호가 올바르지 않습니다")
    token = secrets.token_urlsafe(32)
    sessions[token] = row["id"]
    return {"token": token}


@app.post("/api/parse")
def parse(request: ParseRequest, user_id: int = Depends(current_user)) -> dict:
    with connect() as connection:
        row = connection.execute("SELECT call_count,failure_count,discarded_count,fallback_count FROM llm_stats WHERE user_id=?", (user_id,)).fetchone()
    metrics = ParseMetrics(**dict(row))
    result = parse_payment_text(request.text, llm_call=llm_call_provider, api_key=os.getenv("FACTCHAT_API_KEY"), base_url=os.getenv("FACTCHAT_BASE_URL", ""), model=os.getenv("FACTCHAT_MODEL", ""), metrics=metrics)
    with connect() as connection:
        connection.execute("UPDATE llm_stats SET call_count=?,failure_count=?,discarded_count=?,fallback_count=? WHERE user_id=?", (metrics.call_count, metrics.failure_count, metrics.discarded_count, metrics.fallback_count, user_id))
    items = [{**item, "cycle": item.get("cycle", "monthly")} for item in result.items]
    return {"items": items, "metrics": vars(metrics)}


@app.post("/api/expenses")
def add_expense(item: ExpenseInput, user_id: int = Depends(current_user)) -> dict:
    try:
        validate_amount(item.amount)
    except (TypeError, ValueError) as error:
        raise HTTPException(422, str(error))
    if item.cycle not in {"monthly", "yearly"}:
        raise HTTPException(422, "지원하지 않는 결제 주기입니다")
    if item.payment_day is None:
        raise HTTPException(422, "결제일을 입력해야 합니다")
    with connect() as connection:
        existing = [{"service_name": row["service_name"], "payment_date": row["payment_day"], "amount": row["amount"]} for row in connection.execute("SELECT service_name,payment_day,amount FROM expenses WHERE user_id=?", (user_id,))]
        if is_duplicate(existing, item.service_name, item.payment_day, item.amount):
            raise HTTPException(409, "중복 결제 항목입니다")
        normalized_service = normalize_service_name(item.service_name)
        same = next((row for row in existing if normalize_service_name(row["service_name"]) == normalized_service), None)
        if same and same["amount"] != item.amount:
            existing_row = connection.execute("SELECT id FROM expenses WHERE user_id=?", (user_id,)).fetchone()
            for candidate in connection.execute("SELECT id,service_name FROM expenses WHERE user_id=?", (user_id,)):
                if normalize_service_name(candidate["service_name"]) == normalized_service:
                    existing_row = candidate
                    break
            connection.execute("UPDATE expenses SET service_name=?,amount=?,payment_day=?,cycle=? WHERE id=? AND user_id=?", (item.service_name.strip(), item.amount, item.payment_day, item.cycle, existing_row["id"], user_id))
            connection.execute("INSERT INTO price_history(expense_id,previous_amount) VALUES(?,?)", (existing_row["id"], same["amount"]))
            return {"id": existing_row["id"], "price_changed": True, "previous_amount": same["amount"], "current_amount": item.amount}
        cursor = connection.execute("INSERT INTO expenses(user_id,service_name,amount,payment_day,cycle) VALUES(?,?,?,?,?)", (user_id, item.service_name.strip(), item.amount, item.payment_day, item.cycle))
    return {"id": cursor.lastrowid, "price_changed": False}


@app.get("/api/dashboard")
def dashboard(user_id: int = Depends(current_user)) -> dict:
    today = date.today()
    with connect() as connection:
        rows = [dict(row) for row in connection.execute("SELECT * FROM expenses WHERE user_id=?", (user_id,))]
        stats = dict(connection.execute("SELECT call_count,failure_count,discarded_count,fallback_count FROM llm_stats WHERE user_id=?", (user_id,)).fetchone())
        history = {}
        for history_row in connection.execute("SELECT expense_id,previous_amount FROM price_history ORDER BY id"):
            history[history_row["expense_id"]] = history_row["previous_amount"]
    total = current_month_total([{"amount": row["amount"], "cycle": "annual" if row["cycle"] == "yearly" else row["cycle"], "payment_date": date(today.year, today.month, 1)} for row in rows], today)
    result = []
    for row in rows:
        next_date = next_payment_date(row["payment_day"], today, ZoneInfo("Asia/Seoul"))
        days = (next_date - today).days
        previous_amount = history.get(row["id"])
        result.append({"id": row["id"], "service_name": row["service_name"], "amount": row["amount"], "cycle": row["cycle"], "next_payment_date": next_date.isoformat(), "dday": f"D-{days}", "price_changed": previous_amount is not None, "previous_amount": previous_amount, "price_change_label": f"가격 변경 {previous_amount:,}원 → {row['amount']:,}원" if previous_amount is not None else None})
    result.sort(key=lambda row: (int(row["dday"][2:]), row["next_payment_date"]))
    return {"month_total": total, "expenses": result, "llm_stats": stats}
