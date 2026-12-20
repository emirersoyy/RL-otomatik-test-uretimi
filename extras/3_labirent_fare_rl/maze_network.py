"""Çoklu Kullanıcı Modu (2 Fare) — Yerel Ağ (LAN) TCP Soket Haberleşme Modülü.

Aynı ağ üzerindeki iki bilgisayarın (veya aynı bilgisayardaki iki pencerenin)
karşılıklı olarak 2 fare ile peynire ulaşma yarışı yapmasını sağlar.
Mesajlar satır sonlu JSON paketleri (\n) olarak TCP soketi üzerinden iletilir.
"""

from __future__ import annotations

import json
import queue
import socket
import threading
from typing import Any, Dict, Optional


def get_local_ip() -> str:
    """Yerel ağ (LAN) IPv4 adresini tespit eder."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except OSError:
        return "127.0.0.1"


class MazeSocketPeer:
    """Hem Oda Kurucu (Host/Server) hem Odaya Katılan (Client) olarak çalışabilen TCP soket eş sınıfı."""

    def __init__(self) -> None:
        self.role: Optional[str] = None  # "host" | "client"
        self.inbox: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._server_sock: Optional[socket.socket] = None
        self._conn_sock: Optional[socket.socket] = None
        self._lock = threading.Lock()
        self._running = False
        self.bound_port: int = 0
        self.connected: bool = False

    def start_host(self, host: str = "0.0.0.0", port: int = 5055) -> int:
        """TCP sunucu soketini başlatır ve arka planda istemci bağlantısını bekler."""
        self.close()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(1)
        self.bound_port = int(srv.getsockname()[1])
        self._server_sock = srv
        self.role = "host"
        self._running = True

        threading.Thread(target=self._accept_loop, daemon=True).start()
        return self.bound_port

    def connect_to_host(self, host: str, port: int = 5055, timeout: float = 4.0) -> None:
        """Belirtilen IP ve porttaki odaya istemci (2. Fare) olarak bağlanır."""
        self.close()
        cli = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        cli.settimeout(timeout)
        cli.connect((host, port))
        cli.settimeout(None)
        self._conn_sock = cli
        self.bound_port = port
        self.role = "client"
        self.connected = True
        self._running = True
        self.inbox.put({"type": "connected", "role": "client"})

        threading.Thread(target=self._recv_loop, args=(cli,), daemon=True).start()

    def _accept_loop(self) -> None:
        srv = self._server_sock
        if srv is None:
            return
        try:
            conn, addr = srv.accept()
            if not self._running:
                conn.close()
                return
            with self._lock:
                self._conn_sock = conn
                self.connected = True
            self.inbox.put({"type": "connected", "role": "host", "peer": f"{addr[0]}:{addr[1]}"})
            self._recv_loop(conn)
        except OSError:
            pass

    def _recv_loop(self, sock: socket.socket) -> None:
        buf = ""
        try:
            while self._running:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", errors="replace")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                        if isinstance(msg, dict):
                            self.inbox.put(msg)
                    except json.JSONDecodeError:
                        continue
        except OSError:
            pass
        finally:
            was_connected = self.connected
            self.connected = False
            if was_connected and self._running:
                self.inbox.put({"type": "disconnected"})

    def send(self, payload: Dict[str, Any]) -> bool:
        """Karşı oyuncuya JSON paketi gönderir."""
        with self._lock:
            sock = self._conn_sock
            if sock is None or not self.connected:
                return False
            try:
                raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
                sock.sendall(raw)
                return True
            except OSError:
                self.connected = False
                return False

    def poll_messages(self) -> list[Dict[str, Any]]:
        """Kuyrukta bekleyen tüm ağ mesajlarını ana thread için güvenli şekilde çeker."""
        items: list[Dict[str, Any]] = []
        while True:
            try:
                items.append(self.inbox.get_nowait())
            except queue.Empty:
                break
        return items

    def close(self) -> None:
        """Açık olan tüm soket bağlantılarını güvenli şekilde kapatır."""
        self._running = False
        self.connected = False
        with self._lock:
            if self._conn_sock is not None:
                try:
                    self._conn_sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    self._conn_sock.close()
                except OSError:
                    pass
                self._conn_sock = None
            if self._server_sock is not None:
                try:
                    self._server_sock.close()
                except OSError:
                    pass
                self._server_sock = None
        self.role = None
