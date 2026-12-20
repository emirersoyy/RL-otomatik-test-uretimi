"""TCP Socket üzerinden satır sonlu (NDJSON) mesajlaşma protokolü yardımcıları."""

from __future__ import annotations

import json
import socket
from typing import Any, Dict, Optional


def encode_message(payload: Dict[str, Any]) -> bytes:
    """Sözlüğü satır sonu ile ayrılmış UTF-8 JSON baytlarına çevirir."""
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")


def send_message(sock: socket.socket, payload: Dict[str, Any]) -> None:
    """Mesajı TCP soketi üzerinden eksiksiz gönderir."""
    sock.sendall(encode_message(payload))


class SocketLineReader:
    """TCP akışından parça parça gelen veriyi satır bazlı JSON mesajlarına böler."""

    def __init__(self, sock: socket.socket, buffer_size: int = 4096) -> None:
        self._sock = sock
        self._buffer_size = buffer_size
        self._buffer = b""

    def read_message(self) -> Optional[Dict[str, Any]]:
        """Bir sonraki JSON mesajını okur; bağlantı kapandıysa None döndürür."""
        while b"\n" not in self._buffer:
            chunk = self._sock.recv(self._buffer_size)
            if not chunk:
                if not self._buffer.strip():
                    return None
                line = self._buffer.decode("utf-8").strip()
                self._buffer = b""
                return json.loads(line)
            self._buffer += chunk

        raw_line, self._buffer = self._buffer.split(b"\n", 1)
        text = raw_line.decode("utf-8").strip()
        if not text:
            return self.read_message()
        return json.loads(text)
