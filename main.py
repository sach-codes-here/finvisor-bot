"""FastAPI app: routes and HTTP only. Logic lives in db.py."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
import psycopg2

from logging_config import configure_logging
from methods import (
    run_schema,
    log_transaction,
    list_transactions,
    update_transaction,
    delete_transaction,
    get_budget_status,
    get_all_budget_statuses,
    list_budgets,
    get_budget,
    create_budget,
    update_budget,
    delete_budget,
    get_spending_summary,
    write_monthly_snapshots,
    get_monthly_snapshots,
)
from agent import chat
from schemas import BudgetCreate, BudgetUpdate, ChatRequest, TransactionUpdate

# Load .env from project root (next to main.py) so it's found regardless of cwd
load_dotenv(Path(__file__).parent / ".env.example")
configure_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    run_schema()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Finvisor Bot API",
    description="API for Finvisor bot: transactions, budget, and monthly snapshots.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


@app.get(
    "/",
    summary="Root",
    description="Simple root endpoint; returns a welcome message.",
)
async def root():
    return {"message": "Hello World"}


@app.get(
    "/health",
    summary="Health check",
    description="Returns service health status. Use for readiness probes.",
)
async def health():
    return {"status": "ok"}


@app.post(
    "/log_transaction",
    summary="Log a transaction",
    description="Insert a new transaction with today's date.",
)
async def log_transaction_on_request(amount: float, category: str, merchant: str):
    date = datetime.now().strftime("%Y-%m-%d")
    log_transaction(amount, category, merchant, date)
    return {"message": "Transaction logged successfully"}


@app.get(
    "/transactions",
    summary="List transactions",
    description="Returns transactions; optionally filter by category and date range.",
)
async def list_transactions_endpoint(
    category: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
):
    return list_transactions(category=category, date_from=date_from, date_to=date_to)


@app.delete(
    "/transactions/{transaction_id}",
    summary="Delete a transaction",
    description="Remove a transaction by id.",
)
async def delete_transaction_endpoint(transaction_id: int):
    rowcount = delete_transaction(transaction_id)
    if rowcount == 0:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"message": "Transaction deleted"}


@app.patch(
    "/transactions/{transaction_id}",
    summary="Update a transaction",
    description="Update one transaction by id. Only include fields you want to change.",
)
async def update_transaction_on_request(transaction_id: int, body: TransactionUpdate):
    try:
        rowcount = update_transaction(transaction_id, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if rowcount == 0:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"message": "Transaction updated successfully"}


@app.get(
    "/budget/status",
    summary="Budget status by category",
    description="Returns spent, limit, and remaining for the given category.",
)
async def budget_status_endpoint(category: str):
    try:
        return get_budget_status(category)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get(
    "/budget/status/all",
    summary="All budget statuses",
    description="Returns spent, limit, and remaining for every category that has a budget.",
)
async def budget_status_all_endpoint():
    return get_all_budget_statuses()


@app.get(
    "/budgets",
    summary="List budgets",
    description="Returns all budget limits by category.",
)
async def list_budgets_endpoint():
    return list_budgets()


@app.get(
    "/budgets/{category}",
    summary="Get budget by category",
    description="Returns the budget for the given category.",
)
async def get_budget_endpoint(category: str):
    budget = get_budget(category)
    if budget is None:
        raise HTTPException(status_code=404, detail=f"No budget for category: {category!r}")
    return budget


@app.post(
    "/budgets",
    summary="Create a budget",
    description="Create a budget limit for a category.",
)
async def create_budget_endpoint(body: BudgetCreate):
    try:
        create_budget(body)
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail=f"Budget for category {body.category!r} already exists")
    return {"message": "Budget created"}


@app.patch(
    "/budgets/{category}",
    summary="Update a budget",
    description="Update the budget limit for a category.",
)
async def update_budget_endpoint(category: str, body: BudgetUpdate):
    rowcount = update_budget(category, body)
    if rowcount == 0:
        raise HTTPException(status_code=404, detail=f"No budget for category: {category!r}")
    return {"message": "Budget updated"}


@app.delete(
    "/budgets/{category}",
    summary="Delete a budget",
    description="Remove the budget for a category.",
)
async def delete_budget_endpoint(category: str):
    rowcount = delete_budget(category)
    if rowcount == 0:
        raise HTTPException(status_code=404, detail=f"No budget for category: {category!r}")
    return {"message": "Budget deleted"}


@app.get(
    "/spending/summary",
    summary="Spending summary",
    description="Total and by-category spending for a date range (YYYY-MM-DD).",
)
async def spending_summary_endpoint(date_from: str, date_to: str):
    return get_spending_summary(date_from, date_to)


@app.post(
    "/snapshots/monthly",
    summary="Compute monthly snapshot",
    description="Compute and store category totals for the given month (YYYY-MM).",
)
async def write_monthly_snapshot_endpoint(month: str):
    write_monthly_snapshots(month)
    return {"message": "Monthly snapshot written"}


@app.get(
    "/snapshots/monthly",
    summary="Get monthly snapshots",
    description="If month (YYYY-MM) given, return that month; else return last 3 months.",
)
async def get_monthly_snapshots_endpoint(month: str | None = None):
    return get_monthly_snapshots(month_yyyy_mm=month)


@app.post(
    "/chat",
    summary="Chat with the finance advisor agent",
    description="Send a message and get a response from the agent. Configure an LLM in agent.py to enable tool-calling and real advice.",
)
async def chat_endpoint(body: ChatRequest):
    logger.info("chat request: message=%s", body.message[:200] + ("..." if len(body.message) > 200 else ""))
    reply = chat(body.message)
    logger.info("chat response: reply=%s", reply[:300] + ("..." if len(reply) > 300 else ""))
    return {"message": reply}
