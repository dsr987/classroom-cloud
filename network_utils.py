from __future__ import annotations

import ipaddress
import socket

import psutil


def network_interfaces() -> list[dict[str, object]]:
    stats = psutil.net_if_stats()
    result: list[dict[str, object]] = []
    for name, addresses in psutil.net_if_addrs().items():
        ipv4: list[str] = []
        for address in addresses:
            if address.family != socket.AF_INET:
                continue
            try:
                parsed = ipaddress.ip_address(address.address)
            except ValueError:
                continue
            if parsed.is_loopback or parsed.is_link_local:
                continue
            ipv4.append(str(parsed))
        if not ipv4:
            continue
        lowered = name.casefold()
        is_wifi = any(token in lowered for token in ("wi-fi", "wifi", "wlan", "беспровод", "wireless"))
        adapter_stats = stats.get(name)
        result.append({
            "name": name,
            "addresses": sorted(set(ipv4)),
            "is_up": bool(adapter_stats and adapter_stats.isup),
            "is_wifi": is_wifi,
        })
    result.sort(key=lambda item: (not bool(item["is_wifi"]), not bool(item["is_up"]), str(item["name"]).casefold()))
    return result


def selected_addresses(interface_name: str | None = None) -> list[str]:
    interfaces = network_interfaces()
    if interface_name:
        for interface in interfaces:
            if interface["name"] == interface_name:
                return list(interface["addresses"])
        return []
    active = [item for item in interfaces if item["is_up"]]
    return [address for item in active for address in item["addresses"]]
