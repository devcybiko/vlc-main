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
        self.running = False
        self.tcp_server = None
        self.video_index = 0
        self.playing = False
        self._last_sync_time: float = 0.0
        self.sync_delta = float(self.config.schedule.sync_delta)
        
    def _arg_parse(self, parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        """Add custom arguments for the VLC controller"""
        super()._arg_parse(parser)
        parser.add_argument("--dry-run", action="store_true", help="Evaluate scheduling without actual playback")
        parser.add_argument("--mac", action="store_true", help="Use Mac VLC")
        return parser
        
    def _handle_client_identify(self, args, client_socket):
        """Handle "identify <client-id>" from a newly connected client"""
        self.logger.info(f"Client identified: {args}")
     
    def _local_now(self):
        """Current time in the system's local timezone"""
        return datetime.now().astimezone()

    def _start_video_by_name(self, video_file, start_time: float = 0.0):
        """Start a video and track playback state; returns True on success"""
        if self.vlc_player.start_video(video_file, start_time=start_time):
            self.playing = True
            self._broadcast_sync(0.0)
            return True
        self.logger.error(f"Failed to start video: {video_file}")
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
        if self.tcp_server is None or not self.playing:
            return
        sync_secs = self.config.schedule.sync_secs
        now = time.time()
        if now - self._last_sync_time >= sync_secs:
            self._last_sync_time = now
            curr_time = self.vlc_player.get_time()
            self._broadcast_sync(curr_time)

    def _start_initial_video(self):
        """Start playback with the video that should be playing right now"""
        video_file = self.schedule_manager.get_current_video(self._local_now(), self.video_index)
        if not video_file:
            self.logger.warn("No video selected - check configuration")
            return
        self.logger.info(f"Starting with video: {video_file}")
        self._start_video_by_name(video_file)

    def _is_playing_scheduled(self) -> bool:
        """Whether the currently playing file is one of the scheduled videos"""
        current = self.vlc_player.current_video
        if not current:
            return False
        return os.path.basename(current) in self.schedule_manager.videos

    def _check_window_boundary(self):
        """Switch playback when we cross the schedule window boundary
        At the end time the scheduled loop stops and the default video
        plays again; at the start time the scheduled videos resume.
        """
        if self.schedule_manager.in_window(self._local_now()):
            if not self._is_playing_scheduled():
                self.logger.info("Schedule window opened - switching to scheduled video")
                self.vlc_player.stop_video()
                self.playing = False
        elif self._is_playing_scheduled():
            self.logger.info("Schedule window ended - switching to default video")
            self.vlc_player.stop_video()
            self.playing = False

    def _advance_video(self):
        """Advance to the next scheduled video after one ends"""
        self.video_index = (self.video_index + 1) % len(self.schedule_manager.videos)
        video_file = self.schedule_manager.get_current_video(self._local_now(), self.video_index)
        self.logger.info(f"Starting next video: {video_file}")
        self._start_video_by_name(video_file)

    def _start_server(self):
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

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.stop()

    def start(self):
        """Start the playlist controller"""
        self.logger.info("Starting VLC Playlist Server")            
        self.running = True
        self._start_server()
        
        # Register signal handlers for graceful shutdown
        signal.signal(signal.SIGTERM, self._signal_handler)
        signal.signal(signal.SIGINT, self._signal_handler)
        
        # Initial video selection and playback
        if self.args.dry_run:
            self.logger.info("Dry run mode - evaluating schedule without playback")
        else:
            self._start_initial_video()
            
    def run(self):
        """Main execution loop"""
        self.start()
        try:
            while self.running:
                time.sleep(1)
                if self.args.dry_run:
                    continue
                if self.playing and not self.vlc_player.is_running():
                    # The current video ended - start the next one
                    self._advance_video()
                elif not self.playing:
                    # Nothing playing (initial start or a failed start)
                    self._start_initial_video()
                else:
                    # Video still running - check for window boundary crossings
                    self._check_window_boundary()
                self._send_periodic_sync()
        except KeyboardInterrupt:
            self.logger.info("Interrupted by user")
        finally:
            self.stop()
            
    def stop(self):
        """Stop the controller and clean up VLC and network resources"""
        self.running = False
        self.vlc_player.stop_video()            
        self.tcp_server.stop()                
        self.logger.info("VLC Playlist Server stopped")

def main():
    """Main entry point"""
    VlcPlaylist().run()

if __name__ == "__main__":
    main()