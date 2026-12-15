"""Weather lookup (plan section 8, step 3b). Owner: Saad.

PART 2 PLACEHOLDER: not built yet. Keep this exact signature (docs/contracts.md).
To build: Open-Meteo for Islamabad (33.68, 73.05), give up after 3 seconds, save
the last good answer with its time and return it (cached=True, age_min) with no
internet.
"""


def get_weather() -> dict:
    """Returns {"temp": float, "code": int, "desc": str, "time": str,
    "cached": bool, "age_min": float}. Raises only if there is no fresh answer
    and no saved one."""
    raise NotImplementedError("weather.get_weather() is built in Part 2")
