#!/usr/bin/env python3
"""
Schedule management for the VLC playlist controller

The schedule config looks like:
    "schedule": {
        "videos": ["video1.mp4", "video2.mp4"],
        "start": "17:30",
        "end": "22:00"
    }

Within the window the listed videos play in order and loop back to the
first when the last one ends. Outside the window the configured
default video plays. Times are interpreted in the system's local
timezone; overnight windows (end <= start) wrap past midnight.
"""
import logging
from datetime import datetime, time
from typing import Dict, List, Optional

from munch import DefaultMunch

class ScheduleManager:
    def __init__(self, config: DefaultMunch):
        self.config = config
        self.current_index = -1 # NOTE: incremented by one on first invocation of next_video()
        self.default_video = config.player.default_video
        self.videos: List[str] = config.schedule.videos
        self.start_time = self.parse_hhmm(config.schedule.start)
        self.end_time = self.parse_hhmm(config.schedule.end)
        self.logger = logging.getLogger(self.__class__.__name__)

    def is_default(self) -> bool:
        if self.current_index < 0:
            return True
        if self.videos[self.current_index] == self.default_video:
            return True
        return False

    @staticmethod
    def parse_hhmm(value: Optional[str]) -> Optional[time]:
        """Parse an 'HH:MM' string; returns None when absent or invalid"""
        if not value:
            return None
        try:
            hours, minutes = str(value).split(':')
            return time(int(hours), int(minutes))
        except (ValueError, TypeError):
            return None

    @staticmethod
    def local_time(dt: datetime) -> time:
        """dt's time-of-day in the system's local timezone

        Naive datetimes are already local and used as-is; aware
        datetimes are converted to local time.
        """
        if dt.tzinfo is None:
            return dt.time()
        return dt.astimezone().time()

    def in_window(self, start_time: time =None, end_time: time =None) -> bool:
        """Whether now falls inside the schedule's start/end window"""
        t = datetime.now().time()
        start_time = start_time or self.start_time
        end_time = end_time or self.end_time
        result = False
        if start_time <= end_time:
            result = start_time <= t < end_time
        else:
            result = t >= start_time or t < end_time
        return result

    def get_current_video(self, dt: datetime) -> Optional[str]:
        """Video that should be playing at dt, cycling through self.videos by index"""
        current_index = self.current_index
        result = self.default_video
        if self.in_window(dt) and self.videos:
            result = self.videos[current_index if current_index >= 0 else 0]
        return result

    def next_video(self, dt: datetime) -> Optional[str]:
        """The video that follows current_video in the list (wrapping around)"""
        result = self.default_video
        if self.in_window(dt) and self.videos:
            self.current_index = (self.current_index + 1) % len(self.videos)
            result = self.videos[self.current_index]
        return result
