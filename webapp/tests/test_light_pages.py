"""QA-8 (Q7 Light pages): the header's profile picture comes as a small copy, not the whole upload."""

import base64
import io

from PIL import Image

from src import db
from tests.test_alpha import client  # noqa: F401


def _photo(size: int) -> str:
    out = io.BytesIO()
    Image.new("RGB", (size, size), (20, 140, 80)).save(out, "JPEG")
    return base64.b64encode(out.getvalue()).decode()


def test_the_header_picture_is_a_small_copy(client):  # noqa: F811
    with db.connect(client.db) as conn:
        db.set_profile_photo(conn, _photo(600), "jpeg")
    page = client.get("/tasks").text
    assert "/settings/profile-photo/image?size=56&amp;v=" in page or "/settings/profile-photo/image?size=56&v=" in page
    small = client.get("/settings/profile-photo/image?size=56&v=1")
    assert small.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(small.content)).size == (56, 56)
    whole = client.get("/settings/profile-photo/image?v=1")  # Settings shows the picture itself
    assert Image.open(io.BytesIO(whole.content)).size == (600, 600)
    assert client.get("/settings/profile-photo/image?size=9999&v=1").content == whole.content  # only the listed sizes are made


def test_every_sidebar_link_opens_its_page_without_a_redirect(client):  # noqa: F811
    import re

    page = client.get("/").text
    nav = "".join(re.findall(r"<nav\b.*?</nav>", page, re.S))
    links = sorted(set(re.findall(r'href="(/[^"#]*)"', nav)))
    assert "/tasks" in links and "/calendar/fourweek" in links
    moved = {link: got.status_code for link in links if (got := client.get(link, follow_redirects=False)).status_code != 200}
    assert moved == {}
