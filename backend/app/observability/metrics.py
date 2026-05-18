METRICS: dict[str, int] = {}


def increment(metric: str) -> None:
    METRICS[metric] = METRICS.get(metric, 0) + 1
