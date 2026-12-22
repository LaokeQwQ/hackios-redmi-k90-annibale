#!/usr/bin/env python3
"""Create a deterministic WeatherKit-shaped fixture for offline UI testing when inputs are fixed.

This file deliberately contains no FairPlay token, signature, entitlement, or
network credential.  It is a host-side fixture for checking cache completeness
and widget rendering while the real WeatherKit authorization path is absent.
The generated data must not be copied into a production Weather container.
"""

import argparse
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path


SCHEMA = 1
UNAVAILABLE_PRODUCTS = ("airQuality", "weatherAlerts", "weatherChange", "dataNotice")


def _number(value, name, low, high):
    value = float(value)
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} is outside [{low}, {high}]")
    return value


def build_fixture(city, latitude, longitude, temperature, now):
    latitude = _number(latitude, "latitude", -90, 90)
    longitude = _number(longitude, "longitude", -180, 180)
    temperature = _number(temperature, "temperature", -100, 100)
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    now = now.astimezone(timezone.utc).replace(microsecond=0)
    hourly = []
    for index in range(24):
        stamp = now + timedelta(hours=index)
        hourly.append({
            "date": stamp.isoformat().replace("+00:00", "Z"),
            "temperatureC": round(temperature + math.sin(index / 3.0) * 1.5, 1),
            "condition": "clear" if index < 7 or index > 19 else "partlyCloudy",
        })
    daily = []
    for index in range(10):
        stamp = (now + timedelta(days=index)).date().isoformat()
        daily.append({
            "date": stamp,
            "lowC": round(temperature - 3.0 + index * 0.1, 1),
            "highC": round(temperature + 5.0 + index * 0.1, 1),
            "condition": "clear" if index % 3 else "partlyCloudy",
        })
    return {
        "schema": SCHEMA,
        "provenance": {"source": "offline-fixture", "network": False, "fairplay": "not-used"},
        "location": {"city": city, "latitude": latitude, "longitude": longitude},
        "currentWeather": {"temperatureC": temperature, "condition": "clear"},
        "hourlyForecast": hourly,
        "dailyForecast": daily,
        "products": {name: {"status": "unavailable"} for name in UNAVAILABLE_PRODUCTS},
    }


def validate_fixture(data):
    if data.get("schema") != SCHEMA:
        raise ValueError("unsupported fixture schema")
    provenance = data.get("provenance", {})
    if provenance != {"source": "offline-fixture", "network": False, "fairplay": "not-used"}:
        raise ValueError("fixture provenance is not offline-only")
    if len(data.get("hourlyForecast", [])) != 24 or len(data.get("dailyForecast", [])) != 10:
        raise ValueError("forecast lengths do not match the widget contract")
    products = data.get("products", {})
    for name in UNAVAILABLE_PRODUCTS:
        if products.get(name, {}).get("status") != "unavailable":
            raise ValueError(f"missing unavailable marker for {name}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--city", default="Offline Test City")
    parser.add_argument("--latitude", type=float, default=46.9480)
    parser.add_argument("--longitude", type=float, default=7.4474)
    parser.add_argument("--temperature", type=float, default=4.0, help="degrees Celsius")
    parser.add_argument("--now", help="UTC ISO-8601 timestamp; defaults to current UTC")
    args = parser.parse_args(argv)
    try:
        now = datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now else datetime.now(timezone.utc)
        data = build_fixture(args.city, args.latitude, args.longitude, args.temperature, now)
        validate_fixture(data)
    except (TypeError, ValueError) as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.name + ".new")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(json.dumps({"output": str(args.output), "schema": SCHEMA, "offline": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
