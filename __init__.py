from cudatext import *
from cudatext_keys import *
import string
import os
import cudax_lib as appx

from cudax_lib import get_translation
__ = get_translation(__file__)

CONFIG_FILE = os.path.join(app_path(APP_DIR_SETTINGS), 'plugins.ini')
CONFIG_SECTION = 'ace_jump'

MODULE = 'cuda_ace_jump'
# events needed while the Ace Jump session is active
EV_SESSION = 'on_key,on_focus,on_click,on_click_right,on_change'
# event kept subscribed after the first run, to safely end the session on app exit
EV_KEPT = 'on_exit'

class Command:
    numbers_first = 0
    color_font = '#ffffff'
    color_bg = '#ff0000'
    ATTR_TAG = 999

    def __init__(self):
        self.labels = self.get_numbers_first()
        self.color_font, self.color_bg = self.get_colors()
        #
        self.active = False
        self.step = 0
        self.targets = {}
        # editor object the session is running in (session must not touch other tabs)
        self.ed_sess = None
        # original texts of lines, to remove label hints without touching undo history
        self.saved_lines = {}
        # snapshots of undo/redo stacks, so after the jump Ctrl+Z works
        # like the plugin never ran
        self.undo_data = ''
        self.redo_data = ''
        self.was_modified = False
        # guard for on_change, when the plugin itself edits lines
        self.updating = False
        # text was changed by something else during the session,
        # saved lines are stale and must not be restored
        self.dirty = False
        self.exit_subscribed = False

    def set_corner_text(self, ed_obj, text):
        colors = app_proc(PROC_THEME_UI_DICT_GET, '')
        ed_obj.set_prop(PROP_CORNER_COLOR_FONT, colors['EdTextFont']['color'])
        ed_obj.set_prop(PROP_CORNER_COLOR_BACK, colors['EdMarkedRangeBg']['color'])
        ed_obj.set_prop(PROP_CORNER_TEXT, text)

    def get_focused_editor(self):
        # global "ed" is a proxy for the focused editor;
        # capture a real Editor object bound to this tab,
        # so the session keeps working with this tab after focus switches
        try:
            h = ed.get_prop(PROP_HANDLE_SELF)
            if h:
                return Editor(h)
        except:
            pass
        return ed

    def is_session_ed(self, ed_obj):
        if self.ed_sess is None or ed_obj is None:
            return False
        if self.ed_sess.h:
            # handles of Editor objects are unique per editor
            return ed_obj.h == self.ed_sess.h
        # old CudaText without PROP_HANDLE_SELF: proxy captured, assume it's ours
        return True

    def jump_char(self):
        if self.active:
            self.stop()
            return

        if ed.get_prop(PROP_RO) or ed.get_prop(PROP_KIND) != 'text':
            self.set_corner_text(ed, __('Ace Jump: not supported for this tab'))
            return

        if not self.exit_subscribed:
            app_proc(PROC_EVENTS_SUB, MODULE + ';' + EV_KEPT + ';;')
            self.exit_subscribed = True

        self.active = True
        self.step = 1
        self.dirty = False
        self.targets.clear()
        self.saved_lines.clear()
        self.ed_sess = self.get_focused_editor()

        app_proc(PROC_EVENTS_SUB, MODULE + ';' + EV_SESSION + ';;')

        self.set_corner_text(ed, __('Ace Jump: enter letter or number where you want to move (Esc - cancel)'))

    def stop(self, corner_msg=''):
        """
        Ends the session and restores the editor.
        Never hides label hints by calling cCommand_Undo: count of undo items
        is not guaranteed (CudaText option "grouped undo", undo items of mouse
        clicks, user's typing, other plugins), blind Undo can eat user's own
        edits and drain the undo stack. Original lines are restored directly,
        and undo/redo stacks are restored from a snapshot taken before edits.
        """
        if not self.active:
            return

        self.active = False
        self.step = 0
        ed_obj = self.ed_sess
        self.ed_sess = None
        dirty = self.dirty
        self.dirty = False

        try:
            app_proc(PROC_EVENTS_UNSUB, MODULE + ';' + EV_SESSION)
        except:
            pass

        if ed_obj is None:
            return

        try:
            ed_obj.attr(MARKERS_DELETE_BY_TAG, tag=self.ATTR_TAG)
        except:
            pass

        if self.saved_lines:
            # after a foreign text change saved lines are stale,
            # restoring them would eat that change, so keep text as is:
            # label hints stay visible, but they're on top of the undo stack,
            # user removes them with a single Ctrl+Z
            if not dirty:
                try:
                    self.updating = True
                    for y, text in self.saved_lines.items():
                        ed_obj.set_text_line(y, text)
                except:
                    pass
                finally:
                    self.updating = False
                    try:
                        # restore undo/redo stacks and "modified" flag from the snapshot,
                        # so document and its undo history look like the plugin never ran
                        ed_obj.set_prop(PROP_UNDO_DATA, self.undo_data)
                        ed_obj.set_prop(PROP_REDO_DATA, self.redo_data)
                        ed_obj.set_prop(PROP_MODIFIED, self.was_modified)
                    except:
                        pass
            self.saved_lines.clear()

        self.targets.clear()

        try:
            self.set_corner_text(ed_obj, corner_msg)
        except:
            pass

    def on_key(self, ed_self, key, state):
        if not self.active:
            return

        try:
            if not self.is_session_ed(ed_self):
                # key pressed in another tab: end session, block the key
                self.stop()
                return False

            if key == VK_ESCAPE:
                self.stop()
                return False

            # pure modifier presses must pass to the editor
            if key in (VK_SHIFT, VK_CONTROL, VK_ALT):
                return

            state = state or ''
            # don't take Ctrl/Alt/Meta+key combos (Ctrl+C, Ctrl+V...) as label chars
            if ('c' in state) or ('a' in state) or ('m' in state):
                self.stop()
                return False

            char = self._key_to_char(key, state)
            if char is None:
                # any other key (Enter, Backspace, arrows, F-keys...) cancels the session
                self.stop()
                return False

            if self.step == 1:
                self._prepare_labels(char)
            elif self.step == 2:
                self._perform_jump(char)

            return False

        except:
            # never leave the session half-done: an exception here
            # would leave label chars written in the document
            try:
                self.stop()
            except:
                pass
            return False

    def on_focus(self, ed_self):
        # some editor got focus (eg user switched tab/split) - end session;
        # stop() restores the text of the session editor, not of the focused one
        if self.active:
            self.stop()

    def on_click(self, ed_self, state):
        # mouse click must end the session and do its normal job
        if self.active:
            self.stop()

    def on_click_right(self, ed_self, state):
        if self.active:
            self.stop()

    def on_change(self, ed_self):
        if not self.active or self.updating:
            return
        if not self.is_session_ed(ed_self):
            return
        # text was changed by something else (macro, other plugin, external change):
        # label positions are stale now, end session without restoring lines
        self.dirty = True
        self.stop()

    def on_exit(self, ed_self=None):
        # app is closing - don't leave label chars in the document
        if self.active:
            self.stop()

    def _prepare_labels(self, target_char):
        ed_obj = self.ed_sess
        top_line = ed_obj.get_prop(PROP_LINE_TOP)
        vis_lines = ed_obj.get_prop(PROP_VISIBLE_LINES)
        total_lines = ed_obj.get_line_count()
        end_line = min(top_line + vis_lines + 1, total_lines)

        matches = []
        for y in range(top_line, end_line):
            line_text = ed_obj.get_text_line(y)
            for x, ch in enumerate(line_text):
                if ch.lower() == target_char.lower():
                    matches.append((x, y))

        if not matches:
            msg = __('Ace Jump: character not found on screen - ') + target_char
            self.stop(msg)
            return

        if len(matches) == 1:
            x, y = matches[0]
            self.stop()
            ed_obj.set_caret(x, y)
            return

        # a label looking like the searched char (label "e" over searched "e")
        # would be invisible/ambiguous - skip such labels
        labels = [ch for ch in self.labels if ch.lower() != target_char.lower()]

        # take snapshots before the first edit
        self.was_modified = ed_obj.get_prop(PROP_MODIFIED)
        self.undo_data = ed_obj.get_prop(PROP_UNDO_DATA)
        self.redo_data = ed_obj.get_prop(PROP_REDO_DATA)

        self.targets.clear()
        self.saved_lines.clear()

        lines_to_modify = {}
        for idx, (x, y) in enumerate(matches):
            if idx >= len(labels):
                break
            label = labels[idx]
            self.targets[label] = (x, y)
            lines_to_modify.setdefault(y, []).append((x, label))

        try:
            self.updating = True
            for y, replacements in lines_to_modify.items():
                orig_text = ed_obj.get_text_line(y)
                self.saved_lines[y] = orig_text
                chars = list(orig_text)
                for x, label in replacements:
                    chars[x] = label
                ed_obj.set_text_line(y, ''.join(chars))

                for x, _ in replacements:
                    ed_obj.attr(
                        MARKERS_ADD,
                        tag=self.ATTR_TAG,
                        x=x,
                        y=y,
                        len=1,
                        color_font=appx.html_color_to_int(self.color_font),
                        color_bg=appx.html_color_to_int(self.color_bg),
                        font_bold=True
                    )
        finally:
            self.updating = False

        self.step = 2

        self.set_corner_text(ed_obj, __('Ace Jump: press the label letter to jump (Esc - cancel)'))

    def _perform_jump(self, label_char):
        ed_obj = self.ed_sess
        pos = self.targets.get(label_char)
        if pos is None:
            pos = self.targets.get(label_char.lower())
        if pos is None:
            pos = self.targets.get(label_char.upper())
        self.stop()
        if pos and ed_obj:
            ed_obj.set_caret(pos[0], pos[1])

    def _key_to_char(self, key, state):
        is_shift = 's' in (state or '')
        if key == VK_SPACE and not is_shift:
            return ' '
        if 65 <= key <= 90:
            ch = chr(key)
            return ch if is_shift else ch.lower()
        if 48 <= key <= 57 and not is_shift:
            return chr(key)
        if 96 <= key <= 105 and not is_shift:
            return chr(key - 96 + 48)
        return None

    def get_numbers_first(self):
        self.numbers_first = ini_read(CONFIG_FILE, CONFIG_SECTION, 'numbers_first', str(self.numbers_first))
        labels_ = string.ascii_lowercase + string.ascii_uppercase + string.digits
        if self.numbers_first == '1':
            labels_ = string.digits + string.ascii_lowercase + string.ascii_uppercase

        return labels_

    def get_colors(self):
        self.color_font = ini_read(CONFIG_FILE, CONFIG_SECTION, 'color_font', str(self.color_font))
        self.color_bg = ini_read(CONFIG_FILE, CONFIG_SECTION, 'color_bg', str(self.color_bg))

        return self.color_font, self.color_bg

    def config(self):
        ini_write(CONFIG_FILE, CONFIG_SECTION, 'numbers_first', str(self.numbers_first))
        ini_write(CONFIG_FILE, CONFIG_SECTION, 'color_font', str(self.color_font))
        ini_write(CONFIG_FILE, CONFIG_SECTION, 'color_bg', str(self.color_bg))
        file_open(CONFIG_FILE)

        lines = [ed.get_text_line(i) for i in range(ed.get_line_count())]
        try:
            index = lines.index('[' + CONFIG_SECTION + ']')
            ed.set_caret(0, index)
        except:
            pass
