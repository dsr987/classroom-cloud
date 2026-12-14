from desktop_setup import load_settings, save_settings
from network_utils import selected_addresses


def test_settings_are_saved_and_loaded(tmp_path):
    settings = {"network_interface": "Wi-Fi", "setup_completed": True}
    save_settings(tmp_path, settings)
    assert load_settings(tmp_path) == settings


def test_missing_settings_returns_empty_dict(tmp_path):
    assert load_settings(tmp_path) == {}


def test_selected_addresses_prefers_chosen_adapter(monkeypatch):
    import network_utils

    monkeypatch.setattr(
        network_utils,
        "network_interfaces",
        lambda: [
            {"name": "Wi-Fi", "addresses": ["192.168.1.106"], "is_up": True, "is_wifi": True},
            {"name": "Ethernet", "addresses": ["10.0.0.5"], "is_up": True, "is_wifi": False},
        ],
    )
    assert selected_addresses("Wi-Fi") == ["192.168.1.106"]
    assert selected_addresses("Missing") == []
    assert selected_addresses() == ["192.168.1.106", "10.0.0.5"]
