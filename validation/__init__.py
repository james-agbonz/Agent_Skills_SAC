"""
Third-party validation layer.

Validates agent decisions against Prometheus alerting rules as a secondary
ground truth, independent of the internal deterministic baseline.
"""

from .prometheus_validator import PrometheusValidator

__all__ = ["PrometheusValidator"]
