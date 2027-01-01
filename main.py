"""
2048 - Pink Gummy Bear edition (browser build)
--------------------------------------------
Pygame game that runs on the desktop AND in the browser (pygbag).

What changed for the browser:
  * the main loop and the splash are async: every frame ends with
    `await asyncio.sleep(0)` so the browser can breathe
  * the font is a bundled file (browsers have no system fonts)
  * no sys.exit(): the browser tab is the window
  * the splash can be skipped with a click or any key

Run on the desktop:  python main.py
Build for the web:   pygbag .
"""
import asyncio
import os
import random
import pygame

# Constants
GRID_SIZE = 4
CELL_SIZE = 150
WIDTH, HEIGHT = GRID_SIZE * CELL_SIZE, GRID_SIZE * CELL_SIZE
FPS = 60

ICON_PATH = "assets/images/favicon.png"
LOGO_PATH = "assets/images/Pink_IN.png"
FONT_PATH = "assets/fonts/ComicRelief-Regular.ttf"

# Pastel color palette for a cute, chill vibe.
BACKGROUND_COLOR = (255, 245, 250)  # very soft pinkish white
TILE_COLORS = {
    0: (238, 225, 233),
    2: (255, 192, 203),   # Soft pink
    4: (255, 182, 193),
    8: (255, 105, 180),
    16: (255, 20, 147),
    32: (255, 105, 180),
    64: (219, 112, 147),  # Pale Violet Red
    128: (255, 182, 193),
    256: (255, 192, 203),
    512: (255, 105, 180),
    1024: (255, 20, 147),
    2048: (255, 0, 255),  # Magenta
}
TEXT_COLOR = (80, 50, 70)          # a soft dark tone for text
GRID_LINE_COLOR = (220, 220, 220)

KEY_TO_DIRECTION = {
    pygame.K_UP: "up",
    pygame.K_DOWN: "down",
    pygame.K_LEFT: "left",
    pygame.K_RIGHT: "right",
}


def load_image(path):
    """Load an image, or return None if the file is missing (so the game still runs)."""
    if os.path.exists(path):
        return pygame.image.load(path)
    return None


pygame.init()
icon = load_image(ICON_PATH)
if icon is not None:
    pygame.display.set_icon(icon)
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("2048")
clock = pygame.time.Clock()

# Bundled font (Comic Relief, open license). Browsers have no system fonts,
# so the font file travels with the game. Falls back to pygame's default.
def load_font(size):
    if os.path.exists(FONT_PATH):
        return pygame.font.Font(FONT_PATH, size)
    return pygame.font.Font(None, size + 8)


font = load_font(36)
button_font = load_font(30)
title_font = load_font(60)


class Tile:
    def __init__(self, value, row, col):
        self.value = value
        self.row = row          # Logical (current) row
        self.col = col          # Logical (current) column
        self.x = col * CELL_SIZE
        self.y = row * CELL_SIZE
        # For movement animation
        self.start_x = self.x
        self.start_y = self.y
        self.target_row = row
        self.target_col = col
        self.animation_duration = 0.2  # seconds to move
        self.elapsed = self.animation_duration  # Already in place initially
        # Merge flash animation (a brief flash effect when merging)
        self.merging = False
        self.merge_duration = 0.15  # seconds for flash
        self.merge_elapsed = self.merge_duration

    def set_target(self, target_row, target_col):
        self.start_x = self.x
        self.start_y = self.y
        self.target_row = target_row
        self.target_col = target_col
        self.elapsed = 0.0

    def update_position(self, dt):
        if self.elapsed < self.animation_duration:
            self.elapsed += dt
            if self.elapsed > self.animation_duration:
                self.elapsed = self.animation_duration
            t = self.elapsed / self.animation_duration
            ease = 1 - (1 - t) ** 3  # Ease-out cubic: fast start, soft landing
            target_x = self.target_col * CELL_SIZE
            target_y = self.target_row * CELL_SIZE
            self.x = self.start_x + (target_x - self.start_x) * ease
            self.y = self.start_y + (target_y - self.start_y) * ease
        else:
            self.x = self.target_col * CELL_SIZE
            self.y = self.target_row * CELL_SIZE

        if self.merging:
            self.merge_elapsed += dt
            if self.merge_elapsed >= self.merge_duration:
                self.merge_elapsed = self.merge_duration
                self.merging = False

        return self.elapsed >= self.animation_duration


class Button:
    def __init__(self, text, position, size):
        self.rect = pygame.Rect(position, size)
        self.text = text
        self.default_color = (255, 182, 193)  # Soft Light Pink
        self.hover_color = (255, 105, 180)    # Brighter pink on hover
        self.font = button_font

    def draw(self, screen):
        mouse_pos = pygame.mouse.get_pos()
        color = self.hover_color if self.rect.collidepoint(mouse_pos) else self.default_color
        pygame.draw.rect(screen, color, self.rect, border_radius=10)
        text_surface = self.font.render(self.text, True, TEXT_COLOR)
        text_rect = text_surface.get_rect(center=self.rect.center)
        screen.blit(text_surface, text_rect)


async def splash_screen():
    """Fade the logo in, hold it, then continue. Click or press a key to skip.
    Skipped if the logo file is missing."""
    logo = load_image(LOGO_PATH)
    if logo is None:
        return
    logo = logo.convert_alpha()
    logo_rect = logo.get_rect(center=(WIDTH // 2, HEIGHT // 2))

    fade_seconds = 1.5
    hold_seconds = 3.0
    start = pygame.time.get_ticks()
    while True:
        elapsed = (pygame.time.get_ticks() - start) / 1000.0
        if elapsed >= fade_seconds + hold_seconds:
            break
        for event in pygame.event.get():      # window stays responsive during the splash
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                return                        # skip the splash
            if event.type == pygame.QUIT:
                return
        frame = logo.copy()
        frame.set_alpha(min(255, int(255 * elapsed / fade_seconds)))
        screen.fill((255, 255, 255))
        screen.blit(frame, logo_rect)
        pygame.display.flip()
        clock.tick(FPS)
        await asyncio.sleep(0)                # hand control back to the browser


class Board:
    def __init__(self, grid_size):
        self.grid_size = grid_size
        self.cells = [[None for _ in range(grid_size)] for _ in range(grid_size)]
        self.pending_cells = None  # the grid we are animating TOWARD
        self.animating = False
        self.moved_last = False  # spawn a tile once the slide is over
        self.add_new_tile()
        self.add_new_tile()

    def add_new_tile(self):
        empty = [(r, c) for r in range(self.grid_size)
                 for c in range(self.grid_size) if self.cells[r][c] is None]
        if empty:
            r, c = random.choice(empty)
            self.cells[r][c] = Tile(random.choice([2, 4]), r, c)

    def get_all_tiles(self):
        tiles = []
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if self.cells[r][c]:
                    tiles.append(self.cells[r][c])
        if self.pending_cells:
            for r in range(self.grid_size):
                for c in range(self.grid_size):
                    tile = self.pending_cells[r][c]
                    if tile and tile not in tiles:
                        tiles.append(tile)
        return tiles

    def draw(self, screen):
        # Draw background cells with rounded corners.
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                rect = (col * CELL_SIZE, row * CELL_SIZE, CELL_SIZE, CELL_SIZE)
                pygame.draw.rect(screen, TILE_COLORS[0], rect, border_radius=10)
        tiles = self.get_all_tiles()
        tiles.sort(key=lambda t: t.merging)  # merged tile is drawn on top of the one it absorbed
        for tile in tiles:
            self.draw_tile(screen, tile)
        # Subtle grid lines on top.
        for i in range(self.grid_size + 1):
            pygame.draw.line(screen, GRID_LINE_COLOR, (0, i * CELL_SIZE), (WIDTH, i * CELL_SIZE), 2)
        for j in range(self.grid_size + 1):
            pygame.draw.line(screen, GRID_LINE_COLOR, (j * CELL_SIZE, 0), (j * CELL_SIZE, HEIGHT), 2)

    def draw_tile(self, screen, tile):
        rect = pygame.Rect(int(tile.x), int(tile.y), CELL_SIZE, CELL_SIZE)
        pygame.draw.rect(screen, TILE_COLORS.get(tile.value, (60, 58, 50)), rect, border_radius=10)
        if tile.value:
            text = font.render(str(tile.value), True, TEXT_COLOR)
            text_rect = text.get_rect(center=(tile.x + CELL_SIZE // 2, tile.y + CELL_SIZE // 2))
            screen.blit(text, text_rect)
        if tile.merging:
            alpha = 255 * (1 - (tile.merge_elapsed / tile.merge_duration))
            overlay = pygame.Surface((CELL_SIZE, CELL_SIZE), pygame.SRCALPHA)
            pygame.draw.rect(overlay, (255, 255, 255, int(alpha)), overlay.get_rect(), border_radius=10)
            screen.blit(overlay, (int(tile.x), int(tile.y)))

    def move(self, direction):
        if self.animating:
            return 0, False

        total_gained = 0
        moved = False
        horizontal = direction in ('left', 'right')
        reverse = direction in ('right', 'down')
        new_grid = [[None for _ in range(self.grid_size)] for _ in range(self.grid_size)]

        for k in range(self.grid_size):
            # 1) the tiles of row k (left/right) or column k (up/down), in board order
            if horizontal:
                line = [t for t in self.cells[k] if t]
            else:
                line = [self.cells[r][k] for r in range(self.grid_size) if self.cells[r][k]]

            # 2) turn "right"/"down" into "left"/"up" by reversing
            if reverse:
                line.reverse()

            # 3) merge equal neighbours (each tile merges at most once)
            new_line = []
            merged_pairs = []
            j = 0
            while j < len(line):
                if j + 1 < len(line) and line[j].value == line[j + 1].value:
                    tile = line[j]
                    tile.value *= 2
                    total_gained += tile.value
                    tile.merging = True
                    tile.merge_elapsed = 0.0
                    merged_pairs.append((tile, line[j + 1]))
                    moved = True  # a merge always counts as a move
                    new_line.append(tile)
                    j += 2
                else:
                    new_line.append(line[j])
                    j += 1

            # 4) back to board order, packed against the wall
            if reverse:
                new_line.reverse()
            start = self.grid_size - len(new_line) if reverse else 0
            for index, tile in enumerate(new_line):
                r, c = (k, start + index) if horizontal else (start + index, k)
                new_grid[r][c] = tile
                if (tile.row, tile.col) != (r, c):
                    moved = True
                    tile.set_target(r, c)

            # 5) the tile that got absorbed slides into the merged one
            for survivor, absorbed in merged_pairs:
                absorbed.set_target(survivor.target_row, survivor.target_col)

        if moved:
            self.pending_cells = new_grid  # applied when the animation ends
            self.animating = True
            self.moved_last = True
        return total_gained, moved

    def animate(self, dt):
        still_animating = False
        for tile in self.get_all_tiles():
            if not tile.update_position(dt):
                still_animating = True
        self.animating = still_animating

        # Slide finished -> make the pending grid the real one, then spawn a tile
        if not self.animating and self.pending_cells is not None:
            for row in range(self.grid_size):
                for col in range(self.grid_size):
                    tile = self.pending_cells[row][col]
                    if tile:
                        tile.row = row
                        tile.col = col
            self.cells = self.pending_cells
            self.pending_cells = None
            if self.moved_last:
                self.add_new_tile()
                self.moved_last = False

    def is_game_over(self):
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                if self.cells[row][col] is None:
                    return False
        for row in range(self.grid_size):
            for col in range(self.grid_size - 1):
                tile_a = self.cells[row][col]
                tile_b = self.cells[row][col + 1]
                if tile_a and tile_b and tile_a.value == tile_b.value:
                    return False
        for col in range(self.grid_size):
            for row in range(self.grid_size - 1):
                tile_a = self.cells[row][col]
                tile_b = self.cells[row + 1][col]
                if tile_a and tile_b and tile_a.value == tile_b.value:
                    return False
        return True


class Game:
    def __init__(self):
        self.state = 'start'  # States: 'start', 'playing', 'game_over'
        self.board = None
        self.score = 0
        self.high_score = 0
        self.running = True
        self.start_button = Button("Start", (WIDTH // 2 - 75, HEIGHT // 2 + 50), (150, 50))
        self.retry_button = Button("Restart", (WIDTH // 2 - 75, HEIGHT // 2 + 50), (150, 50))

    def reset(self):
        self.board = Board(GRID_SIZE)
        self.score = 0

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False

            if self.state == 'start':
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.start_button.rect.collidepoint(event.pos):
                        self.reset()
                        self.state = 'playing'

            elif self.state == 'game_over':
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.retry_button.rect.collidepoint(event.pos):
                        self.reset()
                        self.state = 'playing'

            elif self.state == 'playing':
                if event.type == pygame.KEYDOWN and event.key in KEY_TO_DIRECTION:
                    gained, moved = self.board.move(KEY_TO_DIRECTION[event.key])
                    if moved:
                        self.score += gained

    def update(self, dt):
        self.handle_events()
        if self.state == 'playing':
            self.board.animate(dt)
            # Only judge "game over" once the slide is finished and the new tile has spawned
            if not self.board.animating and self.board.is_game_over():
                self.high_score = max(self.high_score, self.score)
                self.state = 'game_over'

    def draw(self):
        screen.fill(BACKGROUND_COLOR)
        if self.state == 'start':
            title = title_font.render("2048", True, TEXT_COLOR)
            screen.blit(title, (WIDTH // 2 - title.get_width() // 2, HEIGHT // 2 - 80))
            self.start_button.draw(screen)
        elif self.state == 'playing':
            self.board.draw(screen)
            score_text = font.render("Score: " + str(self.score), True, TEXT_COLOR)
            screen.blit(score_text, (10, 10))
        elif self.state == 'game_over':
            final_score = font.render("Score: " + str(self.score), True, TEXT_COLOR)
            high_score_text = font.render("High Score: " + str(self.high_score), True, TEXT_COLOR)
            screen.blit(final_score, (WIDTH // 2 - final_score.get_width() // 2, HEIGHT // 2 - 40))
            screen.blit(high_score_text, (WIDTH // 2 - high_score_text.get_width() // 2, HEIGHT // 2))
            self.retry_button.draw(screen)
        pygame.display.flip()

    async def run(self):
        while self.running:
            dt = clock.tick(FPS) / 1000.0  # seconds per frame
            self.update(dt)
            self.draw()
            await asyncio.sleep(0)         # hand control back to the browser


async def main():
    await splash_screen()
    game = Game()
    await game.run()
    pygame.quit()


asyncio.run(main())