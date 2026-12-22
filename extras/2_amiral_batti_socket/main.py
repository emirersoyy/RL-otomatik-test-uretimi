import os
import random
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import customtkinter as ctk
from PIL import Image
from game_logic import Board, Ship
from network import NetworkManager

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class BattleshipApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Amiral Battı - Modern UI")
        self.geometry("1100x750")
        
        self.load_images()
        self.init_game_vars()
        self.network = NetworkManager(self.on_network_message, self.on_connection_change)
        
        self.setup_ui()
        self.log_message("Oyuna Hoş Geldiniz! Tahtanıza tıklayarak gemilerinizi manuel yerleştirebilir veya 'Rastgele Yerleştir' butonunu kullanabilirsiniz.")
        
    def load_images(self):
        def load_img(name, size=(26, 26)):
            path = os.path.join(BASE_DIR, "images", name)
            if os.path.exists(path):
                return ctk.CTkImage(Image.open(path), size=size)
            return None

        self.img_patlama = load_img("patlama.png")
        self.img_iska = load_img("iska.png")
        self.img_torpido = load_img("torpido.png")
        
        self.ship_images = {
            "Amiral Gemisi": load_img("gemi1.jpeg"),
            "Kruvazör": load_img("gemi2.png"),
            "Denizaltı": load_img("denizalti.png"),
            "Muhrip": load_img("gemi4.jpg")
        }

    def init_game_vars(self):
        self.my_board = Board()
        self.is_my_turn = False
        self.game_started = False
        self.play_vs_ai = False
        self.radar_count = 3
        self.torpedo_count = 2
        self.ai_radar_count = 3
        self.ai_torpedo_count = 2
        self.enemy_ai_board = None
        self.current_power = None
        
        self.turn_count = 0
        self.enemy_ships_sunk = 0
        
        self.ships_to_place = [
            Ship("Amiral Gemisi", 5), 
            Ship("Kruvazör", 4), 
            Ship("Denizaltı", 3), 
            Ship("Denizaltı", 3), 
            Ship("Muhrip", 2)
        ]
        self.manual_orientation = 'H' 
        self.is_placing_ships = True
        
    def setup_ui(self):
        self.top_frame = ctk.CTkFrame(self)
        self.top_frame.pack(fill="x", padx=10, pady=10)
        
        self.ip_entry = ctk.CTkEntry(self.top_frame, placeholder_text="IP", width=120)
        self.ip_entry.insert(0, "127.0.0.1")
        self.ip_entry.pack(side="left", padx=5)
        
        self.port_entry = ctk.CTkEntry(self.top_frame, placeholder_text="Port", width=60)
        self.port_entry.insert(0, "9090")
        self.port_entry.pack(side="left", padx=5)
        
        self.btn_server = ctk.CTkButton(self.top_frame, text="Sunucu Başlat", command=self.start_server, width=100)
        self.btn_server.pack(side="left", padx=5)
        
        self.btn_client = ctk.CTkButton(self.top_frame, text="Bağlan", command=self.connect_client, width=80)
        self.btn_client.pack(side="left", padx=5)
        
        self.btn_ai = ctk.CTkButton(self.top_frame, text="Yapay Zekaya Karşı Oyna", command=self.start_ai_game, fg_color="#2ecc71", hover_color="#27ae60")
        self.btn_ai.pack(side="left", padx=20)
        
        self.btn_random_ships = ctk.CTkButton(self.top_frame, text="Gemileri Rastgele Yerleştir", command=self.random_place_ships)
        self.btn_random_ships.pack(side="right", padx=5)
        
        self.btn_restart = ctk.CTkButton(self.top_frame, text="🔄 Yeniden Oyna", command=self.restart_game, fg_color="#e67e22", hover_color="#d35400")
        
        self.mid_frame = ctk.CTkFrame(self)
        self.mid_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.my_board_frame = ctk.CTkFrame(self.mid_frame)
        self.my_board_frame.pack(side="left", fill="both", expand=True, padx=10)
        ctk.CTkLabel(self.my_board_frame, text="Benim Tahtam", font=("Arial", 16, "bold")).pack(pady=5)
        
        self.placement_frame = ctk.CTkFrame(self.my_board_frame, fg_color="transparent")
        self.placement_frame.pack(pady=5)
        
        self.lbl_placement = ctk.CTkLabel(self.placement_frame, text="Sıradaki: Amiral Gemisi (5 br)", font=("Arial", 12, "bold"))
        self.lbl_placement.pack(side="left", padx=5)
        
        self.btn_orientation = ctk.CTkButton(self.placement_frame, text="Yön: YATAY", width=80, command=self.toggle_orientation)
        self.btn_orientation.pack(side="left", padx=5)
        
        self.my_buttons = [[None for _ in range(10)] for _ in range(10)]
        self.my_grid = ctk.CTkFrame(self.my_board_frame, fg_color="transparent")
        self.my_grid.pack(expand=True)
        
        for i in range(10):
            self.my_grid.grid_columnconfigure(i, weight=1, minsize=30)
            self.my_grid.grid_rowconfigure(i, weight=1, minsize=30)
            
        for r in range(10):
            for c in range(10):
                btn = ctk.CTkButton(self.my_grid, text="", width=28, height=28, fg_color="#34495e", hover_color="#5dade2", corner_radius=5,
                                    command=lambda row=r, col=c: self.my_board_clicked(row, col))
                btn.grid(row=r, column=c, padx=1, pady=1)
                self.my_buttons[r][c] = btn
                
        self.powers_frame = ctk.CTkFrame(self.mid_frame, width=150)
        self.powers_frame.pack(side="left", fill="y", padx=10)
        
        ctk.CTkLabel(self.powers_frame, text="ÖZEL GÜÇLER", font=("Arial", 14, "bold")).pack(pady=(20, 10))
        
        self.lbl_radar = ctk.CTkLabel(self.powers_frame, text="Radar (4x4): 3", text_color="#f1c40f", font=("Arial", 14))
        self.lbl_radar.pack(pady=5)
        self.btn_radar = ctk.CTkButton(self.powers_frame, text="Radar Kullan", command=lambda: self.activate_power("RADAR"), fg_color="#f39c12", hover_color="#e67e22", text_color="black")
        self.btn_radar.pack(pady=5)
        
        self.lbl_torpedo = ctk.CTkLabel(self.powers_frame, text="Torpido (3x3): 2", text_color="#e74c3c", font=("Arial", 14))
        self.lbl_torpedo.pack(pady=(20, 5))
        self.btn_torpedo = ctk.CTkButton(self.powers_frame, text="Torpido Kullan", image=self.img_torpido, command=lambda: self.activate_power("TORPEDO"), fg_color="#c0392b", hover_color="#a93226")
        self.btn_torpedo.pack(pady=5)
        
        self.enemy_board_frame = ctk.CTkFrame(self.mid_frame)
        self.enemy_board_frame.pack(side="right", fill="both", expand=True, padx=10)
        ctk.CTkLabel(self.enemy_board_frame, text="Rakip Tahtası", font=("Arial", 16, "bold")).pack(pady=10)
        
        self.enemy_buttons = [[None for _ in range(10)] for _ in range(10)]
        self.enemy_grid = ctk.CTkFrame(self.enemy_board_frame, fg_color="transparent")
        self.enemy_grid.pack(expand=True)
        
        for i in range(10):
            self.enemy_grid.grid_columnconfigure(i, weight=1, minsize=30)
            self.enemy_grid.grid_rowconfigure(i, weight=1, minsize=30)
            
        for r in range(10):
            for c in range(10):
                btn = ctk.CTkButton(self.enemy_grid, text="", width=28, height=28, fg_color="#34495e", hover_color="#5dade2", corner_radius=5,
                                    command=lambda row=r, col=c: self.enemy_board_clicked(row, col))
                btn.grid(row=r, column=c, padx=1, pady=1)
                self.enemy_buttons[r][c] = btn

        self.bottom_frame = ctk.CTkFrame(self, height=150)
        self.bottom_frame.pack(fill="x", padx=10, pady=10)
        
        self.log_box = ctk.CTkTextbox(self.bottom_frame, width=500, height=120)
        self.log_box.pack(side="left", padx=5, fill="both", expand=True)
        
        self.chat_frame = ctk.CTkFrame(self.bottom_frame, width=350)
        self.chat_frame.pack(side="right", padx=5, fill="both", expand=True)
        
        self.chat_box = ctk.CTkTextbox(self.chat_frame, height=80)
        self.chat_box.pack(padx=5, pady=5, fill="x")
        
        self.chat_entry = ctk.CTkEntry(self.chat_frame, placeholder_text="Sohbet mesajı yazın...")
        self.chat_entry.pack(side="left", padx=5, fill="x", expand=True)
        
        self.btn_send = ctk.CTkButton(self.chat_frame, text="Gönder", width=80, command=self.send_chat)
        self.btn_send.pack(side="right", padx=5)
        
    def log_message(self, msg):
        self.log_box.insert("end", "> " + msg + "\n")
        self.log_box.see("end")
        
    def chat_message(self, sender, msg):
        self.chat_box.insert("end", f"[{sender}]: {msg}\n")
        self.chat_box.see("end")

    def get_ship_image_at(self, r, c):
        for ship in self.my_board.ships:
            if (r, c) in ship.coordinates:
                return self.ship_images.get(ship.name, None)
        return None

    def toggle_orientation(self):
        self.manual_orientation = 'V' if self.manual_orientation == 'H' else 'H'
        yön_str = "YATAY" if self.manual_orientation == 'H' else "DİKEY"
        self.btn_orientation.configure(text=f"Yön: {yön_str}")
        self.log_message(f"Yerleştirme yönü {yön_str} olarak değiştirildi.")

    def my_board_clicked(self, r, c):
        if not self.is_placing_ships or self.game_started:
            return
            
        if not self.ships_to_place:
            self.log_message("Tüm gemiler zaten yerleştirildi! Oyuna başlayabilirsiniz.")
            return
            
        ship = self.ships_to_place[0]
        success = self.my_board.place_ship(ship, r, c, self.manual_orientation)
        if success:
            self.ships_to_place.pop(0)
            self.update_my_board_ui()
            
            if self.ships_to_place:
                next_ship = self.ships_to_place[0]
                self.lbl_placement.configure(text=f"Sıradaki: {next_ship.name} ({next_ship.size} br)")
                self.log_message(f"{ship.name} yerleştirildi. Sıradaki: {next_ship.name}")
            else:
                self.lbl_placement.configure(text="Tüm gemiler yerleştirildi!")
                self.btn_orientation.configure(state="disabled")
                self.is_placing_ships = False
                self.log_message("Tüm gemiler yerleştirildi! Artık rakip bekleyebilir veya yapay zekaya karşı oynayabilirsiniz.")
        else:
            self.log_message(f"Hata: {ship.name} buraya sığmıyor veya çakışıyor!")

    def random_place_ships(self):
        if self.game_started:
            self.log_message("Oyun başladı, gemileri değiştiremezsiniz!")
            return
            
        self.my_board = Board()
        self.ships_to_place = []
        self.is_placing_ships = False
        self.lbl_placement.configure(text="Tüm gemiler yerleştirildi!")
        self.btn_orientation.configure(state="disabled")
        
        ships = [Ship("Amiral Gemisi", 5), Ship("Kruvazör", 4), Ship("Denizaltı", 3), Ship("Denizaltı", 3), Ship("Muhrip", 2)]
        for ship in ships:
            placed = False
            while not placed:
                r, c = random.randint(0, 9), random.randint(0, 9)
                ori = random.choice(['H', 'V'])
                placed = self.my_board.place_ship(ship, r, c, ori)
        
        self.update_my_board_ui()
        self.lbl_radar.configure(text=f"Radar (4x4): {self.radar_count}")
        self.lbl_torpedo.configure(text=f"Torpido (3x3): {self.torpedo_count}")
        self.log_message("Gemiler rastgele yerleştirildi. Oyuna başlayabilirsiniz.")
        
    def update_my_board_ui(self):
        for r in range(10):
            for c in range(10):
                cell = self.my_board.grid[r][c]
                btn = self.my_buttons[r][c]
                if cell == '~': 
                    btn.configure(fg_color="#34495e", image="")
                elif cell == 'S': 
                    img = self.get_ship_image_at(r, c)
                    btn.configure(fg_color="#2980b9", image=img, text="")
                elif cell == 'X': 
                    btn.configure(fg_color="#c0392b", image=self.img_patlama, text="")
                elif cell == 'O': 
                    btn.configure(fg_color="#bdc3c7", image=self.img_iska, text="")

    def lock_controls_for_server(self):
        self.btn_client.configure(state="disabled")
        self.btn_ai.configure(state="disabled")
        self.btn_random_ships.configure(state="disabled")
        self.placement_frame.pack_forget()
        
        self.btn_server.configure(text="İptal Et", command=self.cancel_connection, fg_color="#c0392b", hover_color="#a93226")

    def lock_controls_for_client(self):
        self.btn_server.configure(state="disabled")
        self.btn_ai.configure(state="disabled")
        self.btn_random_ships.configure(state="disabled")
        self.placement_frame.pack_forget()
        
        self.btn_client.configure(text="İptal Et", command=self.cancel_connection, fg_color="#c0392b", hover_color="#a93226")

    def cancel_connection(self):
        self.log_message("İşlem iptal ediliyor...")
        self.network.stop()
        # unlocking will be handled automatically by the on_connection_change callback (when it receives the False signal)

    def unlock_controls(self):
        # Varsayılan mavi temayı geri yükle
        default_fg = ["#3a7ebf", "#1f538d"]
        default_hover = ["#325882", "#14375e"]
        
        self.btn_server.configure(state="normal", text="Sunucu Başlat", command=self.start_server, fg_color=default_fg, hover_color=default_hover)
        self.btn_client.configure(state="normal", text="Bağlan", command=self.connect_client, fg_color=default_fg, hover_color=default_hover)
        self.btn_ai.configure(state="normal")
        
        if self.is_placing_ships or not self.my_board.ships:
            self.btn_random_ships.configure(state="normal")
        if self.is_placing_ships:
            self.placement_frame.pack(pady=5)

    def show_restart_button(self):
        self.btn_restart.pack(side="right", padx=10)

    def restart_game(self):
        self.network.stop()
        self.init_game_vars()
        self.btn_restart.pack_forget()
        
        self.unlock_controls()
        
        self.lbl_placement.configure(text="Sıradaki: Amiral Gemisi (5 br)")
        self.btn_orientation.configure(state="normal", text="Yön: YATAY")
        
        self.update_my_board_ui()
        for r in range(10):
            for c in range(10):
                self.enemy_buttons[r][c].configure(fg_color="#34495e", image="")
                
        self.lbl_radar.configure(text=f"Radar (4x4): {self.radar_count}")
        self.lbl_torpedo.configure(text=f"Torpido (3x3): {self.torpedo_count}")
        
        self.log_box.delete("0.0", "end")
        self.chat_box.delete("0.0", "end")
        self.log_message("Oyun sıfırlandı. Gemilerinizi tekrar yerleştirin.")
        
        for r in range(10):
            for c in range(10):
                self.enemy_buttons[r][c].configure(cursor="")

    def start_server(self):
        if self.is_placing_ships:
            self.log_message("Önce tüm gemilerinizi yerleştirin!")
            return
        ip = self.ip_entry.get()
        port = int(self.port_entry.get())
        self.network.start_server(ip, port)
        self.log_message(f"Sunucu {ip}:{port} üzerinde dinliyor... (Vazgeçmek için İptal'e basın)")
        self.lock_controls_for_server()
        self.is_my_turn = True 
        
    def connect_client(self):
        if self.is_placing_ships:
            self.log_message("Önce tüm gemilerinizi yerleştirin!")
            return
        ip = self.ip_entry.get()
        port = int(self.port_entry.get())
        
        self.log_message(f"{ip}:{port} adresine bağlanılıyor (1 dakika içinde zaman aşımı)... (Vazgeçmek için İptal'e basın)")
        self.lock_controls_for_client()
        self.is_my_turn = False
        self.network.connect_to_server(ip, port)
        
    def start_ai_game(self):
        if self.is_placing_ships:
            self.log_message("Önce tüm gemilerinizi yerleştirin!")
            return
        self.play_vs_ai = True
        self.game_started = True
        self.is_my_turn = True
        self.enemy_ai_board = Board()
        
        ships = [Ship("Amiral Gemisi", 5), Ship("Kruvazör", 4), Ship("Denizaltı", 3), Ship("Denizaltı", 3), Ship("Muhrip", 2)]
        for ship in ships:
            placed = False
            while not placed:
                placed = self.enemy_ai_board.place_ship(ship, random.randint(0, 9), random.randint(0, 9), random.choice(['H', 'V']))
        
        self.log_message("Yapay Zeka ile oyun başladı! İlk hamle sizin.")
        
        # Butonları kilitlerken iptal butonuna çevirmemize gerek yok çünkü anında başlıyor
        self.btn_server.configure(state="disabled")
        self.btn_client.configure(state="disabled")
        self.btn_ai.configure(state="disabled")
        self.btn_random_ships.configure(state="disabled")
        self.placement_frame.pack_forget()

    def on_connection_change(self, connected, msg):
        self.after(0, lambda: self._handle_connection_change(connected, msg))
        
    def _handle_connection_change(self, connected, msg):
        self.log_message(msg)
        if connected:
            self.game_started = True
            
            # Bağlantı kurulduğunda iptal butonlarını eski haline (Sunucu Başlat / Bağlan) çevirip devre dışı bırakıyoruz.
            self.btn_server.configure(text="Sunucu Başlat", fg_color=["#3a7ebf", "#1f538d"], hover_color=["#325882", "#14375e"], state="disabled")
            self.btn_client.configure(text="Bağlan", fg_color=["#3a7ebf", "#1f538d"], hover_color=["#325882", "#14375e"], state="disabled")
            
            turn_msg = "Sıra sizde (Siz sunucusunuz)." if self.is_my_turn else "Sıra rakipte."
            self.log_message(f"Oyun başladı! {turn_msg}")
        else:
            if not self.game_started:
                self.unlock_controls()
            
    def send_chat(self):
        msg = self.chat_entry.get()
        if msg:
            self.chat_message("Ben", msg)
            if self.game_started and not self.play_vs_ai:
                self.network.send_message({"type": "chat", "msg": msg})
            self.chat_entry.delete(0, "end")
            
    def shake_screen(self):
        original_x = self.winfo_x()
        original_y = self.winfo_y()
        for i in range(4):
            offset = 12 if i % 2 == 0 else -12
            self.after(i * 50, lambda o=offset: self.geometry(f"+{original_x + o}+{original_y}"))
        self.after(200, lambda: self.geometry(f"+{original_x}+{original_y}"))

    def show_game_over_screen(self, won):
        self.show_restart_button()
        
        my_sunk = sum(1 for ship in self.my_board.ships if ship.is_sunk())
        
        popup = ctk.CTkToplevel(self)
        popup.title("Oyun Bitti!")
        popup.geometry("450x350")
        popup.transient(self)
        popup.grab_set()
        
        title_text = "🏆 KAZANDINIZ! 🏆" if won else "💀 KAYBETTİNİZ 💀"
        title_color = "#f1c40f" if won else "#e74c3c"
        
        lbl_title = ctk.CTkLabel(popup, text=title_text, font=("Arial", 28, "bold"), text_color=title_color)
        lbl_title.pack(pady=20)
        
        def animate_title(size=28, increasing=True, count=0):
            if count > 12: return
            try:
                new_size = size + 2 if increasing else size - 2
                lbl_title.configure(font=("Arial", new_size, "bold"))
                popup.after(100, lambda: animate_title(new_size, not increasing if new_size >= 32 or new_size <= 24 else increasing, count+1))
            except: pass
            
        if won:
            animate_title()
            
        stats_frame = ctk.CTkFrame(popup)
        stats_frame.pack(pady=10, padx=20, fill="both", expand=True)
        
        ctk.CTkLabel(stats_frame, text="📊 OYUN İSTATİSTİKLERİ 📊", font=("Arial", 16, "bold")).pack(pady=10)
        ctk.CTkLabel(stats_frame, text=f"Kullanılan Hamle (Atış) Sayısı: {self.turn_count}", font=("Arial", 14)).pack(pady=5)
        ctk.CTkLabel(stats_frame, text=f"Batırdığınız Rakip Gemisi: {self.enemy_ships_sunk} / 5", font=("Arial", 14)).pack(pady=5)
        ctk.CTkLabel(stats_frame, text=f"Batan Kendi Geminiz: {my_sunk} / 5", font=("Arial", 14)).pack(pady=5)
        
        btn_ok = ctk.CTkButton(popup, text="Tamam", command=popup.destroy)
        btn_ok.pack(pady=15)

    def on_network_message(self, msg_dict):
        m_type = msg_dict.get("type")
        if m_type == "chat":
            self.chat_message("Rakip", msg_dict.get("msg"))
            
        elif m_type == "attack":
            r, c = msg_dict["r"], msg_dict["c"]
            res = self.my_board.receive_attack(r, c)
            self.update_my_board_ui()
                
            self.network.send_message({"type": "attack_res", "r": r, "c": c, "res": res})
            self.log_message(f"Rakip saldırdı: {r},{c} -> Sonuç: {res}")
            
            if self.my_board.is_all_ships_sunk():
                self.log_message("TÜM GEMİLERİNİZ BATTI! KAYBETTİNİZ.")
                self.network.send_message({"type": "game_over"})
                self.game_started = False
                self.show_game_over_screen(won=False)
            else:
                self.is_my_turn = True
                self.log_message("Sıra size geçti.")
            
        elif m_type == "attack_res":
            r, c, res = msg_dict["r"], msg_dict["c"], msg_dict["res"]
            if "SUNK" in res or res == "HIT":
                self.enemy_buttons[r][c].configure(fg_color="#c0392b", image=self.img_patlama)
            else:
                self.enemy_buttons[r][c].configure(fg_color="#bdc3c7", image=self.img_iska)
            
            if "SUNK" in res:
                self.enemy_ships_sunk += 1
                
            self.log_message(f"Atışınız: {r},{c} -> Sonuç: {res}")
            self.is_my_turn = False
            self.log_message("Sıra rakibe geçti.")
            
        elif m_type == "radar":
            r, c = msg_dict["r"], msg_dict["c"]
            found = self.my_board.get_radar_scan(r, c)
            self.network.send_message({"type": "radar_res", "found": found})
            self.log_message(f"Rakip radar kullandı: Sol üst {r},{c}")
            self.is_my_turn = True
            
        elif m_type == "radar_res":
            found = msg_dict["found"]
            self.log_message(f"Radar Sonucu: {len(found)} gemi parçası tespit edildi!")
            for (r, c) in found:
                if self.enemy_buttons[r][c].cget("fg_color") == "#34495e":
                    self.enemy_buttons[r][c].configure(fg_color="#f1c40f")
            self.is_my_turn = False
            
        elif m_type == "torpedo":
            r, c = msg_dict["r"], msg_dict["c"]
            hits = self.my_board.receive_torpedo(r, c)
            self.update_my_board_ui()
            if len(hits) > 0:
                self.shake_screen()
                
            self.network.send_message({"type": "torpedo_res", "hits": hits})
            self.log_message(f"Rakip torpido fırlattı! Merkez: {r},{c}")
            
            if self.my_board.is_all_ships_sunk():
                self.log_message("TÜM GEMİLERİNİZ BATTI! KAYBETTİNİZ.")
                self.network.send_message({"type": "game_over"})
                self.game_started = False
                self.show_game_over_screen(won=False)
            else:
                self.is_my_turn = True
                self.log_message("Sıra size geçti.")
            
        elif m_type == "torpedo_res":
            hits = msg_dict["hits"]
            self.log_message(f"Torpido Patladı! {len(hits)} isabet.")
            for i in range(-1, 2):
                for j in range(-1, 2):
                    nr, nc = msg_dict["r"]+i, msg_dict["c"]+j
                    if 0 <= nr < 10 and 0 <= nc < 10:
                        if [nr, nc] in hits or (nr, nc) in hits:
                            self.enemy_buttons[nr][nc].configure(fg_color="#c0392b", image=self.img_patlama)
                        elif self.enemy_buttons[nr][nc].cget("fg_color") == "#34495e":
                            self.enemy_buttons[nr][nc].configure(fg_color="#bdc3c7", image=self.img_iska)
            self.is_my_turn = False
            
        elif m_type == "game_over":
            self.enemy_ships_sunk = 5
            self.log_message("TEBRİKLER! RAKİBİN TÜM GEMİLERİNİ BATIRDINIZ. KAZANDINIZ!")
            self.game_started = False
            self.show_game_over_screen(won=True)

    def activate_power(self, power):
        if not self.game_started:
            self.log_message("Oyun henüz başlamadı!")
            return
        if not self.is_my_turn:
            self.log_message("Şu an sıra sizde değil!")
            return
            
        if power == "RADAR" and self.radar_count > 0:
            self.current_power = "RADAR"
            self.log_message("RADAR AKTİF! Rakip tahtasından taramak istediğiniz 4x4 alanın sol üst köşesini seçin.")
            for r in range(10):
                for c in range(10):
                    self.enemy_buttons[r][c].configure(cursor="tcross")
            
        elif power == "TORPEDO" and self.torpedo_count > 0:
            self.current_power = "TORPEDO"
            self.log_message("TORPİDO AKTİF! Rakip tahtasından vurmak istediğiniz 3x3 alanın tam merkezini seçin.")
            for r in range(10):
                for c in range(10):
                    self.enemy_buttons[r][c].configure(cursor="crosshair")
        else:
            self.log_message("Bu yetenek için hakkınız kalmadı!")
            
    def enemy_board_clicked(self, r, c):
        if not self.game_started:
            self.log_message("Oyun henüz başlamadı.")
            return
        if not self.is_my_turn:
            self.log_message("Lütfen rakibin hamlesini bekleyin.")
            return
            
        for row in range(10):
            for col in range(10):
                self.enemy_buttons[row][col].configure(cursor="")
                
        self.turn_count += 1
            
        if self.current_power == "RADAR":
            self.radar_count -= 1
            self.lbl_radar.configure(text=f"Radar (4x4): {self.radar_count}")
            
            if self.play_vs_ai:
                found = self.enemy_ai_board.get_radar_scan(r, c)
                self.log_message(f"Radar Sonucu: {len(found)} gemi parçası bulundu!")
                for (fr, fc) in found:
                    if self.enemy_buttons[fr][fc].cget("fg_color") == "#34495e":
                        self.enemy_buttons[fr][fc].configure(fg_color="#f1c40f")
                self.is_my_turn = False
                self.after(1000, self.ai_turn)
            else:
                self.network.send_message({"type": "radar", "r": r, "c": c})
                self.is_my_turn = False
            self.current_power = None
            
        elif self.current_power == "TORPEDO":
            self.torpedo_count -= 1
            self.lbl_torpedo.configure(text=f"Torpido (3x3): {self.torpedo_count}")
            
            if self.play_vs_ai:
                hits = self.enemy_ai_board.receive_torpedo(r, c)
                self.log_message(f"Torpido Sonucu: {len(hits)} isabet!")
                
                self.shake_screen()
                
                for i in range(-1, 2):
                    for j in range(-1, 2):
                        nr, nc = r+i, c+j
                        if 0 <= nr < 10 and 0 <= nc < 10:
                            if (nr, nc) in hits:
                                self.enemy_buttons[nr][nc].configure(fg_color="#c0392b", image=self.img_patlama)
                            elif self.enemy_buttons[nr][nc].cget("fg_color") == "#34495e":
                                self.enemy_buttons[nr][nc].configure(fg_color="#bdc3c7", image=self.img_iska)
                
                if self.enemy_ai_board.is_all_ships_sunk():
                    self.enemy_ships_sunk = 5
                    self.log_message("TEBRİKLER! BİLGİSAYARI YENDİNİZ!")
                    self.game_started = False
                    self.show_game_over_screen(won=True)
                else:
                    self.is_my_turn = False
                    self.after(1000, self.ai_turn)
            else:
                self.network.send_message({"type": "torpedo", "r": r, "c": c})
                self.is_my_turn = False
            self.current_power = None
            
        else:
            if self.enemy_buttons[r][c].cget("fg_color") in ["#c0392b", "#bdc3c7"]:
                self.log_message("Buraya zaten saldırdınız!")
                return
                
            if self.play_vs_ai:
                res = self.enemy_ai_board.receive_attack(r, c)
                if "SUNK" in res or res == "HIT":
                    self.enemy_buttons[r][c].configure(fg_color="#c0392b", image=self.img_patlama)
                else:
                    self.enemy_buttons[r][c].configure(fg_color="#bdc3c7", image=self.img_iska)
                    
                if "SUNK" in res:
                    self.enemy_ships_sunk += 1
                    
                self.log_message(f"Atışınız: {r},{c} -> {res}")
                if self.enemy_ai_board.is_all_ships_sunk():
                    self.enemy_ships_sunk = 5
                    self.log_message("TEBRİKLER! BİLGİSAYARI YENDİNİZ!")
                    self.game_started = False
                    self.show_game_over_screen(won=True)
                else:
                    self.is_my_turn = False
                    self.after(1000, self.ai_turn)
            else:
                self.network.send_message({"type": "attack", "r": r, "c": c})
                self.is_my_turn = False

    def ai_turn(self):
        if not self.game_started: return
        
        action = 0 
        if self.ai_radar_count > 0 and random.random() < 0.2:
            action = 1
        elif self.ai_torpedo_count > 0 and random.random() < 0.15:
            action = 2
            
        if action == 1:
            self.ai_radar_count -= 1
            r, c = random.randint(0, 6), random.randint(0, 6)
            found = self.my_board.get_radar_scan(r, c)
            self.log_message(f"Yapay Zeka RADAR kullandı! Taradığı bölge sol üst: {r},{c}")
            
        elif action == 2:
            self.ai_torpedo_count -= 1
            r, c = random.randint(1, 8), random.randint(1, 8)
            hits = self.my_board.receive_torpedo(r, c)
            self.log_message(f"Yapay Zeka TORPİDO fırlattı! Merkez: {r},{c}")
            self.update_my_board_ui()
            
            if len(hits) > 0:
                self.shake_screen()
            
        else:
            r, c = random.randint(0, 9), random.randint(0, 9)
            while self.my_board.grid[r][c] in ['X', 'O']:
                r, c = random.randint(0, 9), random.randint(0, 9)
                
            res = self.my_board.receive_attack(r, c)
            self.update_my_board_ui()
            self.log_message(f"Yapay Zeka Saldırdı: {r},{c} -> {res}")
        
        if self.my_board.is_all_ships_sunk():
            self.log_message("TÜM GEMİLERİNİZ BATTI! KAYBETTİNİZ.")
            self.game_started = False
            self.show_game_over_screen(won=False)
        else:
            self.is_my_turn = True
            self.log_message("Sıra size geçti.")

if __name__ == "__main__":
    app = BattleshipApp()
    app.mainloop()
