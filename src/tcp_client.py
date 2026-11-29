#!/usr/bin/env python3
"""
TCP Client implementation for VLC Playlist Controller
Connects to the parent server and listens for synchronization messages.

Wire protocol: newline-terminated text lines.
The client sends "identify <client-id>" on connect, then listens for
"sync <video-name> <secs.nn>" lines from the server.
"""
import logging
import socket
import threading
import time
from typing import Callable

from munch import DefaultMunch

class TcpClient:
    def __init__(self, server_host: str, server_port: int, config: DefaultMunch = DefaultMunch()):
        self.config = config
        self.server_host = server_host
        self.server_port = server_port
        self.client_id = config.client_id or f"client_{int(time.time())}"
        self.socket: socket.socket | None = None
        self.running = False
        self.connected = False
        self.logger = logging.getLogger(self.__class__.__name__)
        self.message_handlers: dict[str, Callable] = {}
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = config.max_reconnect_attempts
        self.reconnect_delay_secs = config.reconnect_delay_secs

    def register_message_handler(self, command: str, handler: Callable):
        """Register a handler for a command; called as handler(args)"""
        self.message_handlers[command] = handler

    def connect(self, retry: bool = False):
        """Connect to the parent server"""
        if not retry and self.connected:
            print("...Already connected")
            return True
        else:
            self.connected = False
        print("...Connecting")
        if self.socket:
            try:
                print("...Closing old socket")
                self.socket.close()
            except:
                pass

        retries = 0
        while (self.max_reconnect_attempts == 0) or (retries < self.max_reconnect_attempts):
            try:
                print(f"...Trying to connect try: {retries}")
                self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.socket.connect((self.server_host, self.server_port))
                self.send_message(f"identify {self.client_id}")
                self.connected = True
                self.logger.info(f"Connected to server {self.server_host}:{self.server_port}")
                return True
            except Exception as e:
                retries += 1
                self.logger.error(f"Failed to connect to server {self.server_host}:{self.server_port}: {e}")
                self.logger.error(f"Retrying: {retries}/{self.max_reconnect_attempts}")
                self.connected = False
                time.sleep(self.reconnect_delay_secs)
            raise RuntimeError("Max reconnect attempts reached")

    def disconnect(self):
        """Disconnect from the parent server"""
        self.running = False
        if self.socket:
            try:
                self.socket.close()
            except Exception as e:
                self.logger.error(f"Error closing socket: {e}")
        self.connected = False

    def start_listening(self):
        """Start listening for messages from the server"""
        self.running = True
        def listen_loop():
            while self.running and self.connected:
                data = self.socket.recv(1024)
                if not data:
                    self.logger.info("Server connection closed")
                    self.connect(retry=True)
                    continue
                text = data.decode('utf-8', errors='replace')
                for line in text.splitlines():
                    self._process_message(line)
        listen_thread = threading.Thread(target=listen_loop)
        listen_thread.daemon = True
        listen_thread.start()

    def _process_message(self, line: str):
        """Process a message line from the server"""
        parts = line.split()
        if not parts:
            return
        command, args = parts[0], parts[1:]
        if command in self.message_handlers:
            handler = self.message_handlers[command]
            handler(args)
        else:
            self.logger.warning(f"Unknown command from server: {command}")

    def send_message(self, line: str):
        """Send a text line to the server"""
        try:
            print(f"...Sending: {line}")
            nbytes = self.socket.send(f"{line}\n".encode('utf-8'))
            if nbytes != len(line) + 1:
                self.logger.error("Failed to send full message")
                raise IOError("Failed to send full message")
            return True
        except Exception as e:
            self.logger.error(f"Failed to send message to server: {e}")
            self.connected = False
            return False

    def is_connected(self):
        """Check if client is connected to the server"""
        return self.connected and self.running

    def run(self):
        """Main run loop - connect and start listening"""
        self.connect(retry=True)
        self.start_listening()
        return True
