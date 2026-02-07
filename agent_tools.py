"""
Tool definitions and invoker for the finance advisor agent.
No LLM calls here; only tool schemas and invocation of methods.
"""
import logging
from datetime import datetime

from methods import (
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
from schemas import BudgetCreate, BudgetUpdate, TransactionUpdate

logger = logging.getLogger(__name__)


# JSON-schema-style args for each tool (for LLM tool-calling). Names and types only.
TOOL_DEFINITIONS = [
    {
        "name": "log_transaction",
        "description": "Log a new expense transaction. Use today's date.",
        "parameters": {
            "type": "object",
            "properties": {
                "amount": {"type": "number", "description": "Amount spent"},
                "category": {"type": "string", "description": "Category e.g. Food, Transport"},
                "merchant": {"type": "string", "description": "Merchant or place"},
            },
            "required": ["amount", "category", "merchant"],
        },
    },
    {
        "name": "list_transactions",
        "description": "List transactions, optionally filtered by category and/or date range (YYYY-MM-DD).",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "Filter by category"},
                "date_from": {"type": "string", "description": "Start date YYYY-MM-DD"},
                "date_to": {"type": "string", "description": "End date YYYY-MM-DD"},
            },
        },
    },
    {
        "name": "update_transaction",
        "description": "Update an existing transaction by id. Provide only fields to change.",
        "parameters": {
            "type": "object",
            "properties": {
                "transaction_id": {"type": "integer", "description": "Transaction id"},
                "amount": {"type": "number"},
                "category": {"type": "string"},
                "merchant": {"type": "string"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
            },
            "required": ["transaction_id"],
        },
    },
    {
        "name": "delete_transaction",
        "description": "Delete a transaction by id.",
        "parameters": {
            "type": "object",
            "properties": {"transaction_id": {"type": "integer"}},
            "required": ["transaction_id"],
        },
    },
    {
        "name": "get_budget_status",
        "description": "Get spent, limit, and remaining for one category.",
        "parameters": {
            "type": "object",
            "properties": {"category": {"type": "string"}},
            "required": ["category"],
        },
    },
    {
        "name": "get_all_budget_statuses",
        "description": "Get spent, limit, and remaining for every category that has a budget.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "list_budgets",
        "description": "List all budget limits by category.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "get_budget",
        "description": "Get the budget limit for one category.",
        "parameters": {
            "type": "object",
            "properties": {"category": {"type": "string"}},
            "required": ["category"],
        },
    },
    {
        "name": "create_budget",
        "description": "Create a budget limit for a category.",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "budget_limit": {"type": "number", "description": "Monthly limit"},
            },
            "required": ["category", "budget_limit"],
        },
    },
    {
        "name": "update_budget",
        "description": "Update the budget limit for a category.",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "budget_limit": {"type": "number"},
            },
            "required": ["category", "budget_limit"],
        },
    },
    {
        "name": "delete_budget",
        "description": "Delete the budget for a category.",
        "parameters": {
            "type": "object",
            "properties": {"category": {"type": "string"}},
            "required": ["category"],
        },
    },
    {
        "name": "get_spending_summary",
        "description": "Get total and by-category spending for a date range (YYYY-MM-DD).",
        "parameters": {
            "type": "object",
            "properties": {
                "date_from": {"type": "string"},
                "date_to": {"type": "string"},
            },
            "required": ["date_from", "date_to"],
        },
    },
    {
        "name": "write_monthly_snapshots",
        "description": "Compute and store monthly snapshot for a month (YYYY-MM).",
        "parameters": {
            "type": "object",
            "properties": {"month_yyyy_mm": {"type": "string", "description": "e.g. 2025-02"}},
            "required": ["month_yyyy_mm"],
        },
    },
    {
        "name": "get_monthly_snapshots",
        "description": "Get monthly snapshots. Optionally for one month (YYYY-MM); else last 3 months.",
        "parameters": {
            "type": "object",
            "properties": {"month_yyyy_mm": {"type": "string"}},
        },
    },
]


def invoke_tool(name: str, args: dict) -> str:
    """
    Call the method for the given tool name with the given arguments.
    Returns a string result for the LLM to read. Raises on unknown tool or method errors.
    """
    import json

    logger.debug("invoke_tool: name=%s args=%s", name, args)
    try:
        if name == "log_transaction":
            date = datetime.now().strftime("%Y-%m-%d")
            log_transaction(args["amount"], args["category"], args["merchant"], date)
            return "Transaction logged successfully."

        if name == "list_transactions":
            out = list_transactions(
                category=args.get("category"),
                date_from=args.get("date_from"),
                date_to=args.get("date_to"),
            )
            return json.dumps(out, default=str)

        if name == "update_transaction":
            body = TransactionUpdate(
                amount=args.get("amount"),
                category=args.get("category"),
                merchant=args.get("merchant"),
                date=args.get("date"),
            )
            n = update_transaction(args["transaction_id"], body)
            if n == 0:
                return "Transaction not found."
            return "Transaction updated successfully."

        if name == "delete_transaction":
            n = delete_transaction(args["transaction_id"])
            if n == 0:
                return "Transaction not found."
            return "Transaction deleted."

        if name == "get_budget_status":
            out = get_budget_status(args["category"])
            return json.dumps(out)

        if name == "get_all_budget_statuses":
            out = get_all_budget_statuses()
            return json.dumps(out, default=str)

        if name == "list_budgets":
            out = list_budgets()
            return json.dumps(out, default=str)

        if name == "get_budget":
            out = get_budget(args["category"])
            if out is None:
                return "No budget for that category."
            return json.dumps(out)

        if name == "create_budget":
            create_budget(BudgetCreate(category=args["category"], budget_limit=args["budget_limit"]))
            return "Budget created."

        if name == "update_budget":
            n = update_budget(args["category"], BudgetUpdate(budget_limit=args["budget_limit"]))
            if n == 0:
                return "No budget for that category."
            return "Budget updated."

        if name == "delete_budget":
            n = delete_budget(args["category"])
            if n == 0:
                return "No budget for that category."
            return "Budget deleted."

        if name == "get_spending_summary":
            out = get_spending_summary(args["date_from"], args["date_to"])
            return json.dumps(out, default=str)

        if name == "write_monthly_snapshots":
            write_monthly_snapshots(args["month_yyyy_mm"])
            return "Monthly snapshot written."

        if name == "get_monthly_snapshots":
            out = get_monthly_snapshots(args.get("month_yyyy_mm"))
            return json.dumps(out, default=str)

    except ValueError as e:
        logger.warning("invoke_tool: name=%s ValueError=%s", name, e)
        return f"Error: {e}"
    except Exception as e:
        logger.exception("invoke_tool: name=%s Exception=%s", name, e)
        return f"Error: {e}"

    logger.warning("invoke_tool: unknown tool name=%s", name)
    raise ValueError(f"Unknown tool: {name}")
