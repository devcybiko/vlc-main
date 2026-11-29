#!/usr/bin/env python3
"""
VLC Player management for the playlist controller
"""
import logging
import os
import subprocess
from typing import List
from time import sleep
from munch import DefaultMunch
from vlc_telnet import VlcTelnet

class VlcPlayer:
    TELNET_HOST = "127.0.0.1"
    TELNET_PORT = 1127
    TELNET_PASSWORD="password"

    def __init__(self, video_directory: str, config: DefaultMunch, vlc_kill: bool = True):
        self._video_dir = video_directory
        self._config = config
        self.process = None
        self.logger = logging.getLogger(self.__class__.__name__)
        self.sock = None
        self.buffer = ""
        # run "killall vlc" to stop any existing instances
        if vlc_kill:
            subprocess.run(["killall", "vlc"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["killall", "VLC"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @staticmethod
    def _telnet_options() -> List[str]:
        """VLC options that enable the rc TCP interface for clients"""
        return [
            f'--extraintf=telnet',
            f'--telnet-host=127.0.0.1',
            f'--telnet-port={VlcPlayer.TELNET_PORT}',
            f'--telnet-password={VlcPlayer.TELNET_PASSWORD}',
        ]

    def enqueue(self, video_path: str):
        response = self.telnet.send(f"enqueue {self._video_dir}/{video_path}")
        return response

    def play(self):
        response = self.telnet.send("play")
        return response

    def stop(self):
        response = self.telnet.send("stop")
        return response

    def clear(self):
        response = self.telnet.send("clear")
        return response

    def start(self) -> bool:
        """Start VLC"""
        # Build VLC command from config
        vlc_config = self._config
        cmd = [vlc_config.executable]
        cmd.extend(vlc_config.options)
        cmd.extend(self._telnet_options())
        self.logger.warning(f"Starting VLC with command: {' '.join(cmd)}")
        try:
            self.process = subprocess.Popen(cmd)
        except OSError as e:
            self.logger.error(f"Failed to execute VLC ({vlc_config.executable}): {e}")
            os._exit(1)
        self.logger.warning(f"proc {self.process}")
        self.telnet = VlcTelnet(self.TELNET_HOST, self.TELNET_PORT, self.TELNET_PASSWORD)
        self.telnet.connect()
        return True
            
    def stop_video(self) -> bool:
        """Stop the currently playing video"""
        self.logger.warning("Stopping video")
        if self.process and self.process.poll() is None:
            try:
                # Try graceful shutdown first
                self.process.terminate()
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                # Force kill if it doesn't terminate gracefully
                self.process.kill()
                self.process.wait()
            except Exception as e:
                self.logger.error(f"Error stopping VLC: {e}")
                
        self.process = None
        return True

    def current_video(self):
        response = self.telnet.send("get_title")
        return response

    def get_time(self):
        """Instantly samples the video timestamp."""
        response = self.telnet.send("get_time")
        got_time = 0
        # Parse out just the number
        lines = [l.strip() for l in response.splitlines() if l.strip()]
        for line in lines:
            if line.isdigit():
                got_time = int(line)
        return got_time

    def seek_to(self, seconds):
        self.telnet.send(f"seek {int(seconds)}")
        sleep(0.1)
        return self.get_time()

    def is_running(self) -> bool:
        """Check if VLC process is running"""
        return self.process is not None and self.process.poll() is None