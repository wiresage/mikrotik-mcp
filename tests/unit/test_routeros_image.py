import pytest

from tests.integration import test_mikrotik_user_integration as integration


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        (None, "evilfreelancer/docker-routeros:latest"),
        ("", "evilfreelancer/docker-routeros:latest"),
        ("local/routeros:7.25", "local/routeros:7.25"),
    ],
)
def test_integration_container_uses_compose_image_override(monkeypatch, override, expected):
    if override is None:
        monkeypatch.delenv("ROUTEROS_IMAGE", raising=False)
    else:
        monkeypatch.setenv("ROUTEROS_IMAGE", override)

    class ImageSelected(Exception):
        pass

    def check_image(image):
        assert image == expected
        raise ImageSelected

    monkeypatch.setattr(integration, "_docker_available", lambda: True)
    monkeypatch.setattr(integration, "DockerContainer", check_image)
    with pytest.raises(ImageSelected):
        next(integration.mikrotik_container.__wrapped__())
