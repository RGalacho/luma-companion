#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright (c) 2026 R. Galacho
# License GPLv3

"""
Luma core class helpers
"""
import time
import PIL
import logging
from luma.core.render import canvas

class MultilineTextBoxedImage():
    def __init__(self, device, text, font):
        with canvas(device) as draw:
            left, top, right, bottom = draw.multiline_textbbox((0, 0), text, font)
            w, h = right - left + 1, bottom - top + 2

        self.image = PIL.Image.new(device.mode, (w, h))
        draw = PIL.ImageDraw.Draw(self.image)
        draw.multiline_text((0, 0), text, font=font, fill="white")
        del draw
        self.width = w
        self.height = h


class Scroller(object):
    WAIT_SCROLL = 1
    SCROLLING = 2
    SCROLLING_BCK = 3

    def __init__(self, image_composition, rendered_image, scroll_delay):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.image_composition = image_composition
        self.speed = 1
        self.image_x_pos = 0
        self.rendered_image = rendered_image
        self.image_composition.add_image(rendered_image)
        self.max_pos = rendered_image.width - image_composition().width
        self.min_pos = 0
        self.delay = scroll_delay
        self.ticks = 0
        self.state = self.WAIT_SCROLL
        self.render()
        self.cycles = 0
        self.must_scroll = self.max_pos > 0

    def __del__(self):
        self.image_composition.remove_image(self.rendered_image)

    def tick(self):
        # Sequence: wait - scroll - wait
        if self.state == self.WAIT_SCROLL:
            if not self.is_waiting():

                self.state = self.SCROLLING
                if self.image_x_pos >= self.max_pos:
                    self.state = self.SCROLLING_BCK
                    # self.logger.debug("WAIT_SCROLL -> SCROLLING_BCK")
                else:
                    self.state = self.SCROLLING
                    # self.logger.debug("WAIT_SCROLL -> SCROLLING")

        elif self.state == self.SCROLLING:
            if self.image_x_pos < self.max_pos:
                if self.must_scroll:
                    self.render()
                    self.image_x_pos += self.speed
                    # self.logger.debug(f"Img x pos : {self.image_x_pos}")
            else:
                self.cycles += 1
                self.state = self.WAIT_SCROLL
                # self.logger.debug("SCROLLING -> WAIT_SCROLL")

        elif self.state == self.SCROLLING_BCK:
            if self.image_x_pos > self.min_pos:
                if self.must_scroll:
                    self.render()
                    self.image_x_pos -= self.speed
                    # self.logger.debug(f"Img x pos : {self.image_x_pos}")
            else:
                self.cycles += 1
                self.state = self.WAIT_SCROLL
                # self.logger.debug("SCROLLING_BCK -> WAIT_SCROLL")

    def render(self):
        self.rendered_image.offset = (self.image_x_pos, 0)

    def is_waiting(self):
        # self.logger.debug(f"ticks: {self.ticks} cycles: {self.cycles}")
        self.ticks += 1
        if self.ticks > self.delay:
            self.ticks = 0
            return False
        return True

    def get_cycles(self):
        return self.cycles
