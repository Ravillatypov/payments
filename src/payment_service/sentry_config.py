"""Sentry SDK initialisation."""

import structlog

logger = structlog.get_logger(__name__)


def init_sentry(dsn: str) -> None:
    """Initialise Sentry if DSN is provided.

    Passing an empty string disables Sentry entirely (useful in development/tests).
    """
    if not dsn:
        return

    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    sentry_sdk.init(
        dsn=dsn,
        integrations=[
            StarletteIntegration(transaction_style='url'),
            FastApiIntegration(transaction_style='url'),
            SqlalchemyIntegration(),
        ],
        traces_sample_rate=0.1,
        send_default_pii=False,
    )
    logger.info('Sentry initialised')
