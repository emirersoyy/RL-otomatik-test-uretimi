class Ship:
    def __init__(self, name, size):
        self.name = name
        self.size = size
        self.coordinates = [] # (row, col) listesi
        self.hits = 0

    def is_sunk(self):
        return self.hits >= self.size

class Board:
    def __init__(self, size=10):
        self.size = size
        # '~' boş deniz, 'S' gemi, 'X' isabet, 'O' ıskalama
        self.grid = [['~' for _ in range(size)] for _ in range(size)]
        self.ships = []

    def place_ship(self, ship, r, c, orientation):
        # orientation: 'H' (Yatay), 'V' (Dikey)
        coords = []
        if orientation == 'H':
            if c + ship.size > self.size: return False
            for i in range(ship.size):
                if self.grid[r][c+i] != '~': return False
                coords.append((r, c+i))
        else:
            if r + ship.size > self.size: return False
            for i in range(ship.size):
                if self.grid[r+i][c] != '~': return False
                coords.append((r+i, c))
                
        # Gemiyi yerleştir
        for (row, col) in coords:
            self.grid[row][col] = 'S'
        ship.coordinates = coords
        self.ships.append(ship)
        return True

    def receive_attack(self, r, c):
        if r < 0 or r >= self.size or c < 0 or c >= self.size:
            return "OUT_OF_BOUNDS"
            
        cell = self.grid[r][c]
        if cell == 'S':
            self.grid[r][c] = 'X'
            for ship in self.ships:
                if (r, c) in ship.coordinates:
                    ship.hits += 1
                    if ship.is_sunk():
                        return f"SUNK {ship.name}"
            return "HIT"
        elif cell == '~':
            self.grid[r][c] = 'O'
            return "MISS"
        else:
            return "ALREADY_ATTACKED"
            
    def get_radar_scan(self, start_r, start_c):
        """4x4'lük alanı tarar (start_r, start_c sol üst köşe olacak şekilde)"""
        found_ships = []
        for i in range(4):
            for j in range(4):
                r = start_r + i
                c = start_c + j
                if 0 <= r < self.size and 0 <= c < self.size:
                    if self.grid[r][c] in ['S', 'X']:
                        found_ships.append((r, c))
        return found_ships

    def receive_torpedo(self, center_r, center_c):
        """3x3'lük alanı vurur (center_r, center_c tam merkezde olacak şekilde)"""
        hits = []
        for i in range(-1, 2):
            for j in range(-1, 2):
                r = center_r + i
                c = center_c + j
                if 0 <= r < self.size and 0 <= c < self.size:
                    if self.grid[r][c] == 'S':
                        self.grid[r][c] = 'X'
                        hits.append((r, c))
                        for ship in self.ships:
                            if (r, c) in ship.coordinates:
                                ship.hits += 1
                    elif self.grid[r][c] == '~':
                        self.grid[r][c] = 'O'
        return hits

    def is_all_ships_sunk(self):
        return len(self.ships) > 0 and all(ship.is_sunk() for ship in self.ships)
