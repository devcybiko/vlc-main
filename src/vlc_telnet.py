from time import sleep
import logging
import socket

class VlcTelnet:
    def __init__(self, host, port, password):
        self.TELNET_HOST = host
        self.TELNET_PORT = port
        self.TELNET_PASSWORD = password
        self.logger = logging.getLogger(self.__class__.__name__)

    def connect(self):
        for tries in range(5):
            try:
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.sock.connect((self.TELNET_HOST, self.TELNET_PORT))
                self.buffer = ""
                self.read_until("\nPassword: ")
                self.send(f"{self.TELNET_PASSWORD}\n")
                return
            except Exception:
                self.logger.warning(f"Connection failed: {tries+1} times... retrying")
                sleep(1)
        raise ConnectionError("Failed to connect to VLC.")

    def read_until(self, terminator):
        """Reads stream bytes non-blockingly until terminator is found."""
        while terminator not in self.buffer:
            data = self.sock.recv(4096).decode('utf-8', errors='ignore')
            if not data:
                raise ConnectionError("VLC disconnected.")
            self.buffer += data
        
        # Split out the requested data chunk up to the terminator
        line, _, self.buffer = self.buffer.partition(terminator)
        return line.strip()

    def send(self, cmd, prompt="> "):
        self.sock.sendall(f"{cmd}\n".encode())
        response = self.read_until(prompt)
        return response

