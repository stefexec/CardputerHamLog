import pygame
import os
from calendar import monthrange
from flag_utils import get_flag_surface
from language import get_string
from logger import (
    APP_MODE,
    BANDS,
    delete_qso_record,
    get_band_from_freq,
    load_records,
    mode_fields,
    mode_name,
    normalize_mode,
    update_qso_record,
    worked_key,
)
from datetime import datetime
from version import VERSION

def draw_callsign_and_flag(screen, font, callsign, color, center_x, y, flag_sprite_sheet):
    """Draws a callsign with its flag, centered horizontally."""
    if not callsign:
        return

    callsign_surf = font.render(callsign, True, color)
    
    flag_surf = get_flag_surface(callsign, flag_sprite_sheet)

    total_width = callsign_surf.get_width()
    if flag_surf:
        total_width += flag_surf.get_width() + 5

    start_x = center_x - total_width // 2
    
    current_x = start_x
    if flag_surf:
        screen.blit(flag_surf, (current_x, y + (callsign_surf.get_height() - flag_surf.get_height()) // 2))
        current_x += flag_surf.get_width() + 5

    screen.blit(callsign_surf, (current_x, y))

class UIField:
    def __init__(self, rect, label, value=""):
        self.rect, self.label, self.value, self.active = rect, label, value, False

class MainScreen:
    def __init__(self, font, small_font, theme, user_config, lang, app_state, flag_sprite_sheet, on_lookup, on_log_qso, on_mode_select, on_menu_open, on_time_edit):
        self.font = font
        self.small_font = small_font
        self.theme = theme
        self.user_config = user_config
        self.lang = lang
        self.app_state = app_state
        self.flag_sprite_sheet = flag_sprite_sheet
        
        self.on_lookup = on_lookup
        self.on_log_qso = on_log_qso
        self.on_mode_select = on_mode_select
        self.on_menu_open = on_menu_open
        self.on_time_edit = on_time_edit

        self.fields = self.build_fields()
        self.bottom_nav = [pygame.Rect(10, 138, 240, 25), pygame.Rect(255, 138, 25, 25), pygame.Rect(285, 138, 25, 25)]
        self.bottom_focus = 0
        self.is_auto_time = True
        self.qso_datetime = None
        self.active_pos = [0, 0]
        self.main_grid_active = True
        self.fields[0][0].active = True
        self.clear_on_next_input = True
        self.cursor_timer = 0
        self.worked = {}

    def build_fields(self):
        sota_active = self.user_config.get("sota_mode", "0") == "1"
        pota_active = self.user_config.get("pota_mode", "0") == "1"
        contest_active = self.user_config.get("contest_mode", "0") == "1"
        base_fields = [
            [UIField(pygame.Rect(10, 23, 140, 25), get_string(self.lang, "callsign")), UIField(pygame.Rect(0, 0, 0, 0), "lookup", ""), UIField(pygame.Rect(170, 23, 140, 25), get_string(self.lang, "freq"), self.app_state["freq"])],
            [UIField(pygame.Rect(10,63,65,25), get_string(self.lang, "rst_s"), "59"), UIField(pygame.Rect(85,63,65,25), get_string(self.lang, "rst_r"), "59"), UIField(pygame.Rect(170,63,140,25), get_string(self.lang, "mode"), self.app_state["mode"])]
        ]
        if sota_active:
            base_fields.append([UIField(pygame.Rect(10,103,140,25), get_string(self.lang, "my_sota"), self.app_state.get("my_sota", "")), UIField(pygame.Rect(170,103,140,25), get_string(self.lang, "sota_ref"), self.app_state.get("sota_ref", ""))])
        elif pota_active:
            base_fields.append([UIField(pygame.Rect(10,103,140,25), get_string(self.lang, "my_pota"), self.app_state.get("my_pota", "")), UIField(pygame.Rect(170,103,140,25), get_string(self.lang, "pota_ref"), self.app_state.get("pota_ref", ""))])
        elif contest_active:
            base_fields.append([UIField(pygame.Rect(10,103,140,25), get_string(self.lang, "stx"), self.app_state.get("stx_string", "001")), UIField(pygame.Rect(170,103,140,25), get_string(self.lang, "srx"), self.app_state.get("srx_string", ""))])
        self.extra_mode = (sota_active, pota_active, contest_active)
        base_fields.append([None, None, None]) # Dummy row
        return base_fields

    def update_fields(self):
        """Rebuilds the fields after a settings change without losing what was typed."""
        old_fields, old_extra_mode = self.fields, self.extra_mode
        self.fields = self.build_fields()
        keep_rows = len(self.fields) - 1 if self.extra_mode == old_extra_mode else 2
        for new_row, old_row in zip(self.fields[:keep_rows], old_fields):
            for new_field, old_field in zip(new_row, old_row):
                new_field.value, new_field.active = old_field.value, old_field.active
        
        if self.main_grid_active and self.active_pos[0] >= len(self.fields) - 1:
            self.active_pos[0] = len(self.fields) - 2
            self.active_pos[1] = 0
            for r in self.fields:
                for f in r:
                    if f: f.active = False
            self.fields[self.active_pos[0]][self.active_pos[1]].active = True

    def is_dupe(self, call):
        """Contests count a station once per band and mode, otherwise any earlier QSO counts."""
        worked = self.worked.get(call.strip().upper())
        if worked and self.user_config.get("contest_mode", "0") == "1":
            band = get_band_from_freq(self.fields[0][2].value)
            return worked_key(band, mode_fields(self.fields[1][2].value)) in worked
        return bool(worked)

    def handle_event(self, event):
        active_field = None
        if self.main_grid_active:
            current_row = self.fields[self.active_pos[0]]
            if self.active_pos[1] < len(current_row):
                active_field = current_row[self.active_pos[1]]

        if event.key == pygame.K_TAB:
            if active_field: active_field.active = False
            self.clear_on_next_input = True
            positions = []
            max_row = len(self.fields) - 2
            for r in range(max_row + 1):
                for c, f in enumerate(self.fields[r]):
                    if f is not None:
                        positions.append((True, r, c))
            for b in range(3):
                positions.append((False, 0, b))
            cur = (True, self.active_pos[0], self.active_pos[1]) if self.main_grid_active else (False, 0, self.bottom_focus)
            idx = positions.index(cur) if cur in positions else 0
            step = -1 if (getattr(event, "mod", 0) & pygame.KMOD_SHIFT) else 1
            nxt = positions[(idx + step) % len(positions)]
            self.main_grid_active = nxt[0]
            if self.main_grid_active:
                self.active_pos = [nxt[1], nxt[2]]
                self.fields[nxt[1]][nxt[2]].active = True
            else:
                self.bottom_focus = nxt[2]
            return "active"

        if event.key in (pygame.K_DOWN, pygame.K_UP, pygame.K_RIGHT, pygame.K_LEFT):
            if active_field: active_field.active = False
            self.clear_on_next_input = True
            if self.main_grid_active:
                max_row = len(self.fields) - 2
                if event.key == pygame.K_DOWN and self.active_pos[0] == max_row: self.main_grid_active = False
                else:
                    if event.key == pygame.K_DOWN: self.active_pos[0]=min(max_row, self.active_pos[0]+1)
                    elif event.key == pygame.K_UP: self.active_pos[0]=max(0, self.active_pos[0]-1)
                    elif event.key == pygame.K_RIGHT: self.active_pos[1]+=1
                    elif event.key == pygame.K_LEFT: self.active_pos[1]-=1
                    row_len = len([f for f in self.fields[self.active_pos[0]] if f is not None])
                    if row_len > 0:
                        self.active_pos[1] = (self.active_pos[1] + row_len) % row_len
                    else:
                        self.active_pos[1] = 0
            else:
                max_row = len(self.fields) - 2
                if event.key == pygame.K_UP: self.main_grid_active=True; self.active_pos=[max_row, min(self.bottom_focus, len([f for f in self.fields[max_row] if f is not None])-1)]
                elif event.key == pygame.K_RIGHT: self.bottom_focus=(self.bottom_focus+1)%3
                elif event.key == pygame.K_LEFT: self.bottom_focus=(self.bottom_focus-1+3)%3
            
            if self.main_grid_active:
                current_row = self.fields[self.active_pos[0]]
                if self.active_pos[1] < len(current_row) and current_row[self.active_pos[1]]:
                    current_row[self.active_pos[1]].active = True
            return "active"

        elif event.key == pygame.K_RETURN:
            if active_field and active_field.label == "lookup":
                callsign_to_lookup = self.fields[0][0].value
                if callsign_to_lookup.strip():
                    self.on_lookup(callsign_to_lookup.strip().upper())
            elif active_field and active_field.label == get_string(self.lang, "callsign"):
                call,freq,mode = self.fields[0][0].value,self.fields[0][2].value,self.fields[1][2].value
                band = get_band_from_freq(freq)
                if call.strip():
                    my_sota, sota_ref, my_pota, pota_ref, stx_str, srx_str = "", "", "", "", "", ""
                    if len(self.fields) > 3:
                        if self.user_config.get("sota_mode", "0") == "1": my_sota, sota_ref = self.fields[2][0].value, self.fields[2][1].value
                        elif self.user_config.get("pota_mode", "0") == "1": my_pota, pota_ref = self.fields[2][0].value, self.fields[2][1].value
                        elif self.user_config.get("contest_mode", "0") == "1": stx_str, srx_str = self.fields[2][0].value, self.fields[2][1].value
                    
                    qso_data = {
                        "call": call, "rst_s": self.fields[1][0].value, "rst_r": self.fields[1][1].value, "band": band, "mode": mode, "freq": freq, 
                        "qso_datetime": self.qso_datetime, "my_sota": my_sota, "sota_ref": sota_ref, "my_pota": my_pota, "pota_ref": pota_ref, 
                        "stx_str": stx_str, "srx_str": srx_str
                    }
                    self.on_log_qso(qso_data)
            elif active_field and active_field.label == get_string(self.lang, "mode"): 
                self.on_mode_select()
            elif not self.main_grid_active:
                if self.bottom_focus == 0: self.on_time_edit()
                elif self.bottom_focus == 1: self.is_auto_time = not self.is_auto_time
                elif self.bottom_focus == 2: self.on_menu_open()
            return "active"
            
        elif event.key == pygame.K_BACKSPACE and active_field and active_field.label != "lookup": 
            self.clear_on_next_input=False
            active_field.value=active_field.value[:-1]
            return "active"
            
        elif active_field and active_field.label != "lookup" and event.unicode and event.unicode.isprintable():
            char = event.unicode.upper()
            val = "" if self.clear_on_next_input else active_field.value
            if active_field.label == get_string(self.lang, "freq"):
                decimals = val.replace(',', '.').partition('.')[2]
                accepted = (char.isdigit() and len(decimals) < 6) or (char in '.,' and '.' not in val and ',' not in val)
            elif active_field.label in [get_string(self.lang, "rst_s"), get_string(self.lang, "rst_r")]:
                # 59, 599 (CW) or a signal report in dB such as -12 (digital modes)
                accepted = len(val) < 3 and (char.isdigit() or (char in '+-' and not val))
            else:
                accepted = True
            if accepted:
                active_field.value, self.clear_on_next_input = val + char, False
            return "active"

        return None

    def draw(self, screen):
        self.cursor_timer += 1
        screen.fill(self.theme.bg_color)
        lookup_icon_active = self.main_grid_active and self.active_pos == [0, 1]
        
        for r_idx, r in enumerate(self.fields):
            if r_idx == len(self.fields) - 1: continue
            for f_idx, f in enumerate(r):
                if f:
                    if f.label == "lookup": continue

                    # 1. Draw labels and decorations
                    if f.label == get_string(self.lang, "freq"):
                        band_val = get_band_from_freq(f.value)
                        display_label = f"{f.label} [{band_val}]" if band_val and band_val != "N/A" else f.label
                        l_surf = self.small_font.render(display_label, True, self.theme.text_color)
                        screen.blit(l_surf, (f.rect.x, f.rect.y-14))
                    elif f.label == get_string(self.lang, "callsign"):
                        l_surf = self.small_font.render(f.label, True, self.theme.text_color)
                        screen.blit(l_surf, (f.rect.x, f.rect.y-14))
                        
                        lookup_icon_rect = pygame.Rect(f.rect.x + l_surf.get_width() + 5, f.rect.y - 14, 20, 14)
                        icon_color = self.theme.highlight_color if lookup_icon_active else self.theme.text_color
                        lookup_surf = self.small_font.render("󰍉", True, icon_color)
                        screen.blit(lookup_surf, lookup_icon_rect)
                        if lookup_icon_active:
                            pygame.draw.rect(screen, self.theme.highlight_color, lookup_icon_rect.inflate(4,4), 1, border_radius=3)

                        current_flag_surf = get_flag_surface(f.value, self.flag_sprite_sheet)
                        if current_flag_surf:
                            screen.blit(current_flag_surf, (lookup_icon_rect.right + 5, f.rect.y - 14))
                    else:
                        l_surf = self.small_font.render(f.label, True, self.theme.text_color)
                        screen.blit(l_surf, (f.rect.x, f.rect.y-14))

                    # 2. Draw field boxes and values
                    b_color = self.theme.highlight_color if f.active else self.theme.box_color
                    pygame.draw.rect(screen, b_color, f.rect, 2, border_radius=3)
                    
                    final_color = self.theme.text_color
                    if f.label == get_string(self.lang, "callsign"):
                        if self.is_dupe(f.value):
                            final_color = self.theme.dupe_color
                        elif f.value and f.active:
                            final_color = self.theme.typing_color
                    
                    v_surf = self.font.render(f.value, True, final_color)
                    
                    text_render_rect = f.rect.inflate(-10, 0)
                    text_y = f.rect.centery - v_surf.get_height() // 2

                    if v_surf.get_width() > text_render_rect.width:
                        x_offset = text_render_rect.width - v_surf.get_width()
                        screen.set_clip(text_render_rect)
                        screen.blit(v_surf, (text_render_rect.x + x_offset, text_y))
                        screen.set_clip(None)
                        cursor_x = text_render_rect.right
                    else:
                        screen.blit(v_surf, (text_render_rect.x, text_y))
                        cursor_x = text_render_rect.x + v_surf.get_width()

                    if f.active and self.cursor_timer % 60 < 30:
                        pygame.draw.line(screen, self.theme.text_color, (cursor_x, f.rect.y + 5), (cursor_x, f.rect.bottom - 5), 2)

        
        time_b_color = self.theme.highlight_color if not self.main_grid_active and self.bottom_focus==0 else self.theme.box_color
        auto_b_color = self.theme.highlight_color if not self.main_grid_active and self.bottom_focus==1 else self.theme.box_color
        menu_b_color = self.theme.highlight_color if not self.main_grid_active and self.bottom_focus==2 else self.theme.box_color
        pygame.draw.rect(screen, time_b_color, self.bottom_nav[0], 2, border_radius=3)
        pygame.draw.rect(screen, auto_b_color, self.bottom_nav[1], 2, border_radius=3)
        pygame.draw.rect(screen, menu_b_color, self.bottom_nav[2], 2, border_radius=3)
        time_str = self.qso_datetime.strftime("%Y-%m-%d %H:%M:%S UTC") if isinstance(self.qso_datetime, datetime) else "AUTO"
        time_surf = self.small_font.render(time_str, True, self.theme.text_color); screen.blit(time_surf, (self.bottom_nav[0].x+10, self.bottom_nav[0].centery - time_surf.get_height()//2))
        
        auto_icon_color = self.theme.highlight_color if self.is_auto_time else self.theme.text_color
        auto_surf = self.font.render("◷", True, auto_icon_color)
        screen.blit(auto_surf, (self.bottom_nav[1].centerx - auto_surf.get_width()//2, self.bottom_nav[1].centery - auto_surf.get_height()//2 - 2))
        
        menu_surf = self.font.render("≡", True, self.theme.text_color)
        screen.blit(menu_surf, (self.bottom_nav[2].centerx - menu_surf.get_width()//2, self.bottom_nav[2].centery - menu_surf.get_height()//2))

def step_datetime(dt, part, delta):
    """Moves one part of a datetime, wrapping at its limits and keeping the date valid."""
    if part == "hour": return dt.replace(hour=(dt.hour + delta) % 24)
    if part == "minute": return dt.replace(minute=(dt.minute + delta) % 60)
    if part == "day": return dt.replace(day=(dt.day - 1 + delta) % monthrange(dt.year, dt.month)[1] + 1)
    year, month = dt.year, dt.month
    if part == "year": year = max(1900, min(2100, year + delta))
    else: month = (month - 1 + delta) % 12 + 1
    return dt.replace(year=year, month=month, day=min(dt.day, monthrange(year, month)[1]))

class DateSelector:
    PARTS = ("year", "month", "day")

    def __init__(self, dt, font, small_font, theme):
        self.dt, self.font, self.small_font, self.theme = dt, font, small_font, theme
        self.active_part = 0
        self.rect = pygame.Rect(40, 40, 240, 80)

    def handle_event(self, event):
        if event.key == pygame.K_RIGHT: self.active_part = (self.active_part + 1) % 3
        elif event.key == pygame.K_LEFT: self.active_part = (self.active_part - 1 + 3) % 3
        elif event.key == pygame.K_UP: self.dt = step_datetime(self.dt, self.PARTS[self.active_part], 1)
        elif event.key == pygame.K_DOWN: self.dt = step_datetime(self.dt, self.PARTS[self.active_part], -1)
        if event.key == pygame.K_RETURN: return self.dt
        if event.key == pygame.K_ESCAPE: return None
        return "active"

    def draw(self, screen):
        pygame.draw.rect(screen, self.theme.popup_bg_color, self.rect, border_radius=5)
        pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        date_str = self.dt.strftime("%Y-%m-%d")
        date_surf = self.font.render(date_str, True, self.theme.text_color)
        screen.blit(date_surf, (self.rect.centerx - date_surf.get_width()//2, self.rect.centery - date_surf.get_height()//2))
        
        y_pos = self.rect.centerx - date_surf.get_width()//2 + self.font.size("20")[0]
        m_pos = self.rect.centerx - date_surf.get_width()//2 + self.font.size("2023-")[0] + self.font.size("0")[0]
        d_pos = self.rect.centerx - date_surf.get_width()//2 + self.font.size("2023-10-")[0] + self.font.size("0")[0]
        
        positions = [y_pos, m_pos, d_pos]
        x = positions[self.active_part]
        y = self.rect.centery - date_surf.get_height()//2
        
        up_arrow = self.small_font.render("▲", True, self.theme.highlight_color)
        down_arrow = self.small_font.render("▼", True, self.theme.highlight_color)
        
        screen.blit(up_arrow, (x - up_arrow.get_width()//2, y - 20))
        screen.blit(down_arrow, (x - down_arrow.get_width()//2, y + 25))

class TimeEditor:
    PARTS = ("hour", "minute", "year", "month", "day")

    def __init__(self, dt, font, small_font, theme):
        self.dt, self.font, self.small_font, self.theme = dt, font, small_font, theme
        self.active_part = 0
        self.rect = pygame.Rect(40, 30, 240, 110)
        
    def handle_event(self, event):
        if event.key == pygame.K_RIGHT: self.active_part = (self.active_part + 1) % 5
        elif event.key == pygame.K_LEFT: self.active_part = (self.active_part - 1 + 5) % 5
        elif event.key == pygame.K_UP: self.dt = step_datetime(self.dt, self.PARTS[self.active_part], 1)
        elif event.key == pygame.K_DOWN: self.dt = step_datetime(self.dt, self.PARTS[self.active_part], -1)
        if event.key == pygame.K_RETURN: return self.dt
        if event.key == pygame.K_ESCAPE: return None
        return "active"
        
    def draw(self, screen):
        pygame.draw.rect(screen, self.theme.popup_bg_color, self.rect, border_radius=5)
        pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        time_str, date_str = self.dt.strftime("%H:%M"), self.dt.strftime("%Y-%m-%d")
        time_surf, date_surf = self.font.render(time_str, True, self.theme.text_color), self.font.render(date_str, True, self.theme.text_color)
        screen.blit(time_surf, (self.rect.centerx - time_surf.get_width()//2, self.rect.y + 15))
        screen.blit(date_surf, (self.rect.centerx - date_surf.get_width()//2, self.rect.y + 50))
        h, m = self.rect.centerx-time_surf.get_width()//2+self.font.size("0")[0], self.rect.centerx-time_surf.get_width()//2+self.font.size("00:")[0]+self.font.size("0")[0]
        y_pos, m_pos, d_pos = self.rect.centerx-date_surf.get_width()//2+self.font.size("20")[0], self.rect.centerx-date_surf.get_width()//2+self.font.size("2023-")[0]+self.font.size("0")[0], self.rect.centerx-date_surf.get_width()//2+self.font.size("2023-10-")[0]+self.font.size("0")[0]
        x, y = [h,m,y_pos,m_pos,d_pos][self.active_part], [self.rect.y+15]*2+[self.rect.y+50]*3
        up, down = self.small_font.render("▲", True, self.theme.highlight_color), self.small_font.render("▼", True, self.theme.highlight_color)
        screen.blit(up, (x-up.get_width()//2, y[self.active_part]-15)); screen.blit(down, (x-down.get_width()//2, y[self.active_part]+25))

class ModeSelector:
    MODES = {"PHONE":["FM","NFM","AM","NAM","SSB","LSB","USB"],"CW":["CW","CW-R"],"DIGITALVOICE":["DMR","DSTAR","C4FM","P25","FUSION"],"DIGITAL":["RTTY","PSK","PSK31","PSK63","FT8","FT4","JT65","JT9","JS8"],"IMAGE":["SSTV"]}
    def __init__(self, font, small_font, theme):
        self.font, self.small_font, self.theme = font, small_font, theme
        self.rect = pygame.Rect(30,10,260,150)
        self.items = [item for cat,modes in self.MODES.items() for item in [("category",f"-[ {cat} ]-")] + [("mode",mode) for mode in modes]]
        self.active_index, self.scroll_offset = 1, 0
        self.max_visible = (self.rect.height-20)//20
        
    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE: return None
        if event.key == pygame.K_DOWN:
            self.active_index = min(len(self.items)-1, self.active_index+1)
            if self.items[self.active_index][0] == "category": self.active_index = min(len(self.items)-1, self.active_index+1)
        elif event.key == pygame.K_UP:
            self.active_index = max(0, self.active_index-1)
            if self.items[self.active_index][0] == "category": self.active_index = max(1, self.active_index-1)
        if self.active_index == 1: self.scroll_offset = 0
        elif self.active_index < self.scroll_offset: self.scroll_offset = self.active_index
        elif self.active_index >= self.scroll_offset+self.max_visible: self.scroll_offset = self.active_index-self.max_visible+1
        if event.key == pygame.K_RETURN and self.items[self.active_index][0] == "mode": return self.items[self.active_index][1]
        return "active"
        
    def draw(self, screen):
        pygame.draw.rect(screen, self.theme.popup_bg_color, self.rect, border_radius=5); pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        y = self.rect.y + 10
        for i, (typ, name) in enumerate(self.items[self.scroll_offset:self.scroll_offset+self.max_visible]):
            idx = self.scroll_offset+i
            if typ == "category": surf = self.small_font.render(name, True, self.theme.popup_border_color); screen.blit(surf, (self.rect.centerx-surf.get_width()//2, y))
            else: color = self.theme.highlight_color if idx == self.active_index else self.theme.text_color; surf = self.font.render(name, True, color); screen.blit(surf, (self.rect.x+20, y))
            y += 20
        if len(self.items) > self.max_visible:
            track_h = self.rect.height-10; track = pygame.Rect(self.rect.right-12, self.rect.top+5, 7, track_h); pygame.draw.rect(screen, self.theme.scrollbar_track_color, track, border_radius=3)
            handle_h = max(10, track_h*(self.max_visible/len(self.items))); scroll_perc = self.scroll_offset/(len(self.items)-self.max_visible)
            handle_y = track.y+(track_h-handle_h)*scroll_perc; handle = pygame.Rect(track.x, handle_y, 7, handle_h); pygame.draw.rect(screen, self.theme.scrollbar_handle_color, handle, border_radius=3)

class MenuBase:
    def __init__(self, font, small_font, theme, lang, title, items, flag_sprite_sheet=None):
        self.font = font
        self.small_font = small_font
        self.theme = theme
        self.lang = lang
        self.title = title
        self.items = items
        self.flag_sprite_sheet = flag_sprite_sheet
        self.active_index = 0
        self.scroll_offset = 0
        self.max_visible = 3

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key == pygame.K_DOWN:
            self.active_index = min(len(self.items) - 1, self.active_index + 1)
        elif event.key == pygame.K_UP:
            self.active_index = max(0, self.active_index - 1)

        if self.active_index < self.scroll_offset:
            self.scroll_offset = self.active_index
        elif self.active_index >= self.scroll_offset + self.max_visible:
            self.scroll_offset = self.active_index - self.max_visible + 1

        if event.key == pygame.K_RETURN:
            return self.items[self.active_index]["action"]
        return "active"

    def draw(self, screen):
        screen.fill(self.theme.bg_color)
        title_surf = self.font.render(self.title, True, self.theme.text_color)
        screen.blit(title_surf, (screen.get_width() // 2 - title_surf.get_width() // 2, 10))
        y = 40
        for i, item in enumerate(self.items[self.scroll_offset:self.scroll_offset + self.max_visible]):
            idx = self.scroll_offset + i
            color = self.theme.highlight_color if idx == self.active_index else self.theme.box_color
            box_rect = pygame.Rect(40, y, 240, 35)
            pygame.draw.rect(screen, color, box_rect, 2, border_radius=5)

            label_x = box_rect.x + 10
            if "icon" in item:
                icon_surf = self.font.render(item["icon"], True, color)
                screen.blit(icon_surf, (box_rect.x + 10, box_rect.centery - icon_surf.get_height() // 2))
                label_x = box_rect.x + 40
            
            if item.get("flag") and self.flag_sprite_sheet:
                pass

            label_surf = self.font.render(item["label"], True, self.theme.text_color)
            screen.blit(label_surf, (label_x, box_rect.centery - label_surf.get_height() // 2))
            y += 40

        if len(self.items) > self.max_visible:
            track_h = self.max_visible * 40 - 5
            track = pygame.Rect(290, 40, 7, track_h)
            pygame.draw.rect(screen, self.theme.scrollbar_track_color, track, border_radius=3)
            handle_h = max(10, track_h * (self.max_visible / len(self.items)))
            scroll_perc = self.scroll_offset / (len(self.items) - self.max_visible) if len(self.items) > self.max_visible else 0
            handle_y = track.y + (track_h - handle_h) * scroll_perc
            handle = pygame.Rect(track.x, handle_y, 7, handle_h)
            pygame.draw.rect(screen, self.theme.scrollbar_handle_color, handle, border_radius=3)


class SettingsMenu(MenuBase):
    def __init__(self, font, small_font, lang="en", flag_sprite_sheet=None, theme=None):
        items = [
            {"icon": "", "label": get_string(lang, "log_settings"), "action": "log_settings"},
            {"icon": "󰀖", "label": get_string(lang, "lookup"), "action": "lookup_settings"},
            {"icon": "󱓡", "label": get_string(lang, "modes"), "action": "mode_settings"},
            {"icon": "", "label": get_string(lang, "theme"), "action": "theme_settings"},
            {"icon": "", "label": get_string(lang, "language"), "action": "language_settings", "flag": True},
        ]
        title = get_string(lang, "settings_categories")
        super().__init__(font, small_font, theme, lang, title, items, flag_sprite_sheet)

class TextInputPopup:
    def __init__(self, font, small_font, theme, initial_text, title):
        self.font = font
        self.small_font = small_font
        self.theme = theme
        self.text = str(initial_text) if initial_text else ""
        self.title = title
        self.rect = pygame.Rect(10, 35, 300, 100)
        self.cursor_timer = 0
        
    def handle_event(self, event):
        if event.key == pygame.K_RETURN:
            return self.text
        if event.key == pygame.K_ESCAPE:
            return "cancel"
        if event.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
        elif event.unicode.isprintable():
            self.text += event.unicode
        return None

    def draw(self, screen):
        self.cursor_timer += 1
        pygame.draw.rect(screen, self.theme.popup_bg_color, self.rect, border_radius=5)
        pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        
        title_surf = self.small_font.render(self.title, True, self.theme.text_color)
        screen.blit(title_surf, (self.rect.centerx - title_surf.get_width()//2, self.rect.y + 10))
        
        text_rect = pygame.Rect(self.rect.x + 10, self.rect.y + 40, self.rect.width - 20, 30)
        pygame.draw.rect(screen, self.theme.box_color, text_rect, border_radius=3)
        pygame.draw.rect(screen, self.theme.highlight_color, text_rect, 2, border_radius=3)
        
        text_surf = self.small_font.render(self.text, True, self.theme.text_color)
        
        text_render_rect = text_rect.inflate(-10, 0)
        
        if text_surf.get_width() > text_render_rect.width:
            x_offset = text_render_rect.width - text_surf.get_width()
            screen.set_clip(text_render_rect)
            screen.blit(text_surf, (text_render_rect.x + x_offset, text_rect.y + (text_rect.height - text_surf.get_height()) // 2))
            screen.set_clip(None)
            cursor_x = text_render_rect.right
        else:
            screen.blit(text_surf, (text_render_rect.x, text_rect.y + (text_rect.height - text_surf.get_height()) // 2))
            cursor_x = text_render_rect.x + text_surf.get_width()
            
        if self.cursor_timer % 60 < 30:
            pygame.draw.line(screen, self.theme.text_color, (cursor_x, text_rect.y + 5), (cursor_x, text_rect.bottom - 5), 2)

class SettingsScreenBase:
    def __init__(self, user_config, font, small_font, title, settings, buttons=None, flag_sprite_sheet=None, theme=None):
        self.user_config = user_config
        self.font, self.small_font = font, small_font
        self.title = title
        self.settings = settings
        self.buttons = buttons if buttons else []
        self.flag_sprite_sheet = flag_sprite_sheet
        self.theme = theme
        
        self.active_setting = 0
        self.active_button = 0
        self.focus_on_buttons = False
        self.edit_mode = False
        self.scroll_offset = 0
        self.max_visible_items = 4
        self.row_start_offset = 35
        self.row_step = 28
        self.button_height = 30
        self.button_bottom_margin = 40
        self.rect = pygame.Rect(10, 10, 300, 150)
        self.popup = None
        self.cursor_timer = 0

    def values(self):
        return {s["key"]: s["value"] for s in self.settings}

    def handle_event(self, event):
        if self.popup is not None:
            res = self.popup.handle_event(event)
            if res is not None:
                if res != "cancel":
                    self.settings[self.active_setting]["value"] = res
                self.popup = None
            return "active"

        if event.key == pygame.K_ESCAPE: 
            return self.values()
        
        if self.edit_mode:
            setting = self.settings[self.active_setting]
            if event.key == pygame.K_RETURN: self.edit_mode = False
            elif event.key == pygame.K_BACKSPACE and setting["type"] in ("text", "password"): 
                setting["value"] = setting["value"][:-1]
            elif event.unicode.isprintable() and setting["type"] in ("text", "password"): 
                setting["value"] += event.unicode
            return "active"

        if self.focus_on_buttons:
            if event.key == pygame.K_UP:
                self.focus_on_buttons = False
            elif event.key == pygame.K_RIGHT:
                self.active_button = (self.active_button + 1) % len(self.buttons)
            elif event.key == pygame.K_LEFT:
                self.active_button = (self.active_button - 1 + len(self.buttons)) % len(self.buttons)
            elif event.key == pygame.K_RETURN:
                return self.buttons[self.active_button]["action"]
        else:
            if event.key == pygame.K_DOWN:
                if self.active_setting == len(self.settings) - 1 and self.buttons:
                    self.focus_on_buttons = True
                else:
                    self.active_setting = (self.active_setting + 1) % len(self.settings)
            elif event.key == pygame.K_UP:
                self.active_setting = (self.active_setting - 1 + len(self.settings)) % len(self.settings)
            elif event.key == pygame.K_RETURN:
                setting = self.settings[self.active_setting]
                if setting["type"] == "checkbox":
                    current_val = setting["value"]
                    new_val = "1" if current_val == "0" else "0"
                    setting["value"] = new_val
                    if new_val == "1":
                        if setting["key"] == "sota_mode":
                            for s in self.settings:
                                if s["key"] in ("pota_mode", "contest_mode"): s["value"] = "0"
                        elif setting["key"] == "pota_mode":
                            for s in self.settings:
                                if s["key"] in ("sota_mode", "contest_mode"): s["value"] = "0"
                        elif setting["key"] == "contest_mode":
                            for s in self.settings:
                                if s["key"] in ("sota_mode", "pota_mode"): s["value"] = "0"

                        if setting["key"].startswith("lang_"):
                            for s in self.settings:
                                if s["key"].startswith("lang_") and s["key"] != setting["key"]:
                                    s["value"] = "0"
                elif setting["type"] == "options":
                    options = setting["options"]
                    current_index = options.index(setting["value"]) if setting["value"] in options else -1
                    setting["value"] = options[(current_index + 1) % len(options)]
                elif setting["type"] == "path":
                    self.popup = TextInputPopup(self.font, self.small_font, self.theme, setting["value"], setting["label"])
                else:
                    self.edit_mode = True
            
            if self.active_setting < self.scroll_offset:
                self.scroll_offset = self.active_setting
            elif self.active_setting >= self.scroll_offset + self.max_visible_items:
                self.scroll_offset = self.active_setting - self.max_visible_items + 1

        return "active"
        
    def draw(self, screen):
        self.cursor_timer += 1
        screen.fill(self.theme.bg_color)
        title_surf = self.font.render(self.title, True, self.theme.text_color)
        screen.blit(title_surf, (self.rect.centerx - title_surf.get_width()//2, self.rect.y + 5))
        
        y = self.rect.y + self.row_start_offset
        for i, setting in enumerate(self.settings[self.scroll_offset:self.scroll_offset+self.max_visible_items]):
            actual_index = self.scroll_offset + i
            color = self.theme.highlight_color if actual_index == self.active_setting and not self.focus_on_buttons else self.theme.box_color
            
            label_x = self.rect.x + 10
            
            if setting.get("flag_call") and self.flag_sprite_sheet:
                flag_surf = get_flag_surface(setting["flag_call"], self.flag_sprite_sheet)
                if flag_surf:
                    screen.blit(flag_surf, (label_x, y + (24 - flag_surf.get_height()) // 2))
                    label_x += flag_surf.get_width() + 5

            label_surf = self.small_font.render(setting["label"], True, color)
            label_y = y + (24 - label_surf.get_height()) // 2
            screen.blit(label_surf, (label_x, label_y))
            
            value_x_pos = self.rect.x + 105
            value_width = self.rect.width - 125
            if len(self.settings) > self.max_visible_items:
                value_width = self.rect.width - 135

            if setting["type"] == "checkbox":
                cb_surf = self.font.render("☑" if setting["value"] == "1" else "☐", True, self.theme.text_color)
                screen.blit(cb_surf, (self.rect.centerx - cb_surf.get_width()//2, y))
            elif setting["type"] == "options":
                value_rect = pygame.Rect(value_x_pos, y, value_width, 24)
                border_color = self.theme.highlight_color if actual_index == self.active_setting else color
                pygame.draw.rect(screen, border_color, value_rect, 2, border_radius=3)
                
                value_surf = self.small_font.render(str(setting["value"]), True, self.theme.text_color)
                text_y = value_rect.y + (value_rect.height - value_surf.get_height()) // 2
                screen.blit(value_surf, (value_rect.x + 5, text_y))
            else:
                value_rect = pygame.Rect(value_x_pos, y, value_width, 24)
                is_active_setting = actual_index == self.active_setting and not self.focus_on_buttons
                is_editing = is_active_setting and self.edit_mode

                border_color = self.theme.highlight_color if is_active_setting else self.theme.box_color
                pygame.draw.rect(screen, border_color, value_rect, 2, border_radius=3)
                
                display_value = str(setting["value"])
                if setting["type"] == "password" and not is_editing:
                    display_value = "*" * len(display_value)
                elif setting["type"] == "path":
                    filename = os.path.basename(display_value) if display_value else ""
                    if not filename and display_value:
                        filename = os.path.basename(display_value.rstrip('/\\'))
                    if not filename:
                        filename = display_value
                    
                    if display_value and display_value != filename:
                        display_value = ".../" + filename
                    else:
                        display_value = filename

                value_surf = self.small_font.render(display_value, True, self.theme.text_color)
                text_y = value_rect.y + (value_rect.height - value_surf.get_height()) // 2
                
                text_render_rect = value_rect.inflate(-10, 0)

                if value_surf.get_width() > text_render_rect.width:
                    x_offset = text_render_rect.width - value_surf.get_width()
                    screen.set_clip(text_render_rect)
                    screen.blit(value_surf, (text_render_rect.x + x_offset, text_y))
                    screen.set_clip(None)
                    cursor_x = text_render_rect.right
                else:
                    screen.blit(value_surf, (text_render_rect.x, text_y))
                    cursor_x = text_render_rect.x + value_surf.get_width()

                if is_editing and self.cursor_timer % 60 < 30:
                    pygame.draw.line(screen, self.theme.text_color, (cursor_x, value_rect.y + 5), (cursor_x, value_rect.bottom - 5), 2)
            
            y += self.row_step
            
        if self.buttons:
            button_y = self.rect.bottom - self.button_bottom_margin
            button_width = (self.rect.width - (len(self.buttons) + 1) * 10) / len(self.buttons)
            for i, button in enumerate(self.buttons):
                button_rect = pygame.Rect(self.rect.x + 10 + i * (button_width + 10), button_y, button_width, self.button_height)
                color = self.theme.highlight_color if i == self.active_button and self.focus_on_buttons else self.theme.box_color
                pygame.draw.rect(screen, color, button_rect, 2, border_radius=5)
                label_surf = self.small_font.render(button["label"], True, color)
                screen.blit(label_surf, (button_rect.centerx - label_surf.get_width()//2, button_rect.centery - label_surf.get_height()//2))

        if len(self.settings) > self.max_visible_items:
            track_top = self.rect.y + self.row_start_offset if self.buttons else self.rect.top + 25
            track_h = self.max_visible_items * self.row_step - 2 if self.buttons else self.rect.height - 30
            track = pygame.Rect(self.rect.right-12, track_top, 7, track_h)
            pygame.draw.rect(screen, self.theme.scrollbar_track_color, track, border_radius=3)
            handle_h = max(10, track_h*(self.max_visible_items/len(self.settings)))
            scroll_perc = self.scroll_offset/(len(self.settings)-self.max_visible_items) if len(self.settings) > self.max_visible_items else 0
            handle_y = track.y+(track_h-handle_h)*scroll_perc
            handle = pygame.Rect(track.x, handle_y, 7, handle_h)
            pygame.draw.rect(screen, self.theme.scrollbar_handle_color, handle, border_radius=3)
            
        if self.popup is not None:
            self.popup.draw(screen)

class LogSettingsScreen(SettingsScreenBase):
    def __init__(self, user_config, font, small_font, theme):
        lang = user_config.get("language", "en")
        settings = [
            {"key": "station_callsign", "label": get_string(lang, "callsign"), "value": user_config.get("station_callsign", ""), "type": "text"},
            {"key": "my_gridsquare", "label": get_string(lang, "my_grid"), "value": user_config.get("my_gridsquare", ""), "type": "text"},
            {"key": "tx_pwr", "label": get_string(lang, "tx_pwr"), "value": user_config.get("tx_pwr", ""), "type": "text"},
            {"key": "cq_zone", "label": get_string(lang, "cq_zone"), "value": user_config.get("cq_zone", ""), "type": "text"},
            {"key": "itu_zone", "label": get_string(lang, "itu_zone"), "value": user_config.get("itu_zone", ""), "type": "text"},
        ]
        super().__init__(user_config, font, small_font, get_string(lang, "log_settings_title"), settings, theme=theme)

class LookupSettingsScreen(SettingsScreenBase):
    def __init__(self, user_config, font, small_font, theme):
        lang = user_config.get("language", "en")
        settings = [
            {"key": "lookup_auto", "label": get_string(lang, "lookup_auto"), "value": user_config.get("lookup_auto", "0"), "type": "checkbox"},
            {"key": "lookup_provider", "label": get_string(lang, "provider"), "value": user_config.get("lookup_provider", "hamdb"), "type": "options", "options": ["hamdb", "qrz"]},
            {"key": "qrz_username", "label": get_string(lang, "qrz_username"), "value": user_config.get("qrz_username", ""), "type": "text"},
            {"key": "qrz_password", "label": get_string(lang, "qrz_password"), "value": user_config.get("qrz_password", ""), "type": "password"},
        ]
        super().__init__(user_config, font, small_font, get_string(lang, "lookup_settings"), settings, theme=theme)

class ModeSettingsScreen(SettingsScreenBase):
    def __init__(self, user_config, font, small_font, theme):
        lang = user_config.get("language", "en")
        settings = [
            {"key": "sota_mode", "label": get_string(lang, "sota_mode"), "value": user_config.get("sota_mode", "0"), "type": "checkbox"},
            {"key": "pota_mode", "label": get_string(lang, "pota_mode"), "value": user_config.get("pota_mode", "0"), "type": "checkbox"},
            {"key": "contest_mode", "label": get_string(lang, "contest_mode"), "value": user_config.get("contest_mode", "0"), "type": "checkbox"},
        ]
        super().__init__(user_config, font, small_font, get_string(lang, "mode_settings_title"), settings, theme=theme)

class ThemeSettingsScreen(SettingsScreenBase):
    def __init__(self, user_config, font, small_font, theme):
        lang = user_config.get("language", "en")
        settings = [
            {"key": "theme_bg", "label": get_string(lang, "theme_bg_color"), "value": user_config.get("theme_bg", "20,20,30"), "type": "text"},
            {"key": "theme_text", "label": get_string(lang, "theme_text_color"), "value": user_config.get("theme_text", "200,200,200"), "type": "text"},
            {"key": "theme_box", "label": get_string(lang, "theme_box_color"), "value": user_config.get("theme_box", "100,100,120"), "type": "text"},
            {"key": "theme_highlight", "label": get_string(lang, "theme_highlight_color"), "value": user_config.get("theme_highlight", "100,255,100"), "type": "text"},
            {"key": "theme_typing", "label": get_string(lang, "theme_typing_color"), "value": user_config.get("theme_typing", "255,165,0"), "type": "text"},
            {"key": "theme_dupe", "label": get_string(lang, "theme_dupe_color"), "value": user_config.get("theme_dupe", "100,255,100"), "type": "text"},
            {"key": "theme_popup_bg", "label": get_string(lang, "theme_popup_bg"), "value": user_config.get("theme_popup_bg", "40,40,60"), "type": "text"},
            {"key": "theme_popup_border", "label": get_string(lang, "theme_popup_border"), "value": user_config.get("theme_popup_border", "150,150,170"), "type": "text"},
            {"key": "theme_separator", "label": get_string(lang, "theme_separator"), "value": user_config.get("theme_separator", "60,60,70"), "type": "text"},
            {"key": "theme_detail_bg", "label": get_string(lang, "theme_detail_bg"), "value": user_config.get("theme_detail_bg", "30,30,40"), "type": "text"},
            {"key": "theme_scrollbar_track", "label": get_string(lang, "theme_scrollbar_track"), "value": user_config.get("theme_scrollbar_track", "40,40,60"), "type": "text"},
            {"key": "theme_scrollbar_handle", "label": get_string(lang, "theme_scrollbar_handle"), "value": user_config.get("theme_scrollbar_handle", "80,80,100"), "type": "text"},
            {"key": "theme_log_header", "label": get_string(lang, "theme_log_header"), "value": user_config.get("theme_log_header", "180,180,180"), "type": "text"},
        ]
        super().__init__(user_config, font, small_font, get_string(lang, "theme"), settings, theme=theme)

class LanguageSettingsScreen(SettingsScreenBase):
    def __init__(self, user_config, font, small_font, flag_sprite_sheet, theme):
        lang = user_config.get("language", "en")
        
        is_en = "1" if lang == "en" else "0"
        is_de = "1" if lang == "de" else "0"
        is_zh = "1" if lang == "zh-hans" else "0"
        is_nl = "1" if lang == "nl" else "0"
        is_es = "1" if lang == "es" else "0"
        is_pt = "1" if lang == "pt" else "0"
        is_it = "1" if lang == "it" else "0"

        settings = [
            {"key": "lang_en", "label": get_string(lang, "lang_en"), "value": is_en, "type": "checkbox", "flag_call": "M1ABC"},
            {"key": "lang_de", "label": get_string(lang, "lang_de"), "value": is_de, "type": "checkbox", "flag_call": "DL1ABC"},
            {"key": "lang_zh-hans", "label": get_string(lang, "lang_zh-hans"), "value": is_zh, "type": "checkbox", "flag_call": "B1ABC"},
            {"key": "lang_nl", "label": get_string(lang, "lang_nl"), "value": is_nl, "type": "checkbox", "flag_call": "PA1ABC"},
            {"key": "lang_es", "label": get_string(lang, "lang_es"), "value": is_es, "type": "checkbox", "flag_call": "EA1ABC"},
            {"key": "lang_pt", "label": get_string(lang, "lang_pt"), "value": is_pt, "type": "checkbox", "flag_call": "CT1ABC"},
            {"key": "lang_it", "label": get_string(lang, "lang_it"), "value": is_it, "type": "checkbox", "flag_call": "I1ABC"},
        ]
        super().__init__(user_config, font, small_font, get_string(lang, "language"), settings, flag_sprite_sheet=flag_sprite_sheet, theme=theme)

    def handle_event(self, event):
        res = super().handle_event(event)
        if isinstance(res, dict):
            # Convert checkboxes back to language code
            for key, value in res.items():
                if key.startswith("lang_") and value == "1":
                    return {"language": key.replace("lang_", "")}
            
            # If no language is selected, default to English
            return {"language": "en"}
        return res

class ExportSettingsScreen(SettingsScreenBase):
    def __init__(self, user_config, font, small_font, theme):
        lang = user_config.get("language", "en")
        settings = [
            {"key": "logfile", "label": get_string(lang, "log_file"), "value": user_config.get("logfile", ""), "type": "path"},
        ]
        buttons = [
            {"label": get_string(lang, "export_today"), "action": "export_today"},
            {"label": get_string(lang, "export_by_date"), "action": "export_by_date"},
        ]
        super().__init__(user_config, font, small_font, get_string(lang, "export"), settings, buttons, theme=theme)


class AdditionalInfoScreen:
    def __init__(self, font, small_font, theme, lang="en"):
        self.font, self.small_font, self.lang, self.theme = font, small_font, lang, theme
        self.rect = pygame.Rect(10, 10, 300, 150)
        
    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE: return "close"
        return "active"
        
    def draw(self, screen):
        screen.fill(self.theme.bg_color)
        pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        title_surf = self.font.render(get_string(self.lang, "about"), True, self.theme.text_color); screen.blit(title_surf, (self.rect.centerx - title_surf.get_width()//2, self.rect.y + 5))
        
        info = [
            f"Cardputer HamLog v{VERSION}",
            "A minimalist logger for",
            "SOTA/POTA and portable ops.",
            "",
            "Created with ❤ by DN9GRK"
        ]
        
        y = self.rect.y + 40
        for line in info:
            surf = self.small_font.render(line, True, self.theme.text_color)
            screen.blit(surf, (self.rect.centerx - surf.get_width()//2, y))
            y += 20

class MainMenu(MenuBase):
    def __init__(self, font, small_font, theme, lang="en"):
        items = [
            {"icon": "", "label": get_string(lang, "view_log"), "action": "view_log"},
            {"icon": "", "label": get_string(lang, "settings"), "action": "settings"},
            {"icon": "󱘬", "label": get_string(lang, "export"), "action": "export_settings"},
            {"icon": "", "label": get_string(lang, "statistics"), "action": "statistics"},
            {"icon": "", "label": get_string(lang, "about"), "action": "about"},
        ]
        title = get_string(lang, "menu_title") if get_string(lang, "menu_title") else "Main Menu"
        super().__init__(font, small_font, theme, lang, title, items)

class StatisticsMenu(MenuBase):
    def __init__(self, font, small_font, theme, lang="en"):
        items = [
            {"icon": "", "label": get_string(lang, "band_distribution"), "action": "band_distribution"},
        ]
        title = get_string(lang, "statistics")
        super().__init__(font, small_font, theme, lang, title, items)

class BandDistributionScreen:
    def __init__(self, log_file, font, small_font, theme, lang="en"):
        self.font, self.small_font, self.lang, self.theme = font, small_font, lang, theme
        self.rect = pygame.Rect(10, 10, 300, 150)
        self.band_data = {}
        self.load_and_process_log(log_file)
        self.colors = [
            (255, 128, 128), (128, 255, 128), (128, 128, 255),
            (255, 255, 128), (128, 255, 255), (255, 128, 255),
            (255, 192, 128), (128, 192, 255), (192, 128, 255)
        ]

    def load_and_process_log(self, log_file):
        bands = {}
        for record in load_records(log_file):
            band = record.fields.get("BAND", "").lower()
            if band:
                bands[band] = bands.get(band, 0) + 1

        # Sort by frequency, unknown bands last
        order = {name: i for i, (name, _, _) in enumerate(BANDS)}
        self.band_data = dict(sorted(bands.items(), key=lambda item: (order.get(item[0], len(order)), item[0])))

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE or event.key == pygame.K_RETURN:
            return "close"
        return "active"

    def draw(self, screen):
        screen.fill(self.theme.bg_color)
        pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        title_surf = self.font.render(get_string(self.lang, "band_distribution"), True, self.theme.text_color)
        screen.blit(title_surf, (self.rect.centerx - title_surf.get_width()//2, self.rect.y + 5))

        if not self.band_data:
            no_data_surf = self.small_font.render(get_string(self.lang, "no_qsos_logged"), True, self.theme.text_color)
            screen.blit(no_data_surf, (self.rect.centerx - no_data_surf.get_width()//2, self.rect.centery))
            return

        max_qso = max(self.band_data.values()) if self.band_data else 1
        
        chart_rect = pygame.Rect(self.rect.x + 10, self.rect.y + 40, self.rect.width - 20, self.rect.height - 50)
        
        num_bands = len(self.band_data)
        if num_bands == 0: return

        total_bar_height = chart_rect.height / num_bands
        bar_height = total_bar_height * 0.7

        label_area_width = 40
        bar_area_x = chart_rect.x + label_area_width
        max_bar_width = chart_rect.width - label_area_width - 25

        y = chart_rect.y
        color_index = 0

        for band, count in self.band_data.items():
            label_surf = self.small_font.render(band, True, self.theme.text_color)
            label_y = y + (bar_height - label_surf.get_height()) / 2
            screen.blit(label_surf, (chart_rect.x, label_y))

            bar_width = (count / max_qso) * max_bar_width
            bar_rect = pygame.Rect(bar_area_x, y, bar_width, bar_height)
            current_color = self.colors[color_index % len(self.colors)]
            pygame.draw.rect(screen, current_color, bar_rect, border_radius=2)
            
            count_surf = self.small_font.render(str(count), True, self.theme.text_color)
            count_y = y + (bar_height - count_surf.get_height()) / 2
            screen.blit(count_surf, (bar_area_x + bar_width + 5, count_y))

            y += total_bar_height
            color_index += 1

_QSO_CORE_FIELDS = (
    ("CALL", "callsign", "text"),
    ("FREQ", "freq", "text"),
    ("MODE", "mode", "mode"),
    ("RST_SENT", "rst_s", "text"),
    ("RST_RCVD", "rst_r", "text"),
    ("QSO_DATE", "date", "text"),
    ("TIME_ON", "time", "text"),
    ("BAND", "band", "text"),
    ("COMMENT", "notes", "text"),
)

_QSO_EXTRA_FIELDS = (
    "NAME", "QTH", "GRIDSQUARE", "MY_SOTA_REF", "SOTA_REF",
    "MY_POTA_REF", "POTA_REF", "STX", "SRX", "STX_STRING", "SRX_STRING",
)

DELETE_ACCENT_COLOR = (255, 82, 82)


class QSOEditorScreen(SettingsScreenBase):
    """Full-field editor for an existing ADIF QSO record."""

    def __init__(self, qso_data, font, small_font, theme, lang="en"):
        self.original_qso = dict(qso_data)
        self.lang = lang
        self.mode_selector = None
        self.original_freq = str(qso_data.get("FREQ", "")).strip().replace(",", ".")

        settings = [
            {
                "key": key,
                "label": get_string(lang, label_key),
                "value": mode_name(qso_data) if key == "MODE" else str(qso_data.get(key, "")),
                "type": field_type,
            }
            for key, label_key, field_type in _QSO_CORE_FIELDS
        ]
        for key in _QSO_EXTRA_FIELDS:
            val = qso_data.get(key, "")
            if val:
                settings.append(
                    {
                        "key": key,
                        "label": get_string(lang, key),
                        "value": str(val),
                        "type": "text",
                    }
                )

        buttons = [
            {"label": get_string(lang, "save"), "action": "save"},
            {"label": get_string(lang, "cancel"), "action": "cancel"},
        ]
        super().__init__(
            {},
            font,
            small_font,
            get_string(lang, "edit_qso"),
            settings,
            buttons=buttons,
            theme=theme,
        )
        self.max_visible_items = 3
        self.row_start_offset = 30
        self.row_step = 26
        self.button_height = 24
        self.button_bottom_margin = 30

    def _focus_setting(self, key):
        self.focus_on_buttons = False
        self.active_setting = next(i for i, s in enumerate(self.settings) if s["key"] == key)
        self.scroll_offset = min(self.active_setting, max(0, len(self.settings) - self.max_visible_items))

    def handle_event(self, event):
        if self.mode_selector is not None:
            res = self.mode_selector.handle_event(event)
            if res != "active":
                if res:
                    self.settings[self.active_setting]["value"] = res
                self.mode_selector = None
            return "active"

        if self.edit_mode and event.key == pygame.K_ESCAPE:
            self.edit_mode = False
            return "active"

        if not self.edit_mode and event.key == pygame.K_ESCAPE:
            return {"action": "cancel"}

        if (
            not self.edit_mode
            and not self.focus_on_buttons
            and event.key == pygame.K_RETURN
            and self.settings[self.active_setting]["type"] == "mode"
        ):
            self.mode_selector = ModeSelector(self.font, self.small_font, self.theme)
            return "active"

        res = super().handle_event(event)
        if res == "cancel":
            return {"action": "cancel"}
        if isinstance(res, dict):
            return {"action": "cancel"}
        if res == "save":
            merged = dict(self.original_qso)
            for s in self.settings:
                merged[s["key"]] = str(s["value"]).strip()

            if merged["MODE"] != mode_name(self.original_qso):
                merged.update(mode_fields(merged["MODE"]))
            else:
                merged["MODE"] = self.original_qso.get("MODE", "")
                merged = normalize_mode(merged)

            merged["QSO_DATE"] = merged["QSO_DATE"].replace("-", "")
            merged["TIME_ON"] = merged["TIME_ON"].replace(":", "")
            for key, formats in (("QSO_DATE", {8: "%Y%m%d"}), ("TIME_ON", {4: "%H%M", 6: "%H%M%S"})):
                if merged[key] == self.original_qso.get(key, ""):
                    continue
                try:
                    datetime.strptime(merged[key], formats[len(merged[key])])
                except (KeyError, ValueError):
                    self._focus_setting(key)
                    return {"action": "invalid_date_time"}

            call = str(merged.get("CALL", "")).strip().upper()
            merged["CALL"] = call if call else str(self.original_qso.get("CALL", "")).strip().upper()

            freq = str(merged.get("FREQ", "")).strip().replace(",", ".")
            merged["FREQ"] = freq

            band_changed = str(merged.get("BAND", "")) != str(self.original_qso.get("BAND", "")).strip()
            auto_band = True
            if freq != self.original_freq:
                computed_band = get_band_from_freq(freq)
                if computed_band != "N/A":
                    merged["BAND"] = computed_band
            elif band_changed:
                auto_band = False

            return {"action": "save", "data": merged, "auto_band": auto_band}
        return "active"

    def draw(self, screen):
        super().draw(screen)
        if self.mode_selector is not None:
            self.mode_selector.draw(screen)


class LogViewer:
    def __init__(self, log_file, font, small_font, theme, flag_sprite_sheet=None, lang="en"):
        self.font, self.small_font, self.lang, self.theme = font, small_font, lang, theme
        self.flag_sprite_sheet = flag_sprite_sheet
        self.rect = pygame.Rect(10, 10, 300, 150)
        self.log_file = log_file
        self.records = []
        self.active_index = 0
        self.scroll_offset = 0
        self.detail_scroll_offset = 0
        self.max_visible_items = (self.rect.height - 30) // 20
        self.selected_qso = None
        self.detail_button_index = 0
        self.confirm_delete = False
        self.confirm_button_index = 0
        self.editor = None
        self.log_changed = False
        self.message = None  # language key of a message for the user
        self.load_log(log_file)

    def load_log(self, log_file):
        self.log_file = log_file
        # Newest first
        self.records = [r for r in reversed(load_records(log_file)) if "CALL" in r.fields]

        if not self.records:
            self.active_index = 0
            self.scroll_offset = 0
        else:
            self.active_index = max(0, min(self.active_index, len(self.records) - 1))
            max_scroll = max(0, len(self.records) - self.max_visible_items)
            self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))
            if self.active_index < self.scroll_offset:
                self.scroll_offset = self.active_index
            elif self.active_index >= self.scroll_offset + self.max_visible_items:
                self.scroll_offset = self.active_index - self.max_visible_items + 1

    def _change_record(self, change, *args, **kwargs):
        """Runs an update or delete on the selected record. Returns False if it failed."""
        try:
            changed = change(self.log_file, self.records[self.active_index], *args, **kwargs)
        except OSError as e:
            print(f"Could not write {self.log_file}: {e}")
            changed = False
        if not changed:
            self.message = "write_failed"
            return False
        self.log_changed = True
        self.load_log(self.log_file)
        self.selected_qso = None
        self.detail_scroll_offset = 0
        return True

    def _draw_button_pair(self, screen, specs, active_idx):
        for i, (rect, label, active_color) in enumerate(specs):
            is_active = i == active_idx
            color = active_color if is_active else self.theme.box_color
            pygame.draw.rect(screen, self.theme.detail_bg_color, rect, border_radius=4)
            pygame.draw.rect(screen, color, rect, 2 if is_active else 1, border_radius=4)
            surf = self.small_font.render(label, True, color if is_active else self.theme.text_color)
            screen.blit(surf, (rect.centerx - surf.get_width() // 2, rect.centery - surf.get_height() // 2))

    def handle_event(self, event):
        if self.editor is not None:
            res = self.editor.handle_event(event)
            if isinstance(res, dict):
                if res["action"] == "invalid_date_time":
                    self.message = res["action"]
                    return "active"
                if res["action"] == "save" and not self._change_record(
                    update_qso_record, res["data"], auto_band=res["auto_band"]
                ):
                    return "active"  # keep the edited values
                self.editor = None
            return "active"

        if self.confirm_delete:
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
                self.confirm_button_index = 1 - self.confirm_button_index
            elif event.key == pygame.K_ESCAPE:
                self.confirm_delete = False
            elif event.key == pygame.K_RETURN:
                if self.confirm_button_index == 1 and self.records:
                    self._change_record(delete_qso_record)
                self.confirm_delete = False
            return "active"

        if self.selected_qso is not None:
            if event.key == pygame.K_ESCAPE:
                self.selected_qso = None
                self.detail_scroll_offset = 0
            elif event.key == pygame.K_DOWN:
                self.detail_scroll_offset += 1
            elif event.key == pygame.K_UP:
                self.detail_scroll_offset = max(0, self.detail_scroll_offset - 1)
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
                self.detail_button_index = 1 - self.detail_button_index
            elif event.key == pygame.K_RETURN:
                if self.detail_button_index == 0:
                    self.editor = QSOEditorScreen(
                        self.selected_qso, self.font, self.small_font, self.theme, self.lang
                    )
                else:
                    self.confirm_delete = True
                    self.confirm_button_index = 0
            return "active"

        if event.key == pygame.K_ESCAPE: return "close"
        if event.key == pygame.K_DOWN:
            if self.records:
                self.active_index = min(len(self.records) - 1, self.active_index + 1)
        elif event.key == pygame.K_UP:
            self.active_index = max(0, self.active_index - 1)
        elif event.key == pygame.K_RETURN:
            if self.records:
                self.selected_qso = self.records[self.active_index].fields
                self.detail_scroll_offset = 0
                self.detail_button_index = 0
        
        if self.active_index < self.scroll_offset: self.scroll_offset = self.active_index
        elif self.active_index >= self.scroll_offset + self.max_visible_items: self.scroll_offset = self.active_index - self.max_visible_items + 1
        return "active"

    def draw(self, screen):
        if self.editor is not None:
            self.editor.draw(screen)
            return

        screen.fill(self.theme.bg_color)
        pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        
        if self.selected_qso is not None:
            y = self.rect.y + 10
            qso = self.selected_qso
            callsign = qso.get('CALL', 'N/A')
            
            draw_callsign_and_flag(screen, self.font, callsign, self.theme.highlight_color, self.rect.centerx, y, self.flag_sprite_sheet)

            y += 25
            
            raw_date = qso.get('QSO_DATE', '')
            raw_time = qso.get('TIME_ON', '')
            
            date_formatted = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}" if len(raw_date) == 8 else raw_date
            time_formatted = f"{raw_time[:2]}:{raw_time[2:]}" if len(raw_time) == 4 else raw_time
            
            details = [
                f"{get_string(self.lang, 'date')}/{get_string(self.lang, 'time')}: {date_formatted} {time_formatted}",
                f"Band: {qso.get('BAND', '')}  Freq: {qso.get('FREQ', '')} MHz",
                f"{get_string(self.lang, 'mode')}: {mode_name(qso)}",
                f"{get_string(self.lang, 'rst_s')}: {qso.get('RST_SENT', '')}  {get_string(self.lang, 'rst_r')}: {qso.get('RST_RCVD', '')}"
            ]
            
            for key, value in self.selected_qso.items():
                if key not in ['CALL', 'QSO_DATE', 'TIME_ON', 'BAND', 'FREQ', 'MODE', 'SUBMODE', APP_MODE, 'RST_SENT', 'RST_RCVD'] and value:
                    label = get_string(self.lang, key)
                    details.append(f"{label}: {value}")
            
            max_detail_visible = 3
            self.detail_scroll_offset = max(0, min(self.detail_scroll_offset, len(details) - max_detail_visible))
            
            visible_details = details[self.detail_scroll_offset:self.detail_scroll_offset + max_detail_visible]
            
            pygame.draw.rect(screen, self.theme.detail_bg_color, (self.rect.x + 5, y - 5, self.rect.width - 20, len(visible_details) * 20 + 10), border_radius=5)
            
            for d in visible_details:
                surf = self.small_font.render(d, True, self.theme.text_color)
                screen.blit(surf, (self.rect.x + 10, y))
                y += 20
                
            if len(details) > max_detail_visible:
                track_h = len(visible_details) * 20
                track = pygame.Rect(self.rect.right-12, self.rect.y + 35, 7, track_h)
                pygame.draw.rect(screen, self.theme.scrollbar_track_color, track, border_radius=3)
                handle_h = max(10, track_h*(max_detail_visible/len(details)))
                scroll_perc = self.detail_scroll_offset/(len(details)-max_detail_visible)
                handle_y = track.y+(track_h-handle_h)*scroll_perc
                handle = pygame.Rect(track.x, handle_y, 7, handle_h)
                pygame.draw.rect(screen, self.theme.scrollbar_handle_color, handle, border_radius=3)

            btn_y = self.rect.bottom - 34
            action_buttons = [
                (pygame.Rect(self.rect.x + 15, btn_y, 125, 26), get_string(self.lang, "edit"), self.theme.highlight_color),
                (pygame.Rect(self.rect.x + 160, btn_y, 125, 26), get_string(self.lang, "delete"), DELETE_ACCENT_COLOR),
            ]
            self._draw_button_pair(screen, action_buttons, self.detail_button_index)

            if self.confirm_delete:
                modal_rect = pygame.Rect(40, 42, 240, 86)
                pygame.draw.rect(screen, self.theme.popup_bg_color, modal_rect, border_radius=6)
                pygame.draw.rect(screen, DELETE_ACCENT_COLOR, modal_rect, 2, border_radius=6)
                prompt = f"{get_string(self.lang, 'confirm_delete')} ({callsign})"
                while self.small_font.size(prompt)[0] > modal_rect.width - 16 and len(prompt) > 4:
                    prompt = prompt[:-4] + "..."
                prompt_surf = self.small_font.render(prompt, True, self.theme.text_color)
                screen.blit(prompt_surf, (modal_rect.centerx - prompt_surf.get_width() // 2, modal_rect.y + 12))

                confirm_buttons = [
                    (pygame.Rect(56, 88, 96, 26), get_string(self.lang, "cancel"), self.theme.highlight_color),
                    (pygame.Rect(168, 88, 96, 26), get_string(self.lang, "delete"), DELETE_ACCENT_COLOR),
                ]
                self._draw_button_pair(screen, confirm_buttons, self.confirm_button_index)
            return

        header_y = self.rect.y + 10
        col_x = [self.rect.x + 5, self.rect.x + 65, self.rect.x + 125, self.rect.x + 225]
        
        headers = [get_string(self.lang, "date"), get_string(self.lang, "time"), get_string(self.lang, "call"), get_string(self.lang, "mode")]
        for i, header in enumerate(headers):
            header_surf = self.small_font.render(header, True, self.theme.log_header_color)
            screen.blit(header_surf, (col_x[i], header_y))
        
        pygame.draw.line(screen, self.theme.scrollbar_handle_color, (self.rect.x, header_y + 18), (self.rect.right, header_y + 18), 1)

        if not self.records:
            empty_surf = self.small_font.render(get_string(self.lang, "no_qsos_logged"), True, self.theme.text_color)
            screen.blit(empty_surf, (self.rect.centerx - empty_surf.get_width() // 2, self.rect.centery - empty_surf.get_height() // 2 + 8))
            return

        y = self.rect.y + 30
        last_visible = min(len(self.records), self.scroll_offset + self.max_visible_items) - 1
        for idx in range(self.scroll_offset, last_visible + 1):
            color = self.theme.highlight_color if idx == self.active_index else self.theme.text_color
            bg_color = self.theme.popup_bg_color if idx == self.active_index else None
            
            qso = self.records[idx].fields
            raw_date = qso.get('QSO_DATE', '--------')
            raw_time = qso.get('TIME_ON', '----')
            call = qso.get('CALL', '')
            mode = mode_name(qso)
            
            date_formatted = f"{raw_date[4:6]}-{raw_date[6:]}" if len(raw_date) == 8 else raw_date
            time_formatted = f"{raw_time[:2]}:{raw_time[2:]}" if len(raw_time) == 4 else raw_time
            
            if bg_color:
                pygame.draw.rect(screen, bg_color, (self.rect.x + 2, y - 2, self.rect.width - 4, 18), border_radius=3)
            
            max_mode_width = self.rect.right - col_x[3] - 15
            if self.small_font.size(mode)[0] > max_mode_width:
                temp_mode = mode
                while self.small_font.size(temp_mode + '...')[0] > max_mode_width and len(temp_mode) > 0:
                    temp_mode = temp_mode[:-1]
                mode = temp_mode + '...'

            date_surf = self.small_font.render(date_formatted, True, color)
            time_surf = self.small_font.render(time_formatted, True, color)
            call_surf = self.small_font.render(call, True, color)
            mode_surf = self.small_font.render(mode, True, color)

            screen.blit(date_surf, (col_x[0], y))
            screen.blit(time_surf, (col_x[1], y))
            screen.blit(call_surf, (col_x[2], y))
            screen.blit(mode_surf, (col_x[3], y))
            
            if idx < last_visible:
                 pygame.draw.line(screen, self.theme.separator_color, (self.rect.x + 5, y + 18), (self.rect.right - 15, y + 18), 1)

            y += 20
            
        if len(self.records) > self.max_visible_items:
            track_h = self.rect.height-10; track = pygame.Rect(self.rect.right-12, self.rect.top+5, 7, track_h); pygame.draw.rect(screen, self.theme.scrollbar_track_color, track, border_radius=3)
            handle_h = max(10, track_h*(self.max_visible_items/len(self.records))); scroll_perc = self.scroll_offset/(len(self.records)-self.max_visible_items) if len(self.records) > self.max_visible_items else 0
            handle_y = track.y+(track_h-handle_h)*scroll_perc; handle = pygame.Rect(track.x, handle_y, 7, handle_h); pygame.draw.rect(screen, self.theme.scrollbar_handle_color, handle, border_radius=3)

class LookupInfoScreen:
    def __init__(self, font, small_font, theme, callsign, lookup_data, lang="en"):
        self.font = font
        self.small_font = small_font
        self.theme = theme
        self.callsign = callsign
        self.lookup_data = lookup_data
        self.lang = lang
        self.rect = pygame.Rect(10, 10, 300, 150)
        self.scroll_offset = 0
        
        self.details = []
        if not lookup_data:
            self.details.append(get_string(lang, "lookup_not_found") if get_string(lang, "lookup_not_found") else "Not found")
        else:
            for key, value in lookup_data.items():
                if value:
                    label = get_string(lang, key)
                    self.details.append(f"{label}: {value}")

        self.max_visible_items = (self.rect.height - 40) // 20

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE or event.key == pygame.K_RETURN:
            return {"action": "close", "data": self.lookup_data}
        if event.key == pygame.K_DOWN:
            self.scroll_offset = min(len(self.details) - self.max_visible_items, self.scroll_offset + 1)
            self.scroll_offset = max(0, self.scroll_offset)
        elif event.key == pygame.K_UP:
            self.scroll_offset = max(0, self.scroll_offset - 1)
        return "active"

    def draw(self, screen):
        screen.fill(self.theme.bg_color)
        pygame.draw.rect(screen, self.theme.popup_border_color, self.rect, 2, border_radius=5)
        
        title = f"{get_string(self.lang, 'lookup_title')}: {self.callsign}"
        title_surf = self.font.render(title, True, self.theme.text_color)
        screen.blit(title_surf, (self.rect.centerx - title_surf.get_width()//2, self.rect.y + 5))
        
        y = self.rect.y + 35
        visible_details = self.details[self.scroll_offset:self.scroll_offset + self.max_visible_items]
        
        for d in visible_details:
            surf = self.small_font.render(d, True, self.theme.text_color)
            screen.blit(surf, (self.rect.x + 10, y))
            y += 20
            
        if len(self.details) > self.max_visible_items:
            track_h = self.max_visible_items * 20
            track = pygame.Rect(self.rect.right-12, self.rect.y + 35, 7, track_h)
            pygame.draw.rect(screen, self.theme.scrollbar_track_color, track, border_radius=3)
            handle_h = max(10, track_h*(self.max_visible_items/len(self.details)))
            scroll_perc = self.scroll_offset/(len(self.details)-self.max_visible_items)
            handle_y = track.y+(track_h-handle_h)*scroll_perc
            handle = pygame.Rect(track.x, handle_y, 7, handle_h)
            pygame.draw.rect(screen, self.theme.scrollbar_handle_color, handle, border_radius=3)