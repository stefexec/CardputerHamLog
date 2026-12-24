"""Shared look of all screens: status bar and field cards."""
import pygame

from font_util import CompositeFont
from paths import app_path

LOW_BATTERY = 15
LOW_COLOR = (255, 82, 82)
HEADER_HEIGHT = 20


class Hud:
    def __init__(self):
        self.battery = None  # (percent, charging)
        self.clock = ""
        self.font = None  # small font for labels and the status bar

    def load_font(self):
        self.font = CompositeFont(
            app_path("fonts", "DejaVuSansNerdBold.ttf"), 11,
            app_path("fonts", "卓特清雅体.ttf"), fallback_size=13,
        )

    def draw_header(self, screen, theme, title, title_font=None):
        """Clears the screen and draws title, clock and battery."""
        screen.fill(theme.bg_color)
        x = screen.get_width() - 8
        if self.battery:
            percent, charging = self.battery
            low = percent <= LOW_BATTERY and not charging
            color = LOW_COLOR if low else theme.highlight_color if charging else theme.muted_color
            x -= 2
            pygame.draw.rect(screen, color, (x, 8, 2, 4))
            x -= 18
            pygame.draw.rect(screen, color, (x, 5, 18, 10), 1, border_radius=2)
            pygame.draw.rect(screen, color, (x + 2, 7, max(1, round(14 * percent / 100)), 6))
            x = self._right(screen, f"{percent}%", LOW_COLOR if low else theme.text_color, x - 4)
        if self.clock:
            x = self._right(screen, self.clock, theme.text_color, x - 8)
        title_surf = (title_font or self.font).render(title, True, theme.text_color)
        screen.blit(title_surf, (8, 10 - title_surf.get_height() // 2), (0, 0, max(0, x - 14), 30))

    def _right(self, screen, text, color, right):
        surf = self.font.render(text, True, color)
        screen.blit(surf, (right - surf.get_width(), 10 - surf.get_height() // 2))
        return right - surf.get_width()

    def draw_card(self, screen, theme, rect, active=False, accent=None):
        pygame.draw.rect(screen, theme.card_color, rect, border_radius=4)
        if active:
            pygame.draw.rect(screen, accent or theme.highlight_color, rect, 1, border_radius=4)


hud = Hud()
