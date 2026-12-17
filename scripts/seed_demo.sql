-- QueryLens Seeded E-Commerce Demo Workload
-- Includes realistic foreign keys, an intentional unused index, and unindexed event status filters.

CREATE TABLE IF NOT EXISTS customers (
  id SERIAL PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  tier TEXT NOT NULL DEFAULT 'free',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS products (
  id SERIAL PRIMARY KEY,
  sku TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  price_cents INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_products_legacy_sku ON products (name);

CREATE TABLE IF NOT EXISTS orders (
  id SERIAL PRIMARY KEY,
  customer_id INTEGER NOT NULL REFERENCES customers(id),
  total_cents INTEGER NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS order_items (
  id SERIAL PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  product_id INTEGER NOT NULL REFERENCES products(id),
  quantity INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS events (
  id SERIAL PRIMARY KEY,
  customer_id INTEGER REFERENCES customers(id),
  status TEXT NOT NULL,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO customers (email, tier)
SELECT 'user' || g || '@example.com', CASE WHEN g % 5 = 0 THEN 'pro' ELSE 'free' END
FROM generate_series(1, 200) AS g
ON CONFLICT DO NOTHING;

INSERT INTO products (sku, name, price_cents)
SELECT 'SKU-' || g, 'Product ' || g, (g * 199) % 10000 + 500
FROM generate_series(1, 50) AS g
ON CONFLICT DO NOTHING;

INSERT INTO orders (customer_id, total_cents)
SELECT ((g - 1) % 200) + 1, (g * 350) % 25000 + 1000
FROM generate_series(1, 400) AS g;

INSERT INTO events (customer_id, status)
SELECT ((g - 1) % 200) + 1, CASE WHEN g % 20 = 0 THEN 'failed' ELSE 'processed' END
FROM generate_series(1, 2500) AS g;
