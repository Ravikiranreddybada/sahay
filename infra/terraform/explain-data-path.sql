-- Run manually against a production-like PostgreSQL copy; do not paste health data into tickets.
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM outbox WHERE state = 'pending' ORDER BY created_at LIMIT 100;
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM checkpoints WHERE thread_id = 'example-thread' ORDER BY created_at DESC LIMIT 1;
