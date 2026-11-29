#!/usr/bin/env python3
"""
VLC Playlist Server for Raspberry Pi
Based on the requirements in GOALS.md
"""
import argparse
from asyncio import subprocess
import os
import signal
import sys
import time
from datetime import datetime

from glslib import Application
from vlc_player import VlcPlayer
from scheduler import ScheduleManager
from tcp_server import TcpServer

class VlcPlaylist(Application):
    def __init__(self):
        super().__init__("VLC Playlist Server", debug_level=15, config_json="vlc-main.json")
        print("Initializing VLC Playlist Server")
        vlc_config = self.config.vlc
        if self.args.mac:
            vlc_config = self.config.mac_vlc
        self.vlc_player = VlcPlayer(self.config.player.video_directory, vlc_config, vlc_kill=not self.args.no_kill)
        self.schedule_manager = ScheduleManager(self.config)
        self.running = False
        self.tcp_server = None
        self._last_sync_time: float = 0.0
        self.startup_time = self.schedule_manager.parse_hhmm(self.config.player.startup_time)
        self.shutdown_time = self.schedule_manager.parse_hhmm(self.config.player.shutdown_time)
        
    def _arg_parse(self, parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        """Add custom arguments for the VLC server"""
        super()._arg_parse(parser)
        parser.add_argument("--mac", action="store_true", help="Use Mac VLC")
        parser.add_argument("--no-kill", action="store_true", help="Don't kill VLC")
        return parser
        
    def _handle_client_identify(self, args, client_socket):
        """Handle "identify <client-id>" from a newly connected client"""
        self.logger.info(f"Client identified: {args}")
     
    def _broadcast_sync(self, secs: float):
        """Send "sync <video name> <secs.nn>" to all connected clients"""
        # if self.schedule_manager.is_default():
        #     print("... skipping Brodacast sync because default video is playing")
        #     return
        video = self.vlc_player.current_video()
        if not video:
            return
        label = "0.0" if secs == 0.0 else f"{secs:.2f}"
        self.tcp_server.broadcast(f"sync {os.path.basename(video)} {label}")

    def _send_periodic_sync(self):
        """Broadcast the current video position every schedule.sync_secs"""
        sync_secs = self.config.schedule.sync_secs
        now = time.time()
        if now - self._last_sync_time >= sync_secs:
            self._last_sync_time = now
            curr_time = self.vlc_player.get_time()
            self._broadcast_sync(curr_time)

    def _start_tcp_server(self):
        """Start the TCP server to accept client connections"""
        server_config = self.config.get('server', {}).get('tcp', {})
        # The config's server.tcp.host is the address clients use to reach
        # this server. The server itself binds to all interfaces unless
        # bind_host is set explicitly.
        bind_host = server_config.bind_host or '0.0.0.0'
        port = server_config.port or 8080
        max_clients = server_config.max_clients or 10
        self.tcp_server = TcpServer(bind_host, port, max_clients)
        self.tcp_server.register_message_handler('identify', self._handle_client_identify)
        self.tcp_server.start()
        self.logger.info("TCP server started for client connections")

    def _sig_term_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.stop()

    def _fill_playlist_with_correct_videos(self):
        if self.schedule_manager.in_window(self.startup_time, self.shutdown_time):
            # we should be playing some videos
            if self.schedule_manager.in_window():
                # we should be playing playlist videos
                current = self.vlc_player.current_video()
                if current not in self.config.schedule.videos:
                    # we aren't playing the right videos
                    self.vlc_player.stop()
                    self.vlc_player.clear()
                    for video in self.config.schedule.videos:
                        self.vlc_player.enqueue(video)
                    self.vlc_player.play()
                else:
                    # we are already playing the right videos
                    pass
            else:
                # play default video
                current = self.vlc_player.current_video()
                if current != self.config.player.default_video:
                    # play default video
                    self.vlc_player.stop()
                    self.vlc_player.clear()
                    self.vlc_player.enqueue(self.config.player.default_video) 
                    self.vlc_player.play()
                else:
                    # already playing default
                    pass

    def start(self):
        """Start the playlist server"""
        self.logger.info("Starting VLC Playlist Server")            
        self.running = True
        self._start_tcp_server()

        # Register signal handlers for graceful shutdown
        signal.signal(signal.SIGTERM, self._sig_term_handler)
        signal.signal(signal.SIGINT, self._sig_term_handler)

        self.vlc_player.start()

    def run(self):
        """Main execution loop"""
        self.start()
        while self.running:
            if not self.schedule_manager.in_window(self.startup_time, self.shutdown_time):
                self.logger.info(f"Outside window {self.startup_time} - {self.shutdown_time}")
                self.vlc_player.stop()
            else:
                self._fill_playlist_with_correct_videos()
            self._send_periodic_sync()
            time.sleep(1)
            
    def stop(self):
        """Stop the server and clean up VLC and network resources"""
        self.running = False
        self.vlc_player.stop_video()            
        self.tcp_server.stop()                
        self.logger.info("VLC Playlist Server stopped")

if __name__ == "__main__":
    VlcPlaylist().run()