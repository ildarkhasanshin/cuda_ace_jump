from cudatext import *
from cudatext_keys import *
import cudatext_cmd as cmds
import string

from cudax_lib import get_translation
__ = get_translation(__file__)

LABELS = string.ascii_lowercase + string.ascii_uppercase + string.digits
ATTR_TAG = 98767

class Command:
    def __init__(self):
        self.active = False
        self.step = 0
        self.targets = {}
        self.undo_steps = 0
        self.was_modified = False

    def jump_char(self):
        if self.active:
            self.stop()
            return

        if ed.get_prop(PROP_RO):
            msg_status(__('AceJump: file is open read-only'))
            return

        self.active = True
        self.step = 1
        self.targets.clear()
        self.undo_steps = 0

        app_proc(PROC_EVENTS_SUB, 'cuda_ace_jump;on_key,on_focus;;')
        msg_status(__('AceJump: enter the character you are looking for (Esc - cancel)'))

    def stop(self):
        if not self.active:
            return

        ed.attr(MARKERS_DELETE_BY_TAG, tag=ATTR_TAG)

        if self.undo_steps > 0:
            for _ in range(self.undo_steps):
                ed.cmd(cmds.cCommand_Undo)
            ed.set_prop(PROP_MODIFIED, self.was_modified)

        self.undo_steps = 0
        self.targets.clear()
        self.active = False
        self.step = 0

        app_proc(PROC_EVENTS_UNSUB, 'cuda_ace_jump;on_key,on_focus;;')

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
            msg_status(__('AceJump: character not found on screen - ') + target_char)
            self.stop()
            return

        if len(matches) == 1:
            x, y = matches[0]
            self.stop()
            ed.set_caret(x, y)
            return

        self.was_modified = ed.get_prop(PROP_MODIFIED)

        lines_to_modify = {}
        for idx, (x, y) in enumerate(matches):
            if idx >= len(LABELS):
                break
            label = LABELS[idx]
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
                    tag=ATTR_TAG,
                    x=x,
                    y=y,
                    len=1,
                    color_font=0xFFFFFF,
                    color_bg=0x0000DD,
                    font_bold=True
                )

        self.step = 2
        msg_status(__('AceJump: press the label letter to jump (Esc - cancel)'))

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
        return None
