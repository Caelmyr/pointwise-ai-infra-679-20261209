"""Pulse interfaces for the optical coincidence bench."""

from .capture import Arrival, Capture, Trigger, channel, find, range_usage
from .contracts import MAX_EVENTS, MAX_TICK, RecordError, interval, name, tick
