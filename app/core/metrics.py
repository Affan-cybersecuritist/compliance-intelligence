import time
from typing import Dict, Any, Callable
from functools import wraps

class MetricsTracker:
    def __init__(self):
        self.metrics: Dict[str, Any] = {
            "document_parsing_time_ms": 0.0,
            "retrieval_latency_ms": 0.0,
            "llm_latency_ms": 0.0,
            "total_analysis_time_ms": 0.0,
            "evidence_verification_failures": 0,
        }
        
    def add_time(self, key: str, duration_ms: float):
        if key in self.metrics and isinstance(self.metrics[key], float):
            self.metrics[key] += duration_ms
        else:
            self.metrics[key] = duration_ms

    def increment(self, key: str, count: int = 1):
        if key in self.metrics and isinstance(self.metrics[key], int):
            self.metrics[key] += count
        else:
            self.metrics[key] = count

    def get_metrics(self) -> Dict[str, Any]:
        return self.metrics.copy()

def track_time(tracker: MetricsTracker, metric_key: str):
    """Decorator to track execution time of a synchronous or asynchronous function."""
    def decorator(func: Callable):
        if asyncio.iscoroutinefunction(func):
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                start = time.perf_counter()
                try:
                    return await func(*args, **kwargs)
                finally:
                    duration_ms = (time.perf_counter() - start) * 1000
                    tracker.add_time(metric_key, duration_ms)
            return async_wrapper
        else:
            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                start = time.perf_counter()
                try:
                    return func(*args, **kwargs)
                finally:
                    duration_ms = (time.perf_counter() - start) * 1000
                    tracker.add_time(metric_key, duration_ms)
            return sync_wrapper
    return decorator

import asyncio
