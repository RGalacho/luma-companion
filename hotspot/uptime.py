#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright (c) 2014-2022 Richard Hull and contributors
# MIT License

from datetime import datetime
import psutil
from hotspot.common import title_text, right_text

MIN = 60
HOUR = 3600
DAY = 86400

def render(draw, width, height):
    boot_time = datetime.fromtimestamp(psutil.boot_time())
    elapsed = (datetime.now() - boot_time)
    margin = 1
    uptime_days = f"{elapsed.days}d"
    uptime_time = f"{int((elapsed.total_seconds() % DAY) / HOUR):02d}:{int((elapsed.total_seconds() % HOUR) / MIN):02d}:{int(elapsed.seconds % MIN):02d}"
    title_text(draw, margin, width, "Uptime")
    right_text(draw, 20, width, margin, text=uptime_days)
    right_text(draw, 32, width, margin, text=uptime_time)
