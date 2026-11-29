# Scaling strategy

The API runs one Uvicorn process per ECS task. Each process owns an index,
fallback cache, breaker state, and local safety buckets, so multiple workers in
one 2 GiB task duplicate memory and reduce failure headroom. Capacity grows by
adding ECS tasks through autoscaling. Shared Redis and PostgreSQL state keeps
replicas coordinated.
