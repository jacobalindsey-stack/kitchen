#!/usr/bin/env python3
"""
Fetch the forecast for the kitchen clock and write weather.json.

Runs hourly on GitHub Actions (see .github/workflows/weather.yml).
Data: Open-Meteo (https://open-meteo.com), free, no API key.
Location is Charleston, SC (29403), rounded to about 10 km.

Usage:  python3 tools/weather.py weather.json [saved_response.json]
"""
import json
import sys
import urllib.request

LAT, LON = 32.8, -80.0
TZ = "America/New_York"
URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=%s&longitude=%s"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
    "&hourly=precipitation_probability,weather_code,cloud_cover"
    "&current=temperature_2m,weather_code,cloud_cover"
    "&temperature_unit=fahrenheit&timezone=%s&forecast_days=3"
) % (LAT, LON, TZ)

SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 48: "fog"}
STORM = {95, 96, 99}
SNOW = set(range(71, 78)) | {85, 86}
SHOWER = {80, 81, 82}
DRIZZLE = set(range(51, 58))
WET = DRIZZLE | set(range(61, 68)) | SHOWER | STORM | SNOW


def hour_label(h):
    h = min(h, 23)
    if h == 0:
        return "midnight"
    if h == 12:
        return "noon"
    return "%d%s" % (h % 12, "am" if h < 12 else "pm")


def kind_of(codes):
    codes = [c for c in codes if c in WET]
    if not codes:
        return "rain"
    if any(c in STORM for c in codes):
        return "storms"
    if any(c in SNOW for c in codes):
        return "snow"
    if any(c in SHOWER for c in codes):
        return "showers"
    if all(c in DRIZZLE for c in codes):
        return "drizzle"
    return "rain"


def sky_word(clouds, night):
    avg = sum(clouds) / float(len(clouds))
    if avg < 15:
        return "clear" if night else "sunny"
    if avg < 35:
        return "mostly clear" if night else "mostly sunny"
    if avg < 70:
        return "partly cloudy"
    return "cloudy"


def summarize(date, from_hour, hourly, day_code, pop_max):
    """A few words for one day: 'rain after 2pm', 'sunny', '40% showers'."""
    hrs = []
    for t, p, c, cl in zip(hourly["time"], hourly["precipitation_probability"],
                           hourly["weather_code"], hourly["cloud_cover"]):
        if t.startswith(date):
            hrs.append((int(t[11:13]), p or 0, c, cl or 0))
    waking = [x for x in hrs if max(7, from_hour) <= x[0] <= 22]
    wet = [x for x in waking if x[1] >= 50]
    if wet:
        kind = kind_of([x[2] for x in wet] + [day_code])
        first, last = wet[0][0], wet[-1][0]
        if len(wet) >= 10:
            return "%s all day" % kind
        if first <= max(8, from_hour) and last < 20:
            return "%s until %s" % (kind, hour_label(last + 1))
        return "%s after %s" % (kind, hour_label(first))
    rest_max = max([x[1] for x in waking] or [0])
    if rest_max >= 30:
        return "%d%% %s" % (int(round(rest_max / 10.0) * 10), kind_of([x[2] for x in waking] + [day_code]))
    fog = [x[0] for x in waking if x[2] in (45, 48)]
    if len(fog) >= 2:
        return "morning fog" if max(fog) < 11 else "fog"
    # the daily code is the worst hour of the day, so judge the sky from daytime cloud cover
    day = [x[3] for x in hrs if max(8, from_hour) <= x[0] <= 17]
    if day:
        return sky_word(day, False)
    night = [x[3] for x in waking] or [0]
    return sky_word(night, True)


def build(data):
    cur = data["current"]
    now_t = cur["time"]                      # local, e.g. 2026-12-19T21:00
    today, now_h = now_t[:10], int(now_t[11:13])
    daily, hourly = data["daily"], data["hourly"]
    days = []
    for i, date in enumerate(daily["time"]):
        days.append({
            "date": date,
            "hi": int(round(daily["temperature_2m_max"][i])),
            "lo": int(round(daily["temperature_2m_min"][i])),
            "note": summarize(date, now_h if date == today else 0, hourly,
                              daily["weather_code"][i], daily["precipitation_probability_max"][i]),
        })
    hours = [[t[:13], c, p, w] for t, c, p, w in zip(
        hourly["time"], hourly["cloud_cover"], hourly["precipitation_probability"], hourly["weather_code"])]
    return {
        "updated": now_t,
        "now": {"temp": int(round(cur["temperature_2m"])), "code": cur["weather_code"], "cloud": cur["cloud_cover"]},
        "days": days,
        "hours": hours,
    }


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "weather.json"
    if len(sys.argv) > 2:
        with open(sys.argv[2]) as f:
            data = json.load(f)
    else:
        req = urllib.request.Request(URL, headers={"User-Agent": "kitchen-clock (github.com/jacobalindsey-stack/kitchen)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    result = build(data)
    with open(out, "w") as f:
        json.dump(result, f, separators=(",", ":"))
    for d in result["days"]:
        print(d["date"], "%d/%d" % (d["hi"], d["lo"]), d["note"])


if __name__ == "__main__":
    main()
