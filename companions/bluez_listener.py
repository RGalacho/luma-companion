#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright (c) 2026 R. Galacho
# License GPLv3

"""
Bluetooth devices state listener
"""
import sys
import logging
import threading

import dbus
from gi.repository import GLib
from dbus.mainloop.glib import DBusGMainLoop

class BluezManagerEventListener(threading.Thread):
    def __init__(self, dbus_loop=DBusGMainLoop(set_as_default=True), run_daemon_mode=False, bt_action_callback=None):
        self.logger = logging.getLogger(self.__class__.__name__)
        dbus.mainloop.glib.threads_init()
        self.main_loop = dbus_loop
        self.loop = GLib.MainLoop() # GLib.MainLoop.new(None, False)
        super(BluezManagerEventListener, self).__init__(daemon=run_daemon_mode)
        try:
            self.system_bus = dbus.SystemBus(mainloop=self.main_loop)
        except Exception as ex:
            self.logger.error("Unable to get the system dbus: '{0}'. Exiting. Is dbus running?".format(ex.message))
            sys.exit(1)
        self.bt_action_callback = bt_action_callback
        self.receiver_args, self.receiver_kwargs = None, None

    def setup(self):
        self.logger.debug("Setting up listeners...")

        self.receiver_args = (self.on_bt_device_property_changed,)
        self.receiver_kwargs = dict(bus_name="org.bluez",
                                    signal_name="PropertiesChanged",
                                    # callback arguments
                                    path_keyword="path", interface_keyword="interface")

        self.system_bus.add_signal_receiver(*self.receiver_args, **self.receiver_kwargs)

    def on_bt_device_property_changed(self, iface, changed_props, invalidated_props, path=None, interface=None):
        self.logger.debug("PropertyChange event detected. Processing...")
        if iface != "org.bluez.Device1":
           return

        device = dbus.Interface(self.system_bus.get_object("org.bluez", path), "org.freedesktop.DBus.Properties")
        properties = device.GetAll("org.bluez.Device1")

        if "Connected" in changed_props:
            action = "connected" if properties["Connected"] else "disconnected"
            self.logger.debug(f"The device {properties["Alias"]} [{properties["Address"]}] is {action}. Invoking callback... ")

            if self.bt_action_callback:
                self.bt_action_callback(bt_device=properties["Alias"], action=action)


        return

    def run(self):
        self.logger.debug("Starting BT event loop.")
        self.loop.run()

    def shutdown(self):
        self.logger.debug("Stopping BT event loop.")
        self.system_bus.remove_signal_receiver(*self.receiver_args, **self.receiver_kwargs)
        self.loop.quit()
