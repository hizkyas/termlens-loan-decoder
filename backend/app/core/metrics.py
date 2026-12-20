"""Thread-safe Prometheus text-format metrics collector (zero external dependencies)."""

from __future__ import annotations

import threading
from collections import defaultdict


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._http_requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self._http_latency_sum_ms: dict[str, float] = defaultdict(float)
        self._http_latency_count: dict[str, int] = defaultdict(int)

    def observe_http(self, method: str, path: str, status_code: int, duration_ms: float) -> None:
        # Collapse dynamic UUID segments for clean cardinality
        parts = [
            "{id}" if (len(p) == 36 and p.count("-") == 4) else p
            for p in path.split("/")
        ]
        norm_path = "/".join(parts) or "/"
        with self._lock:
            self._http_requests[(method, norm_path, status_code)] += 1
            self._http_latency_sum_ms[norm_path] += duration_ms
            self._http_latency_count[norm_path] += 1

    def render_prometheus(self) -> str:
        lines = [
            "# HELP termlens_http_requests_total Total HTTP requests processed",
            "# TYPE termlens_http_requests_total counter",
        ]
        with self._lock:
            for (method, path, code), count in sorted(self._http_requests.items()):
                lines.append(
                    f'termlens_http_requests_total{{method="{method}",path="{path}",status="{code}"}} {count}'
                )
            lines.extend(
                [
                    "# HELP termlens_http_request_duration_ms_sum Cumulative HTTP latency in milliseconds",
                    "# TYPE termlens_http_request_duration_ms_sum counter",
                ]
            )
            for path, total_ms in sorted(self._http_latency_sum_ms.items()):
                lines.append(
                    f'termlens_http_request_duration_ms_sum{{path="{path}"}} {total_ms:.2f}'
                )
                lines.append(
                    f'termlens_http_request_duration_ms_count{{path="{path}"}} {self._http_latency_count[path]}'
                )
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
