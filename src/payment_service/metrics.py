"""Prometheus metrics for the payment service.

All metrics are module-level singletons — safe to import anywhere.
The /metrics HTTP endpoint is mounted in main.py.
"""

from prometheus_client import Counter, Histogram

payments_created_total = Counter(
    'payments_created_total',
    'Total number of payments created',
    ['currency'],
)

payments_processed_total = Counter(
    'payments_processed_total',
    'Total number of payments processed by the consumer',
    ['status'],  # succeeded | failed
)

webhook_attempts_total = Counter(
    'webhook_attempts_total',
    'Total webhook delivery attempts',
    ['result'],  # success | failure | permanent_failure
)

webhook_duration_seconds = Histogram(
    'webhook_duration_seconds',
    'HTTP call duration for webhook deliveries',
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

outbox_events_published_total = Counter(
    'outbox_events_published_total',
    'Total outbox events published to RabbitMQ',
)
