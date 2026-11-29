from cudatext import *
from cudatext_keys import *
import cudatext_cmd as cmds
import string
import os

from cudax_lib import get_translation
__ = get_translation(__file__)

class Command:
    fn_config = None
    numbers_first = 0
    color_font = 'EdTextFont'
    color_bg = 'EdStateSaved'

    def __init__(self):
        self.fn_config = os.path.join(app_path(APP_DIR_SETTINGS), 'cuda_ace_jump.ini')
        self.labels = self.get_numbers_first()
        self.color_font, self.color_bg = self.get_colors()
        #
        self.ATTR_TAG = 999
        self.active = False
        self.step = 0
        self.targets = {}
        self.undo_steps = 0
        self.was_modified = False

    def set_corner_text(self, text):
        colors = app_proc(PROC_THEME_UI_DICT_GET, '')
        ed.set_prop(PROP_CORNER_COLOR_FONT, colors['EdTextFont']['color'])
        ed.set_prop(PROP_CORNER_COLOR_BACK, colors['EdTextBg']['color'])
        ed.set_prop(PROP_CORNER_TEXT, text)

    def jump_char(self):
        if self.active:
            self.stop()
            return

        if ed.get_prop(PROP_RO):
            self.set_corner_text(__('Ace Jump: file is open read-only'))
            return

        self.active = True
        self.step = 1
        self.targets.clear()
        self.undo_steps = 0

        app_proc(PROC_EVENTS_SUB, 'cuda_ace_jump;on_key,on_focus;;')

        self.set_corner_text(__('Ace Jump: enter letter or number where you want to move (Esc - cancel)'))

    def stop(self, not_found = False):
        if not self.active:
            return

        ed.attr(MARKERS_DELETE_BY_TAG, tag=self.ATTR_TAG)

        if self.undo_steps > 0:
            for _ in range(self.undo_steps):
                ed.cmd(cmds.cCommand_Undo)
            ed.set_prop(PROP_MODIFIED, self.was_modified)

        self.undo_steps = 0
        self.targets.clear()
        self.active = False
        self.step = 0

        app_proc(PROC_EVENTS_UNSUB, 'cuda_ace_jump;on_key,on_focus;;')

        if not not_found:
            self.set_corner_text('')

    def on_focus(self, ed_self):
        if self.active:
            self.stop()

    def on_key(self, ed_self, key, state):
        if not self.active:
            return

        if key == VK_ESCAPE:
            self.stop()
            return False

        if key in (VK_SHIFT, VK_CONTROL, VK_ALT):
            return

        char = self._key_to_char(key, state)
        if not char:
            return False

        if self.step == 1:
            self._prepare_labels(char)
        elif self.step == 2:
            self._perform_jump(char)

        return False

    def _prepare_labels(self, target_char):
        top_line = ed.get_prop(PROP_LINE_TOP)
        vis_lines = ed.get_prop(PROP_VISIBLE_LINES)
        total_lines = ed.get_line_count()
        end_line = min(top_line + vis_lines + 1, total_lines)

        matches = []
        for y in range(top_line, end_line):
            line_text = ed.get_text_line(y)
            for x, ch in enumerate(line_text):
                if ch.lower() == target_char.lower():
                    matches.append((x, y))

        if not matches:
            self.set_corner_text(__('Ace Jump: character not found on screen - ') + target_char)
            self.stop(True)
            return

        if len(matches) == 1:
            x, y = matches[0]
            self.stop()
            ed.set_caret(x, y)
            return

        self.was_modified = ed.get_prop(PROP_MODIFIED)

        lines_to_modify = {}
        for idx, (x, y) in enumerate(matches):
            if idx >= len(self.labels):
                break
            label = self.labels[idx]
            self.targets[label] = (x, y)
            lines_to_modify.setdefault(y, []).append((x, label))

        self.undo_steps = 0
        for y, replacements in lines_to_modify.items():
            orig_text = ed.get_text_line(y)
            chars = list(orig_text)
            for x, label in replacements:
                chars[x] = label
            ed.set_text_line(y, ''.join(chars))
            self.undo_steps += 1

            for x, _ in replacements:
                ed.attr(
                    MARKERS_ADD,
                    tag=self.ATTR_TAG,
                    x=x,
                    y=y,
                    len=1,
                    color_font=self.color_font,
                    color_bg=self.color_bg,
                    font_bold=True
                )

        self.step = 2

        self.set_corner_text(__('Ace Jump: press the label letter to jump (Esc - cancel)'))

    def _perform_jump(self, label_char):
        pos = self.targets.get(label_char)
        self.stop()
        if pos:
            ed.set_caret(pos[0], pos[1])

    def _key_to_char(self, key, state):
        is_shift = 's' in state
        if 65 <= key <= 90:
            ch = chr(key)
            return ch if is_shift else ch.lower()
        if 48 <= key <= 57 and not is_shift:
            return chr(key)
        if 96 <= key <= 105 and not is_shift:
            keycodes = {
                96: '0',
                97: '1',
                98: '2',
                99: '3',
                100: '4',
                101: '5',
                102: '6',
                103: '7',
                104: '8',
                105: '9'
            }
            return keycodes[key]
        return None

    def get_numbers_first(self):
        self.numbers_first = ini_read(self.fn_config, 'options', 'numbers_first', str(self.numbers_first))
        labels_ = string.ascii_lowercase + string.ascii_uppercase + string.digits
        if self.numbers_first == '1':
            labels_ = string.digits + string.ascii_lowercase + string.ascii_uppercase

        return labels_

    def get_colors(self):
        colors = app_proc(PROC_THEME_UI_DICT_GET, '')
        self.color_font = ini_read(self.fn_config, 'options', 'color_font', str(colors[self.color_font]['color']))
        self.color_bg = ini_read(self.fn_config, 'options', 'color_bg', str(colors[self.color_bg]['color']))

        return int(self.color_font), int(self.color_bg)

    def config(self):
        ini_write(self.fn_config, 'options', 'numbers_first', str(self.numbers_first))
        ini_write(self.fn_config, 'options', 'color_font', str(self.color_font))
        ini_write(self.fn_config, 'options', 'color_bg', str(self.color_bg))
        file_open(self.fn_config)