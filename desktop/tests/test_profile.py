"""Secretary greets you by your Curo profile: the name and avatar come from /api/v1/profile and stay for offline."""

from curo_desktop import profile


class Api:
    def __init__(self, name="Istvan", avatar="v1"):
        self.t, self.answer, self.calls = self, {"name": name, "avatar": avatar}, []

    def request(self, method, path, query=None):
        self.calls.append(path)
        return dict(self.answer) if path == "/api/v1/profile" else b"\x89PNG picture"


def test_the_profile_is_kept_with_its_picture_and_asked_again_only_when_it_changes():
    assert profile.kept() == {}
    api = Api()
    assert profile.refresh(api) == {"name": "Istvan", "avatar": "v1"}
    assert profile.kept()["name"] == "Istvan" and profile.avatar_path("v1").read_bytes() == b"\x89PNG picture"
    api.calls.clear()
    assert profile.refresh(api) == {} and api.calls == ["/api/v1/profile"], "the same picture isn't fetched twice"
    api.answer["avatar"] = "v2"
    assert profile.refresh(api)["avatar"] == "v2" and not profile.avatar_path("v1").exists()
