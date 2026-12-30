"""shshd-runtime: Report a Problem's page (ROADMAP 3.82; owner, 2026-12-28: as easy as it can be, for testers who aren't tech
savvy). One page over whatever was open: a field for what went wrong, which may stay empty, a small picture of the screen as it
was, what goes along, and Send. Then "Sent. Thank you!", and back to the same place.

It is the app's own card (desktop_app_hd.AppCard) in every game, as it has to open when a game's own look is what broke. Drawn,
and given every input, by Application while it is open (`Application.report`); the story under it is paused already.

The field: a computer types at once; a phone's keyboard comes with a tap on it, and the card is then the field and the buttons
alone, at the frame's top, clear of the keyboard; a controller opens the on-screen keyboard (onscreen_keyboard.py) with its
confirm button. Tapping the picture leaves it out (it can show a name the player typed). What's sent: problem_report.py.

Under it a name, or a Discord one, for a player who may be asked about it: optional, and kept for the next report.

In a story the project doesn't have (known_files.py), Send leads to a question first: Include Episode or Send Without (ROADMAP
3.88)."""
from io import BytesIO
import logging
from pathlib import Path

from . import addon_help, dark_mode, graphics as pygame, menu_text, motion as ui_motion, problem_report
from .desktop_app_hd import AppCard
from .desktop_pause_hd import BORDER, FOOT, FRAME, HEADER, PANEL_W, PANEL_X, S, SLIDE_MS, ease_in_out
from .onscreen_keyboard import DONE, Keyboard, geometry
from .pointer import step_focus
from .settings import REPORT_NAME_MOST

TITLE = 'Report a Problem'
HINT = 'What went wrong, and what were you doing? You can also leave this empty.'
GOES = ('Sent with it: your name if you add it, {picture}the app\'s version and log, your device\'s model and system, your settings, your '
        'add-ons\' names, and a copy of your place in {story} with its last lines. Not your email, nor names typed in a story{shown}.')
SHOWN = ' unless the picture shows them'
PICTURE, LEFT_OUT = 'this picture, ', '{Tap} to add the picture'
LEAVE_OUT = '{Tap} the picture to leave it out.'
SENDING = 'Sending your report...'
SENT = 'Sent. Thank you!'
BEHIND = "Thank you! Your report is kept. It goes out by itself once your last report's episode is in, or the next time the app starts."
THE_STORY, LAST_STORY = 'the story', 'the story you left last'
REPORTED, WAITING = 'Report Sent', 'Report Waiting to Send'      # (a stopped story's button, after one)
LATER = ("The report couldn't be sent just now, so the app is keeping it. It goes out by itself the next time the app starts with "
         'an internet connection.')
STOPPED = '{app} {how} last time{where}. A report would help us find out why. Nothing you saved is lost.'
HOW = dict(froze='stopped responding')                          # (else:)
CLOSED = 'closed unexpectedly'
STOPPED_HINT = 'What were you doing when it happened? You can also leave this empty.'
STOPPED_GOES = ("Sent with it: your name if you add it, where the app was when it happened, its version and log, your device's model and system, your settings, "
                "your add-ons' names, and a copy of your last save. Not your email, nor names typed in a story.")
NAME_LABEL, NAME_HINT = 'Your name or Discord:', 'optional'      # (so they can be asked about it; owner, 2026-12-28)
ASK = ('"{title}" is an episode we don\'t have, so its file would help us find the problem. Include it ({size})? It goes only to the '
       'project\'s private reports.')
ASK_ADDONS = ' {names} would go with it ({size}).'
ASK_LEFT = ' {names} is too large to send.', ' {names} are too large to send.'
FOLLOWING = 'Sent. Thank you! The episode is going out now: it can take a moment, and carries on while you use the app.'
FOLLOWED = 'Sent, with the episode. Thank you!'
FOLLOWS = 'Sent. Thank you! The episode goes out by itself the next time the app starts with an internet connection.'
REFUSED = "The report couldn't be sent. You can save a copy of it instead, and send that yourself."
UNKEPT = "The report couldn't be kept on this device. You can save a copy of it instead."

FIELD, NAME, SEND, BACK, SHOT, COPY, OK, KEY = 'field', 'name', 'send', 'back', 'shot', 'copy', 'ok', 'key'
FIELDS = (FIELD,), (NAME,)
INCLUDE, WITHOUT = 'include', 'without'
START, LATER_ON = 'start', 'later'              # the offer's buttons
LEFT = 31                               # the body's inset from the panel's sides
TEXT_PX, NOTE_PX, PITCH = 28, 24, 1.22
SHOT_BOX = 190, 270                     # the picture's room, in points
KEYS_GAP = 14
ASK_WAIT_MS = 400                       # before the question about a story's file takes a press (a second tap on Send isn't one)


class CommentKeyboard(Keyboard):
    """The on-screen keyboard for the comment, or the name (`most`): letters, digits and spaces, with Shift."""

    def __init__(self, draft='', most=problem_report.COMMENT_MOST):
        super().__init__({'allow_space': True}, draft)
        self.keys = geometry(True)
        self.shift, self.most = capital(draft), most

    def typed(self, draft, char):
        return accepted(draft, char, self.most) or None

    def shift_useful(self, draft):
        return True


def capital(draft):
    """Whether the next letter starts a sentence."""
    return not draft.strip() or draft.rstrip(' ')[-1:] in '.!?\n'


def accepted(draft, text, most=problem_report.COMMENT_MOST):
    """What of `text` a field takes after `draft`."""
    return ''.join(c for c in text if c.isprintable())[:max(0, most - len(draft))]


def field_lines(text, measure, width):
    """`text` in lines at most `width` wide by `measure`, every space kept (so the caret stands after one), a word too long for
    a line broken."""
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for index, word in enumerate(paragraph.split(' ')):
            trial = line + ' ' + word if index else word
            if measure(trial) <= width:
                line = trial
                continue
            if index and line:
                lines.append(line)
                line = ''
            while measure(word) > width and len(word) > 1:
                cut = next((n for n in range(len(word) - 1, 0, -1) if measure(word[:n]) <= width), 1)
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        lines.append(line)
    return lines


def screen_picture(app):
    """The screen as it was, at most problem_report.PICTURE_WIDTH across: the story without its pause menu, or the window. None
    where it can't be drawn (which may be what is reported)."""
    width = problem_report.PICTURE_WIDTH
    game = app.game if app.screen == 'game' else None
    if game is not None:
        try:
            return game.snapshot((width, 0), shaped=True)
        except Exception as error:
            logging.warning('The report has no picture of the story: %s', error)
    try:
        window = pygame.display.get_surface()
        w, h = window.get_size()
        k = min(1, width / w, 2 * width / h)
        return pygame.transform.smoothscale(window, (max(1, round(w * k)), max(1, round(h * k))))
    except Exception as error:
        logging.warning('The report has no picture: %s', error)
        return None


def jpeg(surface):
    stream = BytesIO()
    pygame.image.save(surface, stream, 'jpg')
    return stream.getvalue()


def listed(names):
    return names[0] if len(names) == 1 else f'{", ".join(names[:-1])} and {names[-1]}'


def question(files):
    """What the page asks about a story's files (problem_report.story_files)."""
    from .application import size_text
    text = ASK.format(title=files[0]['name'], size=size_text(files[0]['size']))
    going = [file for file in files[1:] if file['goes']]
    left = [f'"{file["name"]}"' for file in files if not file['goes']]
    if going:
        names = [f'"{file["name"]}"' for file in going]
        text += ASK_ADDONS.format(names=('Its add-on ' if len(names) == 1 else 'Its add-ons ') + listed(names),
                                  size=size_text(sum(file['size'] for file in going)))
    return text + (ASK_LEFT[len(left) > 1].format(names=listed(left)) if left else '')


def stopped_text(stopped):
    """What the offer says of a run that ended (crash_watch.CrashWatch.stopped)."""
    from .launcher import APP_NAME
    place = stopped.get('place') if isinstance(stopped.get('place'), dict) else {}
    where = f', in "{place["episode"]}"' if place.get('episode') else ''
    return STOPPED.format(app=APP_NAME, how=HOW.get(stopped.get('ended'), CLOSED), where=where)


class ReportPage:
    """The open page. `stage`: 'offer' first where it is about a run that crashed or stood still (`stopped`), 'write', 'ask' where the story's file could go along, then 'sending', and 'done' with `text`."""

    def __init__(self, app, outbox, folder, *, pad=False, stopped=None):
        self.app, self.outbox, self.folder, self.stopped = app, outbox, Path(folder), stopped
        self.card = AppCard()
        self.stage, self.text, self.report = 'write', '', None
        self.draft, self.name = getattr(app, 'report_draft', ''), app.settings.report_name
        self.field = FIELD                          # the field typing goes to
        self.files, self.include, self.following = None, False, False      # (the story's; whether they go; on their way)
        self.picture = screen_picture(app) if stopped is None else None
        self.with_picture = self.picture is not None
        # A computer's keyboard types from the start; a phone's covers half the page, so it waits for a tap.
        self.typing = not (pygame.touch_screen or pad)
        self.keyboard = None                        # the drawn keys, while a controller types
        # (a controller starts on the comment, never on Send: a press too many would send a report nobody has read. Audit REP-7)
        self.focus, self.pressed = (FIELD,) if pad else None, None
        self.wait = 0                               # ms before a button takes a press
        self.text_input = False
        self.buttons, self.kept = [], None          # (what the page was drawn from, its canvas, its buttons)
        self.age = SLIDE_MS if ui_motion.reduced() else 0
        if stopped is not None:
            self.stage, self.text, self.typing, self.focus = 'offer', stopped_text(stopped), False, (START,) if pad else None

    # -- what it does -------------------------------------------------------------------------------------------------

    def can_send(self):
        return self.outbox.address is not None

    def command(self, command):
        kind = command[0]
        if kind == KEY:
            self.press_key(command[1])
        elif kind in (FIELD, NAME):
            self.typing, self.keyboard, self.field = True, None, kind
            if self.text_input:
                pygame.key.start_text_input()       # (a phone's keyboard put away with Back comes again)
        elif kind == SHOT:
            self.with_picture = not self.with_picture
        elif kind == SEND:
            self.send()
        elif kind == COPY:
            self.save_copy()
        elif kind in (INCLUDE, WITHOUT):
            self.include = kind == INCLUDE
            self.send_report()
        elif kind == START:
            self.stage, self.field = 'write', FIELD
            self.typing, self.focus = not (pygame.touch_screen or self.app.from_pad), (FIELD,) if self.app.from_pad else None
        elif kind == LATER_ON:
            self.app.crash_watch.answered(declined=True)
            self.close()
        elif kind == BACK and self.stopped is not None and self.stage == 'write':
            self.finish('offer', stopped_text(self.stopped))
        elif kind in (BACK, OK):
            self.close()

    def close(self):
        """Back to what was open. A comment not sent is kept for the next time the page opens."""
        self.app.report_draft = self.draft if self.stage == 'write' else ''
        self.keep_name()
        self.typing = False
        self.sync_text()
        self.app.report = None
        self.app.cancel_pointer()

    def keep_name(self):
        """The name as the field has it, for the next report too."""
        try:
            self.app.settings.set_report_name(self.name)
        except OSError as error:
            logging.warning('The name for reports could not be kept: %s', error)

    def made(self):
        self.keep_name()
        name = self.name.strip()
        if self.report is None and self.stopped is not None:
            self.report = problem_report.build_stopped(self.app, self.folder, self.stopped, self.draft, name)
        elif self.report is None:
            picture = None
            if self.with_picture and self.picture is not None:
                try:
                    picture = jpeg(self.picture)
                except Exception as error:
                    logging.warning('The report has no picture: %s', error)
            self.report = problem_report.build(self.app, self.folder, self.draft, picture, self.story_files(), self.include, name)
        return self.report

    def story_files(self):
        if self.files is None:
            self.files = problem_report.story_files(self.app) if self.stopped is None else []
        return self.files

    def contents(self):
        """The files that go along, as (sha256, bytes), one read at a time."""
        for file in self.files if self.include else ():
            if file['goes']:
                try:
                    data = file['read']()
                except (OSError, ValueError) as error:
                    logging.warning('A file of the report could not be read: %s', error)
                    continue
                yield file['sha256'], data

    def send(self):
        if self.stage != 'write':
            return
        if not self.can_send():
            self.save_copy()
            return
        files = self.story_files()
        if files and files[0]['goes']:
            self.finish('ask', question(files))
            self.wait = ASK_WAIT_MS
            return
        self.send_report()

    def send_report(self):
        report = self.made()
        self.finish('sending', SENDING)
        try:
            self.outbox.submit(report, self.contents())
        except OSError as error:
            logging.warning('The report could not be kept: %s', error)
            self.finish('done', UNKEPT, copy=True)
            return
        self.told()                             # (kept, so it goes sooner or later)

    def told(self):
        if self.stopped is not None and self.app.crash_watch is not None:
            self.app.crash_watch.answered()

    def save_copy(self):
        try:
            path = problem_report.save_copy(self.made(), self.app.backup_folder(), self.contents())
        except (OSError, ValueError) as error:
            logging.warning('The report could not be saved: %s', error)
            self.finish('done', "The copy couldn't be saved.")
            return
        self.told()
        self.finish('done', f'Saved as "{path.name}" in {self.app.folder_text(path.parent)}.')

    def finish(self, stage, text, *, copy=False):
        self.stage, self.text, self.copy = stage, text, copy
        self.typing, self.keyboard, self.focus, self.pressed = False, None, None, None
        self.sync_text()

    def noted(self, result):
        """The page of a story that can't go on (Desktop.stuck) says a report about it is made."""
        game = getattr(self.app, 'game', None)
        if game is not None and result in (problem_report.SENT, problem_report.LATER) and getattr(game, 'stuck', None) is not None:
            game.reported = game.stuck, REPORTED if result == problem_report.SENT else WAITING

    copy = False                                    # whether the last page offers Save a Copy

    def tick(self, elapsed):
        self.age = min(SLIDE_MS, self.age + max(0, elapsed))
        self.wait = max(0, self.wait - max(0, elapsed))
        if self.stage == 'sending':
            result = self.outbox.outcomes.pop(self.report['id'], None)
            if result is not None:
                self.finish('done', {problem_report.SENT: SENT, problem_report.LATER: LATER}.get(result, REFUSED),
                            copy=result != problem_report.SENT)
                self.noted(result)
                self.following = result == problem_report.SENT and self.outbox.sending_file(self.report['id'])
                if self.following:
                    self.text = FOLLOWING
            elif self.outbox.behind_a_file(self.report['id']):
                self.finish('done', BEHIND)
                self.noted(problem_report.LATER)
        elif self.following and not self.outbox.sending_file(self.report['id']):
            self.following = False
            self.text = FOLLOWS if self.outbox.waiting_files(self.report['id']) else FOLLOWED
        self.sync_text()

    # -- typing -------------------------------------------------------------------------------------------------------

    def sync_text(self):
        """Text input on while the field takes it (not while a phone's controller types on the drawn keys)."""
        wanted = (self.typing and self.stage == 'write' and self.app.active
                  and not (pygame.touch_screen and self.keyboard is not None))
        area = getattr(self.app, 'viewport', None)
        if wanted and area is not None:
            # (where SDL is told the text is: left at the window's corner, Android moves the whole app down. Before the
            # keyboard is asked for, as Android reads it then; g54, 2026-12-28)
            pygame.key.set_text_input_rect(pygame.Rect(area.x + area.width // 10, area.y + area.height // 5,
                                                       area.width * 4 // 5, max(1, area.height // 20)))
        if wanted != self.text_input:
            (pygame.key.start_text_input if wanted else pygame.key.stop_text_input)()
            self.text_input = wanted

    @property
    def value(self):
        """The text of the field typing goes to."""
        return self.draft if self.field == FIELD else self.name

    @value.setter
    def value(self, text):
        if self.field == FIELD:
            self.draft = text
        else:
            self.name = text

    def most(self):
        return problem_report.COMMENT_MOST if self.field == FIELD else REPORT_NAME_MOST

    def typed(self, text):
        self.value += accepted(self.value, text, self.most())

    def press_key(self, index):
        keys = self.keyboard
        if keys is None or not 0 <= index < len(keys.keys):
            return
        keys.focus = index
        result = keys.press(index, self.value)
        if result is None:
            return
        if result[0] == 'type':
            self.typed(result[1])
        elif result[0] == 'erase':
            self.value = self.value[:-1]
        elif result[0] == DONE:
            self.stop_typing((SEND,))
            return
        keys.shift = capital(self.value) if self.field == FIELD else self.value[-1:] in ('', ' ')

    def stop_typing(self, focus=None):
        self.typing, self.keyboard, self.focus = False, None, focus

    # -- input --------------------------------------------------------------------------------------------------------

    def event(self, event):
        """The page's input: all of it, while it is open."""
        if event.type == pygame.TEXTINPUT:
            if self.typing and self.stage == 'write':
                self.typed(event.text)
        elif event.type == pygame.KEYDOWN:
            self.key(event)
        elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            self.pointer(event)
        return True

    def pointer(self, event):
        if event.type == pygame.MOUSEMOTION:
            return
        if getattr(event, 'button', 1) != 1:
            return
        point = self.app.picker_point(event.pos)
        hit = next((command for rect, command in reversed(self.buttons) if rect.collidepoint(point)), None)
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.focus, self.pressed = None, None if self.wait else hit
            return
        pressed, self.pressed = self.pressed, None
        if hit is None and pressed is None and self.typing and pygame.touch_screen and self.keyboard is None:
            self.stop_typing()                          # (beside the small card: the whole page again)
        if hit is not None and hit == pressed:
            if hit[0] not in (FIELD, NAME, KEY):
                self.app._click_sound()
            self.command(hit)

    def key(self, event):
        key, pad = event.key, getattr(event, 'controller', None) is not None
        confirm = key in (pygame.K_RETURN, getattr(pygame, 'K_KP_ENTER', None))
        steps = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        if key == pygame.K_ESCAPE:
            if self.keyboard is not None:
                self.stop_typing((self.field,))     # (the drawn keys first, then the page)
            elif self.stage == 'ask':
                self.finish('write', '')
            elif self.stage == 'offer':
                self.command((LATER_ON,))
            elif self.stage == 'write':
                self.command((BACK,))
            else:
                self.close()
        elif self.keyboard is not None and key in steps:
            self.keyboard.move(*steps[key])
        elif self.keyboard is not None and pad and (confirm or key == pygame.K_SPACE):
            self.press_key(self.keyboard.focus)
        elif key == pygame.K_BACKSPACE:
            if self.typing:
                self.value = self.value[:-1]
        elif key in steps or key == pygame.K_TAB:
            targets = [command for _, command in self.buttons if command[0] != KEY]
            back = key in (pygame.K_LEFT, pygame.K_UP)
            now = self.focus if self.focus in targets else (self.field,) if self.typing and (self.field,) in targets else None
            self.focus = step_focus(targets, now, -1 if back else 1)
            if not pygame.touch_screen:
                self.typing = self.focus in FIELDS
                self.field = self.focus[0] if self.typing else self.field
        elif confirm or key == pygame.K_SPACE:
            if self.wait or self.age < SLIDE_MS and self.focus is not None:
                return                              # (still sliding in, as for a pointer)
            if self.focus in FIELDS and pad:
                self.typing, self.field = True, self.focus[0]
                self.keyboard = CommentKeyboard(self.value, self.most())
            elif self.focus is not None and self.focus not in FIELDS:
                self.app._click_sound()
                self.command(self.focus)
            elif confirm and self.typing and pygame.touch_screen:
                self.stop_typing()                  # (a phone keyboard's Enter puts it away, and the whole page shows)
            elif confirm and self.typing and self.field == NAME:
                self.stop_typing((SEND,))
            elif confirm and self.typing and len(self.draft) < problem_report.COMMENT_MOST:
                self.draft += '\n'
            elif confirm and self.stage == 'done':
                self.command((OK,))

    # -- drawing ------------------------------------------------------------------------------------------------------

    def frame(self):
        """The page's frame in points: a menu's, but never a 4:3 one (its card is 3:4's)."""
        width, height = self.app.menu_frame()
        return FRAME[0], height if width == FRAME[0] else FRAME[1]

    def look(self, height, pads):
        keys = self.keyboard
        return (self.stage, self.text, self.copy, self.draft, self.name, self.field, self.with_picture, self.typing, self.focus, self.pressed, height, pads,
                None if keys is None else (keys.focus, keys.shift), dark_mode.on(), menu_text.scale(), pygame.touch_screen,
                pygame.Surface)

    def draw(self):
        """The page's canvas; its buttons in `buttons`."""
        height = self.frame()[1]
        pads = self.app.menu_top_pad(height), self.app.menu_bottom_pad(height)
        look = self.look(height, pads)
        if self.kept is None or self.kept[0] != look:
            layer = pygame.Surface((FRAME[0] * S, round(height * S)), pygame.SRCALPHA).convert_alpha()
            card, buttons = self.card, []
            card.frame_height, (card.top_pad, card.bottom_pad), card.pressed = height, pads, self.pressed
            (self.write_page if self.stage == 'write' else self.last_page)(layer, buttons)
            self.kept = look, layer, buttons
        backdrop = self.app.app_screens.backdrop(height, False)
        canvas = backdrop.copy()
        k = ease_in_out(self.age / SLIDE_MS)
        canvas.blit(self.kept[1], (round((1 - k) * canvas.get_width()), 0))
        self.buttons = list(self.kept[2]) if k >= 1 else []
        return canvas

    def lit(self, *command):
        return command in (self.focus, self.pressed)

    def footer(self, layer, buttons, bottom, action):
        card = self.card
        card.rect(layer, card.SEPARATOR_COLOR, (PANEL_X + BORDER, bottom - FOOT, PANEL_W - 2 * BORDER, 1))
        buttons.append((card.back_button(layer, bottom, lit=self.lit(BACK)), (BACK,)))
        buttons.append((card.footer_action(layer, bottom, action, lit=self.lit(SEND)), (SEND,)))

    def write_page(self, layer, buttons):
        card, width = self.card, PANEL_W - 2 * LEFT
        low, high = card.page_bounds()
        small = self.typing and (pygame.touch_screen or self.keyboard is not None)  # (over a phone's or the drawn keyboard)

        def laid_out():
            """The sizes at the text's current scale: (note lines, note px, pitch, picture size, field height, name's, body height).
            While a keyboard covers the page, the one field typed in has it alone."""
            px, note_px = menu_text.px(TEXT_PX), menu_text.px(NOTE_PX)
            pitch, note_pitch = px * PITCH, note_px * PITCH
            field, name = pitch * (3 if small else 4) + 28, note_pitch + 22
            if small:
                field, name = (field, 0) if self.field == FIELD else (0, name)
                return [], note_px, note_pitch, None, field, name, field + name + 36
            size, room = None, width
            if self.picture is not None:
                w, h = self.picture.get_size()
                k = min(SHOT_BOX[0] / w, SHOT_BOX[1] / h)
                size = w * k, h * k
                room = width - size[0] - 22
            told = dict(picture=PICTURE, shown=SHOWN) if self.with_picture else dict(picture='', shown='')
            told['story'] = THE_STORY if getattr(self.app, 'screen', '') == 'game' or getattr(self.app, 'paused_menu', False) else LAST_STORY
            notes = card.wrapped(GOES.format(**told) if self.stopped is None else STOPPED_GOES, note_px, room)
            if self.with_picture:
                notes += [''] + card.wrapped(addon_help.fill(LEAVE_OUT, pygame.input_kind()), note_px, room)
            below = max(size[1] if size else 0, len(notes) * note_pitch)
            return notes, note_px, note_pitch, size, field, name, 18 + field + 14 + name + 20 + below + 20
        with menu_text.at(menu_text.largest(lambda: HEADER + laid_out()[6] + FOOT <= high - low)):
            notes, note_px, note_pitch, size, field, name, body_height = laid_out()
            px = menu_text.px(TEXT_PX)
        height = HEADER + body_height + FOOT
        top = low if small else max(low, (card.frame_height - height) / 2)
        body = card.panel(layer, top, top + height, TITLE, opaque=True)
        inside = PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, body_height
        card.rect(layer, card.PAGE_BACKGROUND, inside)
        card.rect(layer, card.SEPARATOR_COLOR, (*inside[:3], 1))
        y = body + 18
        if field:
            box = pygame.Rect(round(PANEL_X + LEFT), round(y), width, round(field))
            self.draw_field(layer, box, px)
            buttons.append((box, (FIELD,)))
            y = box.bottom + 14
        if name:
            box = pygame.Rect(round(PANEL_X + LEFT), round(y), width, round(name))
            self.draw_name(layer, box, note_px)
            buttons.append((box, (NAME,)))
        if not small:
            y, x = box.bottom + 20, PANEL_X + LEFT
            if size is not None:
                shot = pygame.Rect(round(x), round(y), round(size[0]), round(size[1]))
                self.draw_picture(layer, shot)
                buttons.append((shot, (SHOT,)))
                x += size[0] + 22
            for index, line in enumerate(notes):
                card.text(layer, line, x, y + index * note_pitch, note_px, card.TEXT_COLOR)
        self.footer(layer, buttons, top + height, 'Send' if self.can_send() else 'Save')
        if self.keyboard is not None:
            card.draw_keys(layer, buttons, top + height + KEYS_GAP, self.keyboard, self.value, KEY)

    def draw_box(self, layer, box, field):
        if self.lit(field) and not self.typing:
            self.card.rect(layer, (255, 214, 102), box.inflate(8, 8), 12)
        self.card.rows_field(layer, box)

    def draw_name(self, layer, box, px):
        """The name's field: what it is for, then the name on the one line, its end where it is too long."""
        card, typing = self.card, self.typing and self.field == NAME
        self.draw_box(layer, box, NAME)
        font, y = card.font(px), box.y + (box.height - px * 1.15) / 2
        label = font.render(NAME_LABEL, True, card.TEXT_COLOR)
        layer.blit(label, (round((box.x + 16) * S), round(y * S)))
        x = box.x + 16 + label.get_width() / S + 10
        room, name = box.right - 16 - x, self.name
        while name and font.size(name)[0] / S > room:
            name = name[1:]
        surface = font.render(name or NAME_HINT, True, card.entry_ink())
        if not name:
            surface.set_alpha(120)
        layer.blit(surface, (round(x * S), round(y * S)))
        if typing:
            card.rect(layer, card.TITLE_COLOR, (x + (surface.get_width() / S + 2 if name else -4), y, 3, px * 1.1))

    def draw_field(self, layer, box, px):
        card = self.card
        self.draw_box(layer, box, FIELD)
        font, pitch, room = card.font(px), px * PITCH, box.width - 32
        lines = field_lines(self.draft or (HINT if self.stopped is None else STOPPED_HINT), lambda text: font.size(text)[0] / S, room)
        fit = max(1, int((box.height - 20) / pitch))
        shown = lines[-fit:] if self.draft else lines[:fit]
        for index, line in enumerate(shown):
            if line:
                surface = font.render(line, True, card.entry_ink())
                if not self.draft:
                    surface.set_alpha(120)
                layer.blit(surface, (round((box.x + 16) * S), round((box.y + 12 + index * pitch) * S)))
        if self.typing and self.field == FIELD:
            row = len(shown) - 1 if self.draft else 0
            x = box.x + 16 + (font.size(shown[row])[0] / S + 2 if self.draft else -4)
            card.rect(layer, card.TITLE_COLOR, (x, box.y + 12 + row * pitch, 3, px * 1.1))

    def draw_picture(self, layer, shot):
        card = self.card
        card.rect(layer, (255, 214, 102) if self.lit(SHOT) else card.SEPARATOR_COLOR, shot.inflate(6, 6), 4)
        size = round(shot.width * S), round(shot.height * S)
        if self.with_picture:
            layer.blit(pygame.transform.smoothscale(self.picture, size).convert_alpha(), (shot.x * S, shot.y * S))
            return
        card.rect(layer, card.PAGE_BACKGROUND, shot)
        lines = card.wrapped(addon_help.fill(LEFT_OUT, pygame.input_kind()), 20, shot.width - 16)
        for index, line in enumerate(lines):
            card.text(layer, line, shot.centerx, shot.centery + (index - len(lines) / 2) * 26, 20, card.TEXT_COLOR, center=True)

    def last_page(self, layer, buttons):
        """The question, sending, and what came of it: a few words, and OK (with Save a Copy where it didn't go out)."""
        card = self.card
        low, high = card.page_bounds()

        def laid_out():
            px = menu_text.px(30)
            lines = card.wrapped(self.text, px, PANEL_W - 2 * LEFT)
            return px, lines, len(lines) * px * 1.25 + 70
        with menu_text.at(menu_text.largest(lambda: HEADER + laid_out()[2] + FOOT <= high - low)):
            px, lines, body_height = laid_out()
        height = HEADER + body_height + FOOT
        top = (card.frame_height - height) / 2
        body = card.panel(layer, top, top + height, TITLE, opaque=True)
        card.rect(layer, card.PAGE_BACKGROUND, (PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, body_height))
        for y in (body, top + height - FOOT):
            card.rect(layer, card.SEPARATOR_COLOR, (PANEL_X + BORDER, y, PANEL_W - 2 * BORDER, 1))
        for index, line in enumerate(lines):
            card.text(layer, line, 384, body + 35 + index * px * 1.25, px, card.TEXT_COLOR, center=True)
        foot = top + height - 71
        if self.stage in ('ask', 'offer'):
            two = (('Send Without', WITHOUT), ('Include Episode', INCLUDE)) if self.stage == 'ask' else (('No Thanks', LATER_ON), ('Report It', START))
            for x, width, (label, command) in ((PANEL_X + 14, 262, two[0]), (PANEL_X + PANEL_W - 14 - 290, 290, two[1])):
                buttons.append((card.button(layer, pygame.Rect(x, foot, width, 58), label, orange=command in (INCLUDE, START),
                                            lit=self.lit(command)), (command,)))
            return
        if self.copy:
            box = pygame.Rect(PANEL_X + 14, foot, 250, 58)
            buttons.append((card.button(layer, box, 'Save a Copy', orange=False, lit=self.lit(COPY)), (COPY,)))
        box = (pygame.Rect(PANEL_X + PANEL_W - 14 - 156, foot, 156, 58) if self.copy
               else pygame.Rect(384 - 78, foot, 156, 58))
        buttons.append((card.button(layer, box, 'OK' if self.stage == 'done' else 'Close', lit=self.lit(OK)), (OK,)))
