#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright (c) 2026 R. Galacho
# License GPLv3

"""
Network devices state listener

Form more info see@
https://dbus.freedesktop.org/doc/dbus-python/tutorial.html#receiving-signals
https://developer.gnome.org/NetworkManager/stable/nm-dbus-types.html
https://dbus.freedesktop.org/doc/dbus-specification.html
"""

import sys
import logging
import threading
from typing import Any

import dbus
from enum import Enum
from gi.repository import GLib
from dbus.mainloop.glib import DBusGMainLoop

class NMActiveConnectionState(Enum):
    ACTIVE_CONNECTION_STATE_UNKNOWN="0", "The state of the connection is unknown"
    ACTIVE_CONNECTION_STATE_ACTIVATING="1", "A network connection is being prepared"
    ACTIVE_CONNECTION_STATE_ACTIVATED="2", "There is a connection to the network"
    ACTIVE_CONNECTION_STATE_DEACTIVATING="3", "The network connection is being torn down and cleaned up"
    ACTIVE_CONNECTION_STATE_DEACTIVATED="4", "The network connection is disconnected and will be removed"

    def __new__(cls, value, description):
        obj = object.__new__(cls)
        obj._value_ = value
        obj.description = description
        return obj

    @classmethod
    def _missing_(cls, value):
        value = value.lower()
        for member in cls:
            if member.value == value:
                return member
        return NMActiveConnectionState.ACTIVE_CONNECTION_STATE_UNKNOWN


class NMActiveConnectionStateReason(Enum):
    def __new__(cls, value, description):
        obj = object.__new__(cls)
        obj._value_ = value
        obj.description = description
        return obj

    @classmethod
    def _missing_(cls, value):
        value = value.lower()
        for member in cls:
            if member.value == value:
                return member
        return NMActiveConnectionStateReason.NM_ACTIVE_CONNECTION_STATE_REASON_UNKNOWN

    NM_ACTIVE_CONNECTION_STATE_REASON_UNKNOWN="0", "The reason for the active connection state change is unknown."
    NM_ACTIVE_CONNECTION_STATE_REASON_NONE="1", "No reason was given for the active connection state change."
    NM_ACTIVE_CONNECTION_STATE_REASON_USER_DISCONNECTED="2", "The active connection changed state because the user disconnected it."
    NM_ACTIVE_CONNECTION_STATE_REASON_DEVICE_DISCONNECTED="3", "The active connection changed state because the device it was using was disconnected."
    NM_ACTIVE_CONNECTION_STATE_REASON_SERVICE_STOPPED="4", "The service providing the VPN connection was stopped."
    NM_ACTIVE_CONNECTION_STATE_REASON_IP_CONFIG_INVALID="5", "The IP config of the active connection was invalid."
    NM_ACTIVE_CONNECTION_STATE_REASON_CONNECT_TIMEOUT="6", "The connection attempt to the VPN service timed out."
    NM_ACTIVE_CONNECTION_STATE_REASON_SERVICE_START_TIMEOUT="7", "A timeout occurred while starting the service providing the VPN connection."
    NM_ACTIVE_CONNECTION_STATE_REASON_SERVICE_START_FAILED="8", "Starting the service providing the VPN connection failed."
    NM_ACTIVE_CONNECTION_STATE_REASON_NO_SECRETS="9", "Necessary secrets for the connection were not provided."
    NM_ACTIVE_CONNECTION_STATE_REASON_LOGIN_FAILED="10", "Authentication to the server failed."
    NM_ACTIVE_CONNECTION_STATE_REASON_CONNECTION_REMOVED="11", "The connection was deleted from settings."
    NM_ACTIVE_CONNECTION_STATE_REASON_DEPENDENCY_FAILED="12", "Master connection of this connection failed to activate."
    NM_ACTIVE_CONNECTION_STATE_REASON_DEVICE_REALIZE_FAILED="13", "Could not create the software device link."
    NM_ACTIVE_CONNECTION_STATE_REASON_DEVICE_REMOVED="14", "The device this connection depended on disappeared."


class NetworkManagerEventListener(threading.Thread):
    def __init__(self, dbus_loop=DBusGMainLoop(set_as_default=True), run_daemon_mode=False, network_action_callback=None):
        self.logger = logging.getLogger(self.__class__.__name__)
        dbus.mainloop.glib.threads_init()
        self.main_loop = dbus_loop
        self.loop = GLib.MainLoop()
        super(NetworkManagerEventListener, self).__init__(daemon=run_daemon_mode)
        try:
            self.system_bus = dbus.SystemBus() #(mainloop=self.main_loop)
        except Exception as ex:
            self.logger.error("Unable to get the system dbus: '{0}'. Exiting. Is dbus running?".format(ex.message))
            sys.exit(1)
        self.network_action_callback = network_action_callback
        self.receiver_args, self.receiver_kwargs = None, None

    def setup(self):
        self.logger.debug("Setting up listeners...")
        self.receiver_args = (self.on_network_activity_changed,)
        self.receiver_kwargs = dict(bus_name='org.freedesktop.NetworkManager',
                                    signal_name="StateChanged",
                                    # callback arguments
                                    path_keyword="path", interface_keyword="interface")

        self.system_bus.add_signal_receiver(*self.receiver_args, **self.receiver_kwargs)

    def on_network_activity_changed(self, *args, **kwargs): # state, reason, path=None, iface=None):
        # example_params: args: ['pos0 3', 'pos1 0'] /
        #                 kwargs: {'path': dbus.ObjectPath('/org/freedesktop/NetworkManager/ActiveConnection/5'),
        #                          'interface': 'org.freedesktop.NetworkManager.Connection.Active'}
        #
        #str_args = ["pos%d %s" % (i, str(arg)) for i, arg in enumerate(args)]
        #self.logger.debug(f"args: {str_args} / kwargs: {kwargs}")
        #
        if kwargs['interface'] == "org.freedesktop.NetworkManager.Connection.Active":
            state = str(args[0])
            enum_state = NMActiveConnectionState(state)
            reason = str(args[1])
            str_reason = NMActiveConnectionStateReason(reason)

            if (enum_state == NMActiveConnectionState.ACTIVE_CONNECTION_STATE_ACTIVATED
                or enum_state == NMActiveConnectionState.ACTIVE_CONNECTION_STATE_DEACTIVATED):
                connection_details = self.get_active_connection_details()
                self.logger.debug(f"Connection: {connection_details['id']}-{connection_details['iface']} / State: {enum_state} / Reason: {str_reason}")
                self.network_action_callback(enum_state, str_reason, connection_details)

    def get_active_connection_details(self):
        connection_details = { 'id': 'No active connection', 'uuid': '', 'type': '', 'iface': ''}

        nm_proxy = self.system_bus.get_object('org.freedesktop.NetworkManager',
                                              '/org/freedesktop/NetworkManager')
        nm_props = dbus.Interface(nm_proxy, "org.freedesktop.DBus.Properties")
        active_connections = nm_props.Get("org.freedesktop.NetworkManager", "ActiveConnections")

        for active in active_connections:
            active_proxy = self.system_bus.get_object("org.freedesktop.NetworkManager", active)
            active_props = dbus.Interface(active_proxy, "org.freedesktop.DBus.Properties")
            connection_path = active_props.Get("org.freedesktop.NetworkManager.Connection.Active", "Connection")
            connection_proxy = self.system_bus.get_object("org.freedesktop.NetworkManager", connection_path)
            connection = dbus.Interface(connection_proxy,
                                        "org.freedesktop.NetworkManager.Settings.Connection")
            connection_settings = connection.GetSettings()
            # Usually there are at least two connections active: wlan/eth and loopback
            if connection_settings['connection']['id'] != 'lo':
                connection_details = { 'id': connection_settings['connection']['id'],
                                       'uuid': connection_settings['connection']['uuid'],
                                       'type': connection_settings['connection']['type'],
                                       'iface': connection_settings['connection']['interface-name']}
        return connection_details

    def run(self):
        self.logger.debug("Starting Networking event loop.")
        self.loop.run()

    def shutdown(self):
        self.logger.debug("Stopping Networking event loop.")
        self.system_bus.remove_signal_receiver(*self.receiver_args, **self.receiver_kwargs)

        self.loop.quit()
