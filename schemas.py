from typing import Optional

from pydantic import BaseModel


class TransactionUpdate(BaseModel):
    """Fields you can change when updating a transaction. Omit a field to leave it unchanged."""

    amount: Optional[float] = None
    category: Optional[str] = None
    merchant: Optional[str] = None
    date: Optional[str] = None  # YYYY-MM-DD


class BudgetCreate(BaseModel):
    """Create a budget for a category."""

    category: str
    budget_limit: float


class BudgetUpdate(BaseModel):
    """Update a budget's limit."""

    budget_limit: float


class ChatRequest(BaseModel):
    """Request body for POST /chat."""

    message: str
