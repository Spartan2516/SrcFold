# Sample Shop

A small fictional web shop, written for SrcFold's demonstration and benchmarks. It is
synthetic: nobody runs it, and its payment provider does not exist.

- `src/shop` is the backend. It uses only the Python standard library.
- `web` is a small TypeScript storefront.
- `sql` holds the database schema.
- `tests` holds the backend tests. Run them with `python -m unittest discover -s tests -t .`

Start with `src/shop/app.py`, which connects the parts.
