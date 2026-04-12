"""CLI entry point: python -m payment_service <api|consumer|outbox|webhook-sender>."""

import asyncio
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)-8s %(name)s %(message)s',
)

_COMMANDS = ('api', 'consumer', 'outbox', 'webhook-sender')


def _usage() -> None:
    print(f'Usage: python -m payment_service [{" | ".join(_COMMANDS)}]', file=sys.stderr)
    sys.exit(1)


def _run_api() -> None:
    import uvicorn

    uvicorn.run(
        'payment_service.main:app',
        host='0.0.0.0',
        port=8000,
        reload='--reload' in sys.argv,
    )


async def _run_consumer() -> None:
    from faststream import FastStream

    import payment_service.consumer  # noqa: F401 — регистрирует @broker.subscriber
    from payment_service.infrastructure.message_queue import broker

    await FastStream(broker).run()


async def _run_webhook_sender() -> None:
    from payment_service.infrastructure.webhook_sender import (
        webhook_sender_loop,
    )

    await webhook_sender_loop()


async def _run_outbox() -> None:
    from payment_service.infrastructure.message_queue import broker
    from payment_service.infrastructure.outbox import outbox_publisher_loop

    async with broker:
        await outbox_publisher_loop()


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ''
    match command:
        case 'api':
            _run_api()
        case 'consumer':
            asyncio.run(_run_consumer())
        case 'outbox':
            asyncio.run(_run_outbox())
        case 'webhook-sender':
            asyncio.run(_run_webhook_sender())
        case _:
            print(f'Unknown command: {command!r}', file=sys.stderr)
            _usage()


if __name__ == '__main__':
    main()
