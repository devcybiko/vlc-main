#!/usr/bin/env python3
"""
VLC Playlist Server for Raspberry Pi
Based on the requirements in GOALS.md
"""
import argparse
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
        self.vlc_player = VlcPlayer(self.config.player.video_directory, vlc_config)
        self.schedule_manager = ScheduleManager(self.config)
        self.current_video = None
        self.running = False
        self.tcp_server = None
        self._last_sync_time: float = 0.0
        self.sync_delta = float(self.config.schedule.sync_delta)
        self.startup_time = self.schedule_manager.parse_hhmm(self.config.player.startup_time)
        self.shutdown_time = self.schedule_manager.parse_hhmm(self.config.player.shutdown_time)
        
    def _arg_parse(self, parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        """Add custom arguments for the VLC server"""
        super()._arg_parse(parser)
        parser.add_argument("--mac", action="store_true", help="Use Mac VLC")
        return parser
        
    def _handle_client_identify(self, args, client_socket):
        """Handle "identify <client-id>" from a newly connected client"""
        self.logger.info(f"Client identified: {args}")
     
    def _local_now(self):
        """Current time in the system's local timezone"""
        return datetime.now().astimezone()

    def _start_current_video(self, start_time: float = 0.0):
        """Start a video and track playback state; returns True on success"""
        if not self.current_video:
            return False
        if self.vlc_player.start_video(self.current_video, start_time=start_time):
            self._broadcast_sync(0.0)
            return True
        self.logger.error(f"Failed to start video: {self.current_video}")
        return False

    def _broadcast_sync(self, secs: float):
        """Send "sync <video name> <secs.nn>" to all connected clients"""
        print(f"Broadcasting sync: {secs}")
        if self.tcp_server is None:
            return
        video = self.vlc_player.current_video
        if not video:
            return
        label = "0.0" if secs == 0.0 else f"{secs:.2f}"
        self.tcp_server.broadcast(f"sync {os.path.basename(video)} {label}")

    def _send_periodic_sync(self):
        """Broadcast the current video position every schedule.sync_secs"""
        if self.tcp_server is None:
            return
        sync_secs = self.config.schedule.sync_secs
        now = time.time()
        if now - self._last_sync_time >= sync_secs:
            self._last_sync_time = now
            curr_time = self.vlc_player.get_time()
            self._broadcast_sync(curr_time)

    def _is_playing_scheduled(self) -> bool:
        """Whether the currently playing file is one of the scheduled videos"""
        current = self.vlc_player.current_video
        if not current:
            return False
        return os.path.basename(current) in self.schedule_manager.videos

    def _advance_video(self):
        """Advance to the next scheduled video after one ends"""
        self.current_video = self.schedule_manager.next_video(self._local_now())
        self.logger.info(f"Starting next video: {self.current_video}")
        self._start_current_video()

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

    def start(self):
        """Start the playlist server"""
        self.logger.info("Starting VLC Playlist Server")            
        self.running = True
        self._start_tcp_server()

        # Register signal handlers for graceful shutdown
        signal.signal(signal.SIGTERM, self._sig_term_handler)
        signal.signal(signal.SIGINT, self._sig_term_handler)
            
    def run(self):
        """Main execution loop"""
        self.start()
        while self.running:
            if not self.schedule_manager.in_window(self._local_now(), self.startup_time, self.shutdown_time):
                self.logger.info("Outside of startup/shutdown window")
                if self.vlc_player.is_running():
                    self.vlc_player.stop_video()
                time.sleep(1)
                continue
            if not self.vlc_player.is_running():
                # The current video ended - start the next one
                self._advance_video()
            else:
                scheduled_video = self.schedule_manager.get_current_video(self._local_now())
                if scheduled_video != self.current_video:
                    ## we've moved from the scheduled videos to the default video, or vice versa
                    self._advance_video()
            self._send_periodic_sync()
            time.sleep(1)
            
    def stop(self):
        """Stop the server and clean up VLC and network resources"""
        self.running = False
        self.vlc_player.stop_video()            
        self.tcp_server.stop()                
        self.logger.info("VLC Playlist Server stopped")

def main():
    """Main entry point"""
    VlcPlaylist().run()

if __name__ == "__main__":
    main()