import socket
import threading
import json

class NetworkManager:
    def __init__(self, message_callback, connection_callback):
        self.socket = None
        self.conn = None
        self.is_server = False
        self.running = False
        self.message_callback = message_callback
        self.connection_callback = connection_callback
        
    def start_server(self, ip, port):
        self.is_server = True
        self.running = True
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind((ip, port))
        self.socket.listen(1)
        # Sunucu olarak beklerken de 60 saniye zaman aşımı koyuyoruz
        self.socket.settimeout(60.0) 
        threading.Thread(target=self._accept_connection, daemon=True).start()
        
    def _accept_connection(self):
        try:
            self.conn, addr = self.socket.accept()
            self.socket.settimeout(None) # Bağlantı gelince zaman aşımını kaldır
            self.connection_callback(True, f"Bağlanıldı: {addr}")
            self._listen_for_messages(self.conn)
        except socket.timeout:
            self.running = False
            self.connection_callback(False, "Kimse bağlanmadı: 1 dakikalık bekleme süresi doldu.")
        except Exception as e:
            if not self.running:
                self.connection_callback(False, "Sunucu dinlemesi kullanıcı tarafından iptal edildi.")
            else:
                self.connection_callback(False, f"Sunucu hatası: {e}")
            self.running = False

    def connect_to_server(self, ip, port):
        self.is_server = False
        self.running = True
        threading.Thread(target=self._connect_thread, args=(ip, port), daemon=True).start()
        
    def _connect_thread(self, ip, port):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.settimeout(60.0) # 1 dakikalık (60 saniye) zaman aşımı
        try:
            self.socket.connect((ip, port))
            self.socket.settimeout(None) 
            self.conn = self.socket
            self.connection_callback(True, f"Sunucuya bağlanıldı: {ip}:{port}")
            self._listen_for_messages(self.conn)
        except socket.timeout:
            self.connection_callback(False, "Bağlanılamadı: 1 dakikalık süre aşımı doldu.")
            self.running = False
        except TimeoutError:
            self.connection_callback(False, "Bağlanılamadı: Sunucu yanıt vermiyor (İşletim sistemi zaman aşımı).")
            self.running = False
        except Exception as e:
            if not self.running:
                self.connection_callback(False, "Bağlantı isteği kullanıcı tarafından iptal edildi.")
            else:
                self.connection_callback(False, f"Bağlantı hatası: {e}")
            self.running = False

    def _listen_for_messages(self, conn):
        while self.running:
            try:
                data = conn.recv(2048)
                if not data:
                    break
                msg = data.decode('utf-8')
                self.message_callback(json.loads(msg))
            except Exception:
                break
        self.running = False
        self.connection_callback(False, "Bağlantı koptu.")
        
    def send_message(self, msg_dict):
        if self.conn and self.running:
            try:
                data = json.dumps(msg_dict).encode('utf-8')
                self.conn.sendall(data)
                return True
            except:
                return False
        return False
        
    def stop(self):
        self.running = False
        if self.socket:
            try: self.socket.close()
            except: pass
        if self.conn:
            try: self.conn.close()
            except: pass
