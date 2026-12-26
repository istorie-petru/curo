"""What tests of /api/v1 share: a signed-in app client, a bearer token with chosen scopes and a small picture."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from tests.test_api_access import _bearer, _personal_token, app_client  # noqa: F401


@pytest.fixture
def client(app_client):
    return app_client


def _png(colour):
    out = io.BytesIO()
    Image.new("RGB", (900, 600), colour).save(out, format="PNG")
    return out.getvalue()


def _h(client, scopes="write:media"):
    return _bearer(_personal_token(client, scopes)[1])
