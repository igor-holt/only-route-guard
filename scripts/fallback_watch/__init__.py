"""Fallback Watch: recurring model-fallback monitoring.

Monthly re-run of a buyer's routing policy against a provider/model change
feed, with an alert when a workload loses its only permitted route.
Stdlib only. See README.md.
"""
from .engine import evaluate, diff_evaluations
from .intake import qualify
from .memo import render_memo
from .policy import load_policy, load_feed

__all__ = ["evaluate", "diff_evaluations", "qualify", "render_memo",
           "load_policy", "load_feed"]
__version__ = "0.1.0"
