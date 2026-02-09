#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright (c) 2026 R. Galacho
# License GPLv3

"""
MPD song changing  listener
"""
import sys
import logging

from mpd import MPDClient, ConnectionError
from threading import Thread

class MPDManagerEventListener(MPDClient, Thread):
    def __init__(self, mpd_host='localhost', mpd_port=6600, mpd_pwd=None, run_daemon_mode=False, mpd_event_callback=None, client_timeout=20):
        self.logger = logging.getLogger(self.__class__.__name__)
        # super(MPDManagerEventListener, self).__init__(daemon=run_daemon_mode)
        Thread.__init__(self, daemon=run_daemon_mode)
        MPDClient.__init__(self)
        self.current_song = None
        self.client_timeout = client_timeout
        self.mpd_event_callback = mpd_event_callback
        self.host = mpd_host
        self.port = mpd_port
        self.pwd = mpd_pwd



    def connect(self, **kwargs):
        """Overriding explicitly MPDClient.connect()"""
        try:
            super().connect(host=self.host, port=self.port)
            if hasattr(self, 'pwd') and self.pwd:
                self.password(self.pwd)
        except ConnectionError as err:
            # Catch socket error
            self.logger.error('Failed to connect to mpd: %s', err)
            sys.exit(42)


    def setup(self):
        self.connect()


    def monitor_mpd_changes(self):
        while True:
            try:
                self.idle('player')  # wait for 'player' events blocking/timeout on read, it only block it's own thread
                # Checking if we are closing connection...
                if self._rbfile is not None:
                    status = self.status()

                    if status['state'] == 'play':
                        song = self.currentsong()

                        # Check if the song has actually changed
                        if song != self.current_song:
                            self.current_song = song
                            title = song.get('title', 'Unknown Title')
                            artist = song.get('artist', 'Unknown Artist')
                            self.mpd_event_callback(self.current_song, title, artist)
            except TimeoutError as err:
                self.logger.debug('Nothing occured the last %ss', self.socket_timeout)


    def run(self):
        self.logger.debug("Starting MPD event loop.")
        self.monitor_mpd_changes()

    def shutdown(self):
        self.logger.debug("Stopping MPD event loop.")
        try:
            self.disconnect()
        except ConnectionError as err:
            self.logger.error(err)

