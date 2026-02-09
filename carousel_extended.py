#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright (c) 2026 R. Galacho
# License GPLv3

"""
System monitor carousel and event triggers

Based on carousel by @rm-hull
https://github.com/rm-hull/luma.examples/blob/e31accd2819f2907f4c92e6281853f5192a987af/examples/carousel.py
"""

import threading
import psutil
import logging
import signal
import sys

from pathlib import Path
from PIL import Image, ImageSequence, ImageDraw
from PIL._typing import Coords
from luma.core.sprite_system import framerate_regulator

from hotspot.demo_opts import get_device
from luma.core.render import canvas
from luma.core.virtual import viewport, snapshot
from luma.core.image_composition import ImageComposition, ComposableImage

from hotspot import memory, uptime, cpu_load, clock, network, disk
from hotspot.common import tiny_fontx12

from companions.bluez_listener import BluezManagerEventListener
from companions.network_listener import NetworkManagerEventListener, NMActiveConnectionState
from companions.mpd_listener import MPDManagerEventListener

from helpers.luma_helpers import MultilineTextBoxedImage, Scroller

WIDGET_PAUSE_RANGE = 20
EVENT_PAUSE_RANGE = 15
BT_CONNECT_GIF = "bt-connected.gif"
BT_DISCONNECT_GIF = "bt-disconnected.gif"
NET_CONNECTED_GIF = "wf-connected.gif"
NET_DISCONNECT_GIF = "wf-disconnected.gif"


class LCDCarousel(object):
    def __init__(self, device=None):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.device=device
        self.widget_height, self.widget_width, self.widgets = self.configure_carousel()
        self.iteration_lock = threading.Lock()
        self.clear_device()

    @staticmethod
    def position(max_pos):
        forwards = range(0, max_pos)
        backwards = range(max_pos, 0, -1)
        while True:
            for x in forwards:
                yield x
            for x in backwards:
                yield x

    @staticmethod
    def intersect(a, b):
        return list(set(a) & set(b))

    @staticmethod
    def first(iterable, default=None):
        if iterable:
            for item in iterable:
                return item
        return default

    def clear_device(self):
        self.device.clear()

    def configure_carousel(self):
        if self.device.rotate in (0, 2):
            # Horizontal
            widget_width = self.device.width // 2
            widget_height = self.device.height
        else:
            # Vertical
            widget_width = self.device.width
            widget_height = self.device.height // 2

        utime = snapshot(widget_width, widget_height, uptime.render, interval=5.0)
        mem = snapshot(widget_width, widget_height, memory.render, interval=5.0)
        dsk = snapshot(widget_width, widget_height, disk.render, interval=5.0)
        cpuload = snapshot(widget_width, widget_height, cpu_load.render, interval=1)
        clk = snapshot(widget_width, widget_height, clock.render, interval=1.0)

        network_ifs = psutil.net_if_stats().keys()
        wlan = self.first(self.intersect(network_ifs, ["wlan0", "wl0"]), "wlan0")
        eth = self.first(self.intersect(network_ifs, ["eth0", "en0"]), "eth0")
        lo = self.first(self.intersect(network_ifs, ["lo", "lo0"]), "lo")

        net_wlan = snapshot(widget_width, widget_height, network.stats(wlan), interval=5.0)
        net_eth = snapshot(widget_width, widget_height, network.stats(eth), interval=5.0)
        net_lo = snapshot(widget_width, widget_height, network.stats(lo), interval=5.0)

        return widget_height, widget_width, [cpuload, utime, clk, net_wlan, net_eth, net_lo, mem, dsk]

    def pause_every(self, interval, generator):
        try:
            while True:
                # Pausing iteration during event callback
                with self.iteration_lock:
                    x = next(generator)
                    if x % interval == 0:
                        for _ in range(WIDGET_PAUSE_RANGE):
                            yield x
                    else:
                        yield x
        except StopIteration:
            pass

    def render_rectangle(self, xy: Coords, outline, fill):
        with canvas(self.device) as draw:
            draw.rectangle(xy, outline, fill)

    def render_hscroll_text(self, text, font):
        image_composition = ImageComposition(self.device)
        ci_song = ComposableImage(MultilineTextBoxedImage(self.device, text, font).image, position=(0, 20))
        song = Scroller(image_composition, ci_song, 10)
        cycles = 0
        self.render_rectangle(self.device.bounding_box, "black", "black")

        while cycles < 2:
            song.tick()
            cycles = song.get_cycles()

            with canvas(self.device, background=image_composition()) as draw:
                image_composition.refresh()
        del song

    def render_gif_and_text(self, text, gif_img):
        regulator = framerate_regulator(fps=10)
        img_path = str(Path(__file__).resolve().parent.joinpath('images', gif_img))
        gif_img = Image.open(img_path)
        size = [min(*self.device.size)] * 2
        posn = ((self.device.width - size[0]) // 2, self.device.height - size[1])
        self.logger.debug(f"img: {img_path}")
        self.logger.debug(f"size: {size} / widget: [{self.device.width}, {self.device.height}] / posn: {posn}")

        for frame in ImageSequence.Iterator(gif_img):
            with regulator:
                background = Image.new("RGB", self.device.size, "black")
                background.paste(frame.resize(size, resample=Image.LANCZOS), posn)
                draw = ImageDraw.Draw(background) # tiny_font
                draw.text(xy=(0, 0), text=f"{text}", font=tiny_fontx12, fill="yellow")
                self.device.display(background.convert(self.device.mode))

    def bt_connection_changed(self, bt_device, action):
        self.logger.debug("Running BT callback actions...")
        with self.iteration_lock:
            gif_img = BT_CONNECT_GIF if "connected" == action else BT_DISCONNECT_GIF
            self.render_gif_and_text(bt_device, gif_img)

        self.logger.debug(f"Catched state {action} for BT device {bt_device}")

    def network_connection_changed(self, status, reason, connection_details):
        self.logger.debug("Running Network callback actions...")
        gif_img = None
        detail_text = f"{str(connection_details['id'])} ({str(connection_details['iface'])})"
        with self.iteration_lock:
            gif_img = NET_CONNECTED_GIF if status == NMActiveConnectionState.ACTIVE_CONNECTION_STATE_ACTIVATED else None

            if status == NMActiveConnectionState.ACTIVE_CONNECTION_STATE_DEACTIVATED:
                gif_img = NET_DISCONNECT_GIF

            if gif_img:
                self.render_gif_and_text(detail_text, gif_img)

        self.logger.debug(f"Catched connection [{detail_text}] state {status} ({gif_img}) with reason {reason}: {reason.description}")

    def mpd_player_state_changed(self, song, title, artist):
        self.logger.debug("Running MPD callback actions...")
        with self.iteration_lock:
            self.render_hscroll_text(f"{title}\n{artist}", tiny_fontx12, )

        self.logger.debug(f"Catched new event playing on MPD service: {artist} - {title}")

    def main_loop(self):
        self.logger.debug("Starting LCD loop.")

        if self.device.rotate in (0, 2):
            virtual = viewport(self.device, width=self.widget_width * len(self.widgets), height=self.widget_height)
            for i, widget in enumerate(self.widgets):
                virtual.add_hotspot(widget, (i * self.widget_width, 0))

            for x in self.pause_every(self.widget_width, self.position(self.widget_width * (len(self.widgets) - 2))):
                virtual.set_position((x, 0))

        else:
            virtual = viewport(self.device, width=self.widget_width, height=self.widget_height * len(self.widgets))
            for i, widget in enumerate(self.widgets):
                virtual.add_hotspot(widget, (0, i * self.widget_height))

            for y in self.pause_every(self.widget_height, self.position(self.widget_height * (len(self.widgets) - 2))):
                virtual.set_position((0, y))


def setup_logging():
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)-5s] %(name)s: %(message)s", datefmt="%Y-%m-%dT%H:%M:%S%z"))
    logging.addLevelName(logging.WARNING, "WARN")
    logging.getLogger().addHandler(console)
    #logging.getLogger().setLevel(logging.DEBUG)
    logging.getLogger().setLevel(logging.ERROR)


def stop_loop_signal_handler(signum, frame):
    global lcd_carousel, mpd_listener, network_listener, bluetooth_listener
    sys.stderr.write(f"\n{signal.strsignal(signum)} received, shutting down...\n")
    lcd_carousel.clear_device()
    mpd_listener.shutdown()
    network_listener.shutdown()
    bluetooth_listener.shutdown()


if __name__ == "__main__":
    setup_logging()

    lcd_carousel = LCDCarousel(device=get_device())
    bluetooth_listener = BluezManagerEventListener(run_daemon_mode=True,
                                                   bt_action_callback=lcd_carousel.bt_connection_changed)
    network_listener = NetworkManagerEventListener(dbus_loop= bluetooth_listener.main_loop, run_daemon_mode=True,
                                                   network_action_callback=lcd_carousel.network_connection_changed)
    mpd_listener = MPDManagerEventListener(run_daemon_mode=True, mpd_event_callback=lcd_carousel.mpd_player_state_changed)

    # Sigterm handlers
    signal.signal(signal.SIGINT, stop_loop_signal_handler)
    signal.signal(signal.SIGTERM, stop_loop_signal_handler)
    signal.signal(signal.SIGHUP, stop_loop_signal_handler)

    bluetooth_listener.setup()
    bluetooth_listener.start()

    network_listener.setup()
    network_listener.start()

    mpd_listener.setup()
    mpd_listener.start()

    lcd_carousel.main_loop()
