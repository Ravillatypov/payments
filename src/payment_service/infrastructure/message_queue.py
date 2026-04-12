from faststream.rabbit import (
    ExchangeType,
    RabbitBroker,
    RabbitExchange,
    RabbitQueue,
)

from payment_service.config import settings

broker = RabbitBroker(settings.rabbitmq_url)

payments_exchange = RabbitExchange(name=settings.exchange_name, type=ExchangeType.DIRECT, durable=True)
payments_new_queue = RabbitQueue(
    name=settings.payments_new_queue_name,
    durable=True,
    arguments={'x-dead-letter-exchange': settings.payments_dlx_queue_name, 'x-max-delivery-count': 3},
)
payments_dlq = RabbitQueue(name=settings.payments_dlq_queue_name, durable=True)
payments_dlx = RabbitExchange(name=settings.payments_dlx_queue_name, type=ExchangeType.DIRECT, durable=True)
