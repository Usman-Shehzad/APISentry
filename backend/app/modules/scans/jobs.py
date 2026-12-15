"""Hands scans to the background worker."""


class QueueUnavailableError(Exception):
    """The job queue (Redis) could not be reached."""


def enqueue(run_id: int) -> None:
    """Queue a scan for the worker. Retries briefly, then raises instead of hanging the request."""
    try:
        from app.worker import (
            execute_scan,  # imported here so inline mode never needs the queue
        )

        execute_scan.apply_async(
            args=[run_id],
            retry=True,
            retry_policy={"max_retries": 2, "interval_start": 0, "interval_step": 0.3, "interval_max": 1},
        )
    except Exception as exc:
        raise QueueUnavailableError(str(exc)) from exc
