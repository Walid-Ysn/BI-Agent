CREATE ROLE text2sql_ro LOGIN PASSWORD 'text2sql_ro_dev' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE ROLE text2sql_app LOGIN PASSWORD 'text2sql_app_dev' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
CREATE SCHEMA mart;
CREATE SCHEMA app;

CREATE TABLE mart.mart_ventes (
    order_id TEXT NOT NULL,
    order_date DATE NOT NULL,
    customer_state TEXT,
    product_category TEXT,
    seller_state TEXT,
    order_status TEXT NOT NULL,
    price NUMERIC(12, 2) NOT NULL,
    freight_value NUMERIC(12, 2) NOT NULL DEFAULT 0,
    review_score INTEGER,
    delivery_days INTEGER
);

INSERT INTO mart.mart_ventes
    (order_id, order_date, customer_state, product_category, seller_state, order_status, price, freight_value, review_score, delivery_days)
VALUES
    ('DEMO-001', '2018-01-12', 'SP', 'electronics', 'SP', 'delivered', 199.90, 18.50, 5, 8),
    ('DEMO-002', '2018-01-20', 'RJ', 'books', 'MG', 'delivered', 49.90, 12.00, 4, 12),
    ('DEMO-003', '2018-02-03', 'SP', 'electronics', 'PR', 'delivered', 299.00, 20.00, 3, 16),
    ('DEMO-004', '2018-02-16', 'BA', 'home', 'SP', 'delivered', 89.00, 15.00, 5, 7),
    ('DEMO-005', '2018-03-10', 'RJ', 'books', 'RJ', 'canceled', 35.00, 8.00, NULL, NULL),
    ('DEMO-006', '2018-03-21', 'SP', 'home', 'SC', 'delivered', 149.00, 22.00, 2, 21);

GRANT USAGE ON SCHEMA mart TO text2sql_ro;
GRANT SELECT ON mart.mart_ventes TO text2sql_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA mart GRANT SELECT ON TABLES TO text2sql_ro;

CREATE TABLE app.conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE app.conversation_messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES app.conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    payload JSONB,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_conversation_messages_conversation
    ON app.conversation_messages (conversation_id, created_at);

GRANT USAGE ON SCHEMA app TO text2sql_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON app.conversations, app.conversation_messages TO text2sql_app;
