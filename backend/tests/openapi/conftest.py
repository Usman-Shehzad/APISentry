from collections.abc import Callable

import httpx
import pytest

from app.main import app
from app.modules.openapi.fetch import get_http_client


@pytest.fixture()
def mock_upstream(client) -> Callable[[Callable[[httpx.Request], httpx.Response]], list[str]]:
    """Route the app's outbound spec fetches to a handler; returns the list of requested URLs."""

    def install(handler):
        seen: list[str] = []

        def wrapped(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            return handler(request)

        def override():
            with httpx.Client(transport=httpx.MockTransport(wrapped), follow_redirects=False) as c:
                yield c

        app.dependency_overrides[get_http_client] = override
        return seen

    return install
