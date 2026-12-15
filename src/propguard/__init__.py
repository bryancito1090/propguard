"""Deterministic pre-trade risk guardrails for prop-firm traders and LLM agents."""

from propguard.engine import evaluate
from propguard.models import Account, Decision, Instrument, NewsEvent, Proposal, Quote, Rules, SessionWindow
from propguard.presets import available as available_presets, load as load_preset

__all__ = ["evaluate", "load_preset", "available_presets", "Account", "Decision", "Instrument", "NewsEvent",
           "Proposal", "Quote", "Rules", "SessionWindow"]
__version__ = "0.1.0"
