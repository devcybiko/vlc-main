#!/usr/bin/env python3
"""
VLC Playlist Client for Raspberry Pi
Based on the requirements in GOALS.md
"""
import argparse
from asyncio import sleep
import os
import signal
import sys
import time

from glslib import Application
from vlc_player import VlcPlayer
from scheduler import ScheduleManager
from tcp_client import TcpClient

SYNC_DELAY = 1

class VlcPlaylistClient(Application):
    def __init__(self):
        super().__init__("VLC Playlist Client", debug_level=15, config_json="vlc-main.json")
        print("Initializing VLC Playlist Client")
        vlc_config = self.config.vlc
        if self.args.mac:
            vlc_config = self.config.mac_vlc
        self.vlc_player = VlcPlayer(self.config.player.video_directory, vlc_config, vlc_kill=not self.args.no_kill)
        self.schedule_manager = ScheduleManager(self.config)
        self.running = False
        self.tcp_client = None
        self.playing = False
        self.startup_time = self.schedule_manager.parse_hhmm(self.config.player.startup_time)
        self.shutdown_time = self.schedule_manager.parse_hhmm(self.config.player.shutdown_time)

    def _arg_parse(self, parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        """Add custom arguments for the VLC client"""
        super()._arg_parse(parser)
        parser.add_argument("--mac", action="store_true", help="use the mac definition of vlc")
        parser.add_argument("--no-kill", action="store_true", help="don't kill vlc")
        return parser
        
    def _handle_sync_command(self, args):
        """Handle "sync <video-name> <secs.nn>" from the parent server"""
        video_name, secs_text = args
        secs = float(secs_text) + SYNC_DELAY
        self.logger.info(f"Sync command: {video_name} at {secs}s")
        current_video = self.vlc_player.current_video()
        if not current_video or os.path.basename(current_video) != video_name:
            # Different video, start it from the given time
            self._start_video_by_name(video_name, start_time=secs)
        else:
            # Same video - only disturb playback if we're actually out of sync
            position = self.vlc_player.get_time() or 0
            delta = abs(position - secs)
            if delta  > self.config.schedule.sync_delta:
                self.logger.info(f"... video is out of sync: position:{position}->{secs:.2f}: {delta} > {self.config.schedule.sync_delta}")
                if not self.vlc_player.seek_to(secs):
                    self.logger.error(f"Failed to seek {video_name} to {secs}s")
            else:
                self.logger.info("... video is in sync")
            return

    def _start_video_by_name(self, video_file, start_time: float = 0.0):
        """Start a video and track playback state; returns True on success"""
        self.vlc_player.stop()
        self.vlc_player.clear()
        self.playing = False
        self.vlc_player.enqueue(video_file)
        time.sleep(0.1)
        self.vlc_player.play()
        time.sleep(0.1)
        new_time = self.vlc_player.seek_to(start_time)
        self.playing = True
        return self.playing
        
    def _start_client(self):
        tcp_client = TcpClient(self.config.server.tcp.host, self.config.server.tcp.port, self.config.client)
        tcp_client.register_message_handler('sync', self._handle_sync_command)
        status = tcp_client.run()
        if not status:
            self.logger.error("Failed to start TCP client")
            self.tcp_client = None
        else:
            self.tcp_client = tcp_client
            self.logger.info("TCP client started")
        return status

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.stop()

    def start(self):
        self.logger.info("Starting VLC Playlist Client")            
        if not self._start_client():
            self.logger.error("Failed to start client mode")
            sys.exit(1)
        
        # Register signal handlers for graceful shutdown
        signal.signal(signal.SIGTERM, self._signal_handler)
        signal.signal(signal.SIGINT, self._signal_handler)

        self.vlc_player.start()
        self.running = True
            
    def stop(self):
        """Stop the client and clean up VLC and network resources"""
        self.running = False
        self.vlc_player.stop_video()                            
        self.tcp_client.disconnect()
        self.logger.info("VLC Playlist Client stopped")

    def run(self):
        """Main execution loop"""
        self.start()
        try:
            while self.running:
                if not self.schedule_manager.in_window(self.startup_time, self.shutdown_time):
                    self.vlc_player.stop()
                    self.vlc_player.clear()
                # wait for TcpClient messages
                time.sleep(1)
                continue
        except KeyboardInterrupt:
            self.logger.info("Interrupted by user")
        finally:
            self.stop()

def main():
    """Main entry point"""
    VlcPlaylistClient().run()

if __name__ == "__main__":
    main()