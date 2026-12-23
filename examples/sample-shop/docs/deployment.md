# Deployment

All settings come from environment variables with the prefix `SHOP_`. Run the migrations
before starting a new version:

    python -m shop.database.migrations

The health check is `GET /health`.
