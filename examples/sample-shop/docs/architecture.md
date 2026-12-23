# Architecture

Requests enter through `api/router.py`, pass the middleware and reach a route handler.
Handlers call one service each. Services own the business rules and use repositories, which
are the only modules that contain SQL.

    router -> middleware -> routes -> service -> repository -> database

Slow work, such as sending email, goes through the job queue.
