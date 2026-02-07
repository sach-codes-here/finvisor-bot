-- Database schema for Finvisor Bot
-- Run with: psql -U postgres -d your_database_name -f schema.sql

-- Transactions: id, date, merchant, amount, category
CREATE TABLE IF NOT EXISTS transactions (
    id          SERIAL PRIMARY KEY,
    date        DATE NOT NULL,
    merchant    VARCHAR(255) NOT NULL,
    amount      NUMERIC(12, 2) NOT NULL,
    category    VARCHAR(100) NOT NULL
);

-- Budget: category, limit (using budget_limit to avoid SQL reserved word)
CREATE TABLE IF NOT EXISTS budget (
    id            SERIAL PRIMARY KEY,
    category      VARCHAR(100) NOT NULL UNIQUE,
    budget_limit  NUMERIC(12, 2) NOT NULL
);

-- Monthly snapshot: month, category, total_spent
CREATE TABLE IF NOT EXISTS monthly_snapshot (
    id           SERIAL PRIMARY KEY,
    month        DATE NOT NULL,
    category     VARCHAR(100) NOT NULL,
    total_spent  NUMERIC(12, 2) NOT NULL,
    UNIQUE (month, category)
);

-- Optional: index for common lookups
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions (date);
CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions (category);
CREATE INDEX IF NOT EXISTS idx_monthly_snapshot_month ON monthly_snapshot (month);
