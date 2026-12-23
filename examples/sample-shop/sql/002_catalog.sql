CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price_minor INTEGER NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX products_name ON products (name);
