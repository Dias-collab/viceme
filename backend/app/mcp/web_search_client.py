from __future__ import annotations

import re
from html import unescape

import requests


CITY_SLUGS = {
    "almaty": "almaty",
    "алматы": "almaty",
    "astana": "astana",
    "астана": "astana",
}
SXODIM_BASE_URL = "https://sxodim.com"
SXODIM_SOURCE = "sxodim.com / Давай сходим"


def search_web(query: str) -> list[dict[str, str]]:
    return [
        {
            "title": "Mock search result",
            "url": "https://example.com",
            "snippet": query,
            "source": "mock_web_search",
        }
    ]


def search_city_activities(city: str, goal: str, weather: dict, limit: int = 5) -> list[dict[str, str]]:
    city_slug = _city_slug(city)
    try:
        html = _fetch_sxodim_city_page(city_slug)
        activities = _extract_sxodim_activities(
            html,
            city_slug=city_slug,
            goal=goal,
            weather=weather,
            limit=limit,
        )
    except requests.RequestException:
        activities = []

    if activities:
        return activities
    return _fallback_activities(city=city, goal=goal, weather=weather)[:limit]


def _fetch_sxodim_city_page(city_slug: str) -> str:
    response = requests.get(
        f"{SXODIM_BASE_URL}/{city_slug}",
        timeout=5,
        headers={"User-Agent": "ViceMe capstone backend/0.1"},
    )
    response.raise_for_status()
    return response.text


def _extract_sxodim_activities(
    html: str,
    city_slug: str,
    goal: str,
    weather: dict,
    limit: int,
) -> list[dict[str, str]]:
    text = _strip_html(html)
    event_titles = _candidate_titles(text)
    preferred_type = _preferred_activity_type(goal=goal, weather=weather)
    activities = []
    for title in event_titles:
        activity_type = _classify_activity(title, preferred_type)
        if _is_relevant(title, goal, activity_type, preferred_type):
            activities.append(
                {
                    "title": title,
                    "type": activity_type,
                    "reason": _reason(goal=goal, weather=weather, activity_type=activity_type),
                    "source": SXODIM_SOURCE,
                    "url": f"{SXODIM_BASE_URL}/{city_slug}",
                }
            )
        if len(activities) >= limit:
            break
    return activities


def _strip_html(html: str) -> str:
    without_scripts = re.sub(r"<(script|style).*?</\1>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", "\n", without_scripts)
    return unescape(re.sub(r"\n+", "\n", text)).strip()


def _candidate_titles(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    ignored = {
        "image",
        "билеты",
        "алматы",
        "астана",
        "русский",
        "english",
        "қазақша",
        "загрузка",
        "все",
        "май",
        "июнь",
        "июль",
        "август",
    }
    titles = []
    for line in lines:
        normalized = line.lower()
        if normalized in ignored or len(line) < 4:
            continue
        if re.search(r"\d+\s*(тенге|₸|мая|июня|июля|августа|сентября)", normalized):
            continue
        markers = [
            "концерт",
            "фестиваль",
            "выстав",
            "театр",
            "stand",
            "кино",
            "лекц",
            "study",
            "library",
        ]
        if any(word in normalized for word in markers) and line not in titles:
            titles.append(line)
    return titles


def _preferred_activity_type(goal: str, weather: dict) -> str:
    condition = str(weather.get("condition", "")).lower()
    if condition in {"rain", "snow", "storm"}:
        return "indoor"
    if any(term in goal.lower() for term in ["walk", "run", "outdoor", "спорт", "прогул"]):
        return "outdoor"
    return "indoor"


def _classify_activity(title: str, preferred_type: str) -> str:
    indoor_markers = [
        "library",
        "study",
        "театр",
        "кино",
        "stand",
        "концерт",
        "выстав",
        "лекц",
        "зал",
        "club",
    ]
    outdoor_markers = ["open air", "стадион", "парк", "туризм", "прогул", "забег"]
    normalized = title.lower()
    if any(marker in normalized for marker in outdoor_markers):
        return "outdoor"
    if any(marker in normalized for marker in indoor_markers):
        return "indoor"
    return preferred_type


def _is_relevant(title: str, goal: str, activity_type: str, preferred_type: str) -> bool:
    goal_terms = {term for term in re.findall(r"[a-zа-яё0-9]+", goal.lower()) if len(term) > 3}
    title_terms = set(re.findall(r"[a-zа-яё0-9]+", title.lower()))
    return activity_type == preferred_type or bool(goal_terms.intersection(title_terms))


def _reason(goal: str, weather: dict, activity_type: str) -> str:
    condition = weather.get("condition", "unknown")
    if activity_type == "indoor" and condition in {"rain", "snow", "storm"}:
        return f"Fits {goal or 'user'} goal and {condition} weather"
    return f"Fits {goal or 'user'} goal and current city context"


def _fallback_activities(city: str, goal: str, weather: dict) -> list[dict[str, str]]:
    preferred_type = _preferred_activity_type(goal=goal, weather=weather)
    return [
        {
            "title": "Library study room",
            "type": "indoor",
            "reason": _reason(goal=goal, weather=weather, activity_type="indoor"),
            "source": "mock_web_search",
            "url": "mock://city-activities/library-study-room",
        },
        {
            "title": f"Indoor recovery option in {city.title()}",
            "type": preferred_type,
            "reason": _reason(goal=goal, weather=weather, activity_type=preferred_type),
            "source": "mock_web_search",
            "url": "mock://city-activities/indoor-recovery",
        },
    ]


def _city_slug(city: str) -> str:
    return CITY_SLUGS.get(city.strip().lower(), city.strip().lower().replace(" ", "-") or "almaty")
