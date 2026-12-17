"""Structured authoring dialogs shared by character and minigame inspectors."""
from copy import deepcopy
import json

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QScrollArea,
    QSpinBox, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

from .model import ProjectError


LIST_TEMPLATES = {
    'symbols': ['A', 26000],
    'expressions': None,
    'tutorials': dict(title='Practice', body='Connect the word.', position=0, tap_to_advance=False,
                      hide_board=False, width=3, height=3, heading='Practice', prompt='Find CAT',
                      words=['CAT'], highlight=True, fixed_board='CAT\nAAA\nAAA', show_hints=True,
                      animate=True, timed=False, failure_next=-1, success_next=-2),
}

# Fields edited from a short list rather than typed (key: [(label, value)]).
CHOICE_FIELDS = {
    # GENDER_KEY_PLAN.md G4 (owner, 2026-12-10): who a Cause of Death character is, for Story UI's Surviving High School look.
    'speaker_type': [('Not set (gray)', None), ('Blue', 'blue'), ('Pink', 'pink'), ('Gray', 'gray')],
}
NAME_TYPES = [('Person (yellow box)', 'person'), ('Blue', 'blue'), ('Pink', 'pink'), ('Gray (a thing)', 'gray')]


def value_field(value, parent=None, key=None):
    """Return a widget and a typed getter; containers have their own row editor."""
    if key in CHOICE_FIELDS:
        widget = QComboBox(parent)
        for label, choice in CHOICE_FIELDS[key]:
            widget.addItem(label, choice)
        widget.setCurrentIndex(max(0, widget.findData(value)))
        return widget, widget.currentData
    if isinstance(value, (dict, list)):
        current = deepcopy(value)
        button = QPushButton(f'Edit {len(value)} ' + ('fields…' if isinstance(value, dict) else 'items…'), parent)
        def edit():
            dialog = (RecordDialog(current, parent) if isinstance(current, dict) else
                      ListDialog([None] * 5 if key == 'expressions' and not current else current,
                                 parent, template=LIST_TEMPLATES.get(key)))
            if dialog.exec() == QDialog.DialogCode.Accepted:
                current.clear(); current.update(dialog.value) if isinstance(current, dict) else current.extend(dialog.value)
                button.setText(f'Edit {len(current)} items…')
        button.clicked.connect(edit)
        return button, lambda: deepcopy(current)
    if type(value) is bool:
        widget = QCheckBox(parent); widget.setChecked(value)
        return widget, widget.isChecked
    if type(value) is int:
        widget = QSpinBox(parent); widget.setRange(-32768, 65535); widget.setValue(value)
        return widget, widget.value
    widget = QLineEdit('null' if value is None else str(value), parent)
    return widget, (lambda: json.loads(widget.text())) if value is None else widget.text


class RecordDialog(QDialog):
    def __init__(self, record, parent=None, title='Edit fields', hidden=()):
        super().__init__(parent)
        self.setWindowTitle(title); self.resize(560, 650)
        layout = QVBoxLayout(self)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        panel = QWidget(); form = QFormLayout(panel); self.getters = {}
        for key, value in record.items():
            if key in hidden:                            # (kept as it is, not shown)
                self.getters[key] = lambda value=deepcopy(value): deepcopy(value)
                continue
            field, getter = value_field(value, self, key)
            field.setObjectName(key); self.getters[key] = getter
            form.addRow(key.replace('_', ' ').capitalize(), field)
        scroll.setWidget(panel); layout.addWidget(scroll)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def accept(self):
        try:
            self.value = {key: getter() for key, getter in self.getters.items()}
        except (ValueError, TypeError) as error:
            QMessageBox.warning(self, 'Invalid value', str(error)); return
        super().accept()


class ListDialog(QDialog):
    def __init__(self, values, parent=None, title='Edit items', template=None, hidden=()):
        super().__init__(parent)
        self.value = deepcopy(values); self.template = template; self.hidden = hidden
        self.setWindowTitle(title); self.resize(650, 480)
        layout = QVBoxLayout(self); self.items = QListWidget(); layout.addWidget(self.items)
        buttons = QHBoxLayout()
        for label, callback in (('Edit', self.edit), ('Add', self.add), ('Duplicate', self.duplicate),
                                ('Remove', self.remove), ('Move up', lambda: self.move(-1)),
                                ('Move down', lambda: self.move(1))):
            button = QPushButton(label); button.clicked.connect(callback); buttons.addWidget(button)
        layout.addLayout(buttons)
        self.items.itemDoubleClicked.connect(self.edit)
        done = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        done.accepted.connect(self.accept); done.rejected.connect(self.reject); layout.addWidget(done)
        self.refresh()

    def refresh(self, row=0):
        self.items.clear()
        for index, value in enumerate(self.value):
            self.items.addItem(f'{index + 1}. ' + (value.get('name', value.get('heading', str(value)))
                                               if isinstance(value, dict) else str(value)))
        self.items.setCurrentRow(row)

    def edit(self, *unused):
        row = self.items.currentRow()
        if row < 0: return
        value = self.value[row]
        if isinstance(value, list):
            dialog = ListDialog(value, self)
        else:
            dialog = RecordDialog(value if isinstance(value, dict) else {'value': value}, self, hidden=self.hidden)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.value[row] = dialog.value if isinstance(value, (list, dict)) else dialog.value['value']
            self.refresh(row)

    def add(self):
        self.value.append(deepcopy(self.template if self.template is not None else self.value[-1] if self.value else ''))
        if isinstance(self.value[-1], dict) and 'id' in self.value[-1] and isinstance(self.value[-1]['id'], str):
            import uuid
            self.value[-1]['id'] = uuid.uuid4().hex[:10]
        self.refresh(len(self.value) - 1); self.edit()

    def duplicate(self):
        row = self.items.currentRow()
        if row >= 0:
            self.value.insert(row + 1, deepcopy(self.value[row]))
            if isinstance(self.value[row + 1], dict) and isinstance(self.value[row + 1].get('id'), str):
                import uuid
                self.value[row + 1]['id'] = uuid.uuid4().hex[:10]
            self.refresh(row + 1)

    def remove(self):
        row = self.items.currentRow()
        if row >= 0:
            self.value.pop(row); self.refresh(max(0, row - 1))

    def move(self, delta):
        row = self.items.currentRow(); other = row + delta
        if 0 <= row < len(self.value) and 0 <= other < len(self.value):
            self.value[row], self.value[other] = self.value[other], self.value[row]; self.refresh(other)


class SpeakerNamesDialog(QDialog):
    """Speakers who aren't characters, by the name a line shows (GENDER_KEY_PLAN.md G4): Person keeps SHS's yellow box,
    Blue, Pink or Gray colour it (Gray for a thing: a phone, a radio). `found` are the story's own such speakers."""

    def __init__(self, names, found=(), parent=None):
        super().__init__(parent)
        self.setWindowTitle('Speaker names'); self.resize(520, 480); self.found = list(found)
        layout = QVBoxLayout(self)
        note = QLabel("Story UI's Surviving High School look colours each speaker in a Cause of Death story. Give the "
                      'type of each speaker who isn\'t one of your Characters, by the name their lines show. Anyone not '
                      'listed is a person (the yellow box).')
        note.setWordWrap(True); layout.addWidget(note)
        self.table = QTableWidget(0, 2); self.table.setHorizontalHeaderLabels(['Name', 'Type'])
        self.table.horizontalHeader().setStretchLastSection(True); layout.addWidget(self.table, 1)
        for name, kind in sorted(names.items()):
            self.add_row(name, kind)
        buttons = QHBoxLayout()
        for label, callback in (('Add', lambda: self.add_row('', 'person')), ('Add the story\'s speakers', self.add_found),
                                ('Remove', self.remove_row)):
            button = QPushButton(label); button.clicked.connect(callback); buttons.addWidget(button)
        layout.addLayout(buttons)
        done = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        done.accepted.connect(self.accept); done.rejected.connect(self.reject); layout.addWidget(done)

    def add_row(self, name, kind):
        row = self.table.rowCount(); self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(name))
        box = QComboBox()
        for label, value in NAME_TYPES:
            box.addItem(label, value)
        box.setCurrentIndex(max(0, box.findData(kind)))
        self.table.setCellWidget(row, 1, box)

    def names(self):
        out = {}
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            name = ' '.join((item.text() if item else '').split())
            if name:
                out[name] = self.table.cellWidget(row, 1).currentData()
        return out

    def add_found(self):
        listed = set(self.names())
        for name in self.found:
            if name not in listed:
                self.add_row(name, 'person')

    def remove_row(self):
        if self.table.currentRow() >= 0:
            self.table.removeRow(self.table.currentRow())

    def accept(self):
        self.value = self.names(); super().accept()


class CutsceneDialog(QDialog):
    """shshd-runtime: a storyboard cutscene's timeline: tables of shots, overlays and sounds (cutscenes.py). Times are milliseconds. A
    shot's window is the part of its picture that fills the frame, and one the frame's size is the sharpest and cheapest to draw. Preview
    from the node plays it.

    Other frame shapes (version 2, General's Aspect Ratio; owner, 2026-12-02): the tallest and widest frames the pictures serve; a shot
    fitted by Crop (its window at the tallest shape, cut about its centre) or Height (its window at the frame's shape, narrowed in a
    taller frame about its anchor, which may travel to Anchor to; Min width keeps it at least that wide by zooming out, and Min width
    to makes that travel too); an overlay may follow a shot (its number, from 1). Left at their plain values the spec stays version 1.

    Goes on at its hold, and fades to or from black (owner, 2026-12-02: User Test's opening): either version."""
    SHOT_COLUMNS = ('Picture', 'Start', 'End', 'From X', 'From Y', 'From W', 'From H', 'To X', 'To Y', 'To W', 'To H', 'Ease out',
                    'Fit', 'Anchor X', 'Anchor Y', 'Anchor to X', 'Anchor to Y', 'Min width', 'Min width to')
    OVERLAY_COLUMNS = ('Picture', 'Start', 'End', 'From center X', 'From center Y', 'From W', 'From H',
                       'To center X', 'To center Y', 'To W', 'To H', 'Follows shot')
    SOUND_COLUMNS = ('At', 'Sound')
    FADE_COLUMNS = ('Start', 'End', 'From black %', 'To black %')

    def __init__(self, spec, name, pictures, sounds, parent=None):
        """`pictures`, `sounds`: [(label, resource)] of what the project holds."""
        super().__init__(parent)
        self.setWindowTitle('Storyboard cutscene'); self.resize(1120, 720)
        self.pictures, self.sounds, self.spec = pictures, sounds, None
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(name, self)
        form.addRow('Name', self.name)
        self.width_field, self.height_field = self.number(spec['size'][0], 1, 8192), self.number(spec['size'][1], 1, 8192)
        size = QHBoxLayout(); size.addWidget(self.width_field); size.addWidget(self.height_field)
        form.addRow('Frame size', size)
        self.tallest = self.number(spec.get('tallest', spec['size'])[1], 1, 8192)
        self.tallest.setToolTip('The tallest frame the pictures serve, as tall at the frame size\'s width (9:21: 1792 for 768). '
                                'Left at the frame height, taller frames show the frame size centred.')
        form.addRow('Tallest frame height', self.tallest)
        self.widest = self.number(spec.get('widest', [0, 0])[1], 0, 8192)
        self.widest.setToolTip('The widest frame the pictures serve, as tall at the frame size\'s width (4:3: 576 for 768). '
                               '0: a wider frame shows the frame size across it, cut above and below.')
        form.addRow('Widest frame height', self.widest)
        self.hold = self.number(spec['hold'], 0, 3600000)
        self.hold.setToolTip('Where it stays until a press or Autoplay: its title card, if it has one.')
        form.addRow('Holds at', self.hold)
        self.skip = self.number(spec['skip'], 0, 3600000)
        self.skip.setToolTip('Where a press before it jumps to.')
        form.addRow('A press jumps to', self.skip)
        self.go_on = QCheckBox('Goes on by itself at its hold', self)
        self.go_on.setChecked(spec.get('go_on') is True)
        self.go_on.setToolTip('Off: it waits there for a press or Autoplay. On: it goes on as a press there would, '
                              'as an opening that runs the length of its music.')
        form.addRow('', self.go_on)
        self.music = QComboBox(self)
        self.music.addItem('None: its own clock', -1)
        for label, resource in sounds:
            self.music.addItem(label, resource)
        at = self.music.findData(spec.get('music', -1))
        self.music.setCurrentIndex(max(0, at))
        self.music.setToolTip('The track the clock follows, so sounds land on its beats. Start it just before this node.')
        form.addRow('Follows the music', self.music)
        layout.addLayout(form)
        self.shots = self.table(self.SHOT_COLUMNS, layout, 'Shots', self.add_shot)
        for shot in spec['shots']:
            self.add_shot(shot)
        self.overlays = self.table(self.OVERLAY_COLUMNS, layout, 'Overlays', self.add_overlay)
        for overlay in spec.get('overlays', ()):
            self.add_overlay(overlay)
        self.sound_rows = self.table(self.SOUND_COLUMNS, layout, 'Sounds', self.add_sound)
        for sound in spec.get('sounds', ()):
            self.add_sound(sound)
        self.fade_rows = self.table(self.FADE_COLUMNS, layout, 'Fades (black over the whole frame)', self.add_fade)
        for fade in spec.get('fades', ()):
            self.add_fade(fade)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def number(self, value, low=-100000, high=100000):
        field = QSpinBox(self); field.setRange(low, high); field.setValue(int(round(value)))
        return field

    def table(self, columns, layout, title, add):
        row = QHBoxLayout()
        row.addWidget(QLabel(title, self)); row.addStretch()
        adding, removing = QPushButton('Add', self), QPushButton('Remove', self)
        adding.clicked.connect(lambda: add()); row.addWidget(adding); row.addWidget(removing)
        layout.addLayout(row)
        table = QTableWidget(0, len(columns), self)
        table.setHorizontalHeaderLabels(list(columns))
        removing.clicked.connect(lambda: table.removeRow(table.currentRow()) if table.currentRow() >= 0 else None)
        layout.addWidget(table, 1)
        return table

    def picker(self, choices, current):
        box = QComboBox(self)
        for label, resource in choices:
            box.addItem(label, resource)
        box.setCurrentIndex(max(0, box.findData(current)))
        return box

    def add_shot(self, shot=None):
        from .cutscenes import blank_shot
        shot = shot or blank_shot(self.next_start(self.shots))
        row = self.shots.rowCount(); self.shots.insertRow(row)
        self.shots.setCellWidget(row, 0, self.picker(self.pictures, shot['image']))
        for column, value in enumerate((shot['start'], shot['end'], *shot['from'], *shot['to']), 1):
            self.shots.setCellWidget(row, column, self.number(value, -100000, 3600000))
        ease = QCheckBox(self); ease.setChecked(shot.get('ease') == 'out')
        self.shots.setCellWidget(row, 11, ease)
        fit = QComboBox(self)
        fit.addItem('Crop', 'crop'); fit.addItem('Height', 'height')
        fit.setCurrentIndex(fit.findData(shot.get('fit', 'crop')))
        self.shots.setCellWidget(row, 12, fit)
        anchor = shot.get('anchor', [0, 0])
        extra = (*anchor, *shot.get('anchor_to', anchor), shot.get('min_width', 0), shot.get('min_width_to', 0))
        for column, value in enumerate(extra, 13):
            self.shots.setCellWidget(row, column, self.number(value, 0 if column >= 17 else -100000, 100000))

    def add_overlay(self, overlay=None):
        from .cutscenes import blank_overlay
        overlay = overlay or blank_overlay()
        row = self.overlays.rowCount(); self.overlays.insertRow(row)
        self.overlays.setCellWidget(row, 0, self.picker(self.pictures, overlay['image']))
        for column, value in enumerate((overlay['start'], overlay['end'], *overlay['from'], *overlay['to']), 1):
            self.overlays.setCellWidget(row, column, self.number(value, -100000, 3600000))
        follow = overlay.get('follow')
        self.overlays.setCellWidget(row, 11, self.number(0 if follow is None else follow + 1, 0, 99))

    def add_sound(self, sound=None):
        sound = sound or dict(at=0, sound=0)
        row = self.sound_rows.rowCount(); self.sound_rows.insertRow(row)
        self.sound_rows.setCellWidget(row, 0, self.number(sound['at'], 0, 3600000))
        self.sound_rows.setCellWidget(row, 1, self.picker(self.sounds, sound['sound']))

    def add_fade(self, fade=None):
        fade = fade or dict(start=self.hold.value(), end=self.hold.value(), **{'from': 0, 'to': 100})
        row = self.fade_rows.rowCount(); self.fade_rows.insertRow(row)
        for column, (value, high) in enumerate(((fade['start'], 3600000), (fade['end'], 3600000), (fade['from'], 100),
                                                (fade['to'], 100))):
            self.fade_rows.setCellWidget(row, column, self.number(value, 0, high))

    def next_start(self, table):
        rows = table.rowCount()
        return table.cellWidget(rows - 1, 2).value() if rows else 0

    def read_row(self, table, row, count):
        return [table.cellWidget(row, column).value() for column in range(1, count)]

    def current_spec(self):
        """The tables as a spec, its shots and sounds in time order, as the format wants."""
        from .cutscenes import blank_spec
        spec = blank_spec()
        spec.update(size=[self.width_field.value(), self.height_field.value()], hold=self.hold.value(), skip=self.skip.value())
        if self.music.currentData() != -1:
            spec['music'] = self.music.currentData()
        if self.go_on.isChecked():
            spec['go_on'] = True
        fades = [dict(zip(('start', 'end', 'from', 'to'), (self.fade_rows.cellWidget(row, column).value() for column in range(4))))
                 for row in range(self.fade_rows.rowCount())]
        if fades:
            spec['fades'] = sorted(fades, key=lambda fade: fade['start'])
        later = False                    # (a version 2 field in use)
        for row in range(self.shots.rowCount()):
            start, end, *numbers = self.read_row(self.shots, row, 11)
            shot = {'image': self.shots.cellWidget(row, 0).currentData(), 'start': start, 'end': end, 'from': numbers[:4], 'to': numbers[4:]}
            if self.shots.cellWidget(row, 11).isChecked():
                shot['ease'] = 'out'
            if self.shots.cellWidget(row, 12).currentData() == 'height':
                x, y, to_x, to_y, least, least_to = (self.shots.cellWidget(row, column).value() for column in range(13, 19))
                shot.update(fit='height', anchor=[x, y])
                if [to_x, to_y] != [x, y]:
                    shot['anchor_to'] = [to_x, to_y]
                if least:
                    shot['min_width'] = least
                if least_to:
                    shot['min_width_to'] = least_to
                later = True
            spec['shots'].append(shot)
        for row in range(self.overlays.rowCount()):
            start, end, *numbers = self.read_row(self.overlays, row, 11)
            overlay = {'image': self.overlays.cellWidget(row, 0).currentData(), 'start': start, 'end': end,
                       'from': numbers[:4], 'to': numbers[4:]}
            follow = self.overlays.cellWidget(row, 11).value()
            if follow:
                overlay['follow'] = follow - 1
                later = True
            spec['overlays'].append(overlay)
        width, height = spec['size']
        tallest, widest = self.tallest.value(), self.widest.value()
        if later or tallest > height or widest:
            spec['version'] = 2
            spec['tallest'] = [width, max(tallest, height)]
            if widest:
                spec['widest'] = [width, widest]
        for row in range(self.sound_rows.rowCount()):
            spec['sounds'].append(dict(at=self.sound_rows.cellWidget(row, 0).value(), sound=self.sound_rows.cellWidget(row, 1).currentData()))
        spec['shots'].sort(key=lambda shot: shot['start'])
        spec['sounds'].sort(key=lambda sound: sound['at'])
        return spec

    def accept(self):
        from .cutscenes import spec_bytes
        spec = self.current_spec()
        try:
            spec_bytes(spec)
        except ProjectError as error:
            QMessageBox.warning(self, 'Storyboard cutscene', str(error))
            return
        self.spec = spec
        super().accept()


class TranslationsDialog(QDialog):
    def __init__(self, project, parent=None):
        from .features import text_fields
        super().__init__(parent)
        self.setWindowTitle('Translations'); self.resize(1000, 600)
        self.locales = deepcopy(project.locales); self.fields = text_fields(project)
        layout = QVBoxLayout(self); self.language = QComboBox()
        for name, code in (('English', 'en'), ('French', 'fr'), ('Italian', 'it'), ('German', 'de'), ('Spanish', 'es')):
            self.language.addItem(name, code)
        self.language.setCurrentIndex(self.language.findData(project.language))
        layout.addWidget(self.language)
        layout.addWidget(QLabel('Empty translations use the original text. Story text uses native Latin-1 encoding.'))
        self.table = QTableWidget(0, 3); self.table.setHorizontalHeaderLabels(['Field', 'Original', 'Translation'])
        layout.addWidget(self.table); self.current = self.language.currentData(); self.populate()
        self.language.currentIndexChanged.connect(self.change)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def populate(self):
        from PySide6.QtCore import Qt
        self.table.setRowCount(len(self.fields))
        for row, (key, value) in enumerate(self.fields.items()):
            for column, text in enumerate((key, value, self.locales.get(self.current, {}).get(key, ''))):
                item = QTableWidgetItem(text)
                if column < 2: item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()

    def store(self):
        self.locales[self.current] = {key: self.table.item(row, 2).text() for row, key in enumerate(self.fields)
                                     if self.table.item(row, 2).text()}

    def change(self):
        self.store(); self.current = self.language.currentData(); self.populate()

    def accept(self):
        self.store(); super().accept()


class CorrectionsDialog(QDialog):
    """Story Corrections the episode carries (owner, 2026-12-17): a fix for each line already written, which the player
    shows while Story Corrections is on; the episode keeps the line as written. A fix kept for a line changed since is
    listed by itself, its corrected text shown for rewriting (it isn't exported)."""
    def __init__(self, project, parent=None):
        from PySide6.QtCore import Qt
        from .features import text_fields
        super().__init__(parent)
        self.setWindowTitle('Story Corrections'); self.resize(1000, 600)
        self.fields = {key: value for key, value in text_fields(project).items() if key not in ('title', 'description')
                       and value}
        self.kept = {key: pair for key, pair in project.corrections.items()
                     if key not in self.fields or self.fields[key] != pair[0]}
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Write a line as it should read. The episode keeps the line as written; players see the '
                                'correction while Story Corrections is on (Options > Reading). Leave it empty for none.'))
        self.table = QTableWidget(len(self.fields), 3)
        self.table.setHorizontalHeaderLabels(['Field', 'As written', 'Corrected'])
        for row, (key, value) in enumerate(self.fields.items()):
            pair = project.corrections.get(key)
            for column, text in enumerate((key, value, pair[1] if pair and pair[0] == value else '')):
                item = QTableWidgetItem(text)
                if column < 2: item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()
        layout.addWidget(self.table)
        if self.kept:
            layout.addWidget(QLabel(f'{len(self.kept)} correction(s) for lines changed or removed since are kept but not '
                                    'exported: ' + ', '.join(sorted(self.kept))[:400]))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        self.corrections = dict(project.corrections)

    def accept(self):
        out = dict(self.kept)
        for row, (key, value) in enumerate(self.fields.items()):
            corrected = self.table.item(row, 2).text()
            if corrected and corrected != value:
                out[key] = [value, corrected]
        self.corrections = out
        super().accept()


class DebugDialog(QDialog):
    def __init__(self, project, parent=None, select=None, start=None):
        from .debugger import DebugSession
        super().__init__(parent)
        self.debug = DebugSession(project, start=start); self.select = select
        self.setWindowTitle('Story debugger'); self.resize(800, 650)
        layout = QVBoxLayout(self); row = QHBoxLayout()
        for label, callback in (('Step node', lambda: self.execute(step=True)), ('Run', self.execute)):
            button = QPushButton(label); button.clicked.connect(callback); row.addWidget(button)
        layout.addLayout(row)
        self.breakpoints = QLineEdit(); self.breakpoints.setPlaceholderText('Breakpoint node IDs, separated by commas')
        self.breakpoints.editingFinished.connect(lambda: setattr(self.debug, 'breakpoints',
            set(value.strip() for value in self.breakpoints.text().split(',') if value.strip())))
        layout.addWidget(self.breakpoints)
        self.output = QTextEdit(); self.output.setReadOnly(True); layout.addWidget(self.output)
        row = QHBoxLayout(); self.answer = QLineEdit(); self.answer.setPlaceholderText('Text, or zero-based choice/word/play index')
        row.addWidget(self.answer)
        button = QPushButton('Submit / continue'); button.clicked.connect(self.submit); row.addWidget(button)
        button = QPushButton('Advance clock 1s'); button.clicked.connect(lambda: self.execute(milliseconds=1000)); row.addWidget(button)
        layout.addLayout(row)
        row = QHBoxLayout(); self.variable = QLineEdit(); self.variable.setPlaceholderText('Numeric variable name')
        self.value = QSpinBox(); self.value.setRange(-32768, 32767)
        row.addWidget(self.variable); row.addWidget(self.value)
        button = QPushButton('Set value'); button.clicked.connect(self.set_variable); row.addWidget(button)
        layout.addLayout(row); self.refresh()

    def refresh(self):
        state = self.debug.state()
        self.output.setPlainText(json.dumps(state, indent=2, ensure_ascii=False))
        if self.select and state['node']: self.select(state['node'])

    def execute(self, checked=False, **kwargs):
        try:
            self.debug.resume(**kwargs); self.refresh()
        except ValueError as error:
            QMessageBox.warning(self, 'Execution stopped', str(error)); self.refresh()

    def submit(self):
        action = self.debug.state()['action']
        value = self.answer.text()
        if action == 'character_picker' and not value.strip():
            value = None  # Confirms the selected look.
        elif action in ('choice', 'word_game', 'football', 'character_picker'):
            try: value = int(value)
            except ValueError:
                QMessageBox.warning(self, 'Choose an answer', 'Enter a zero-based answer index.'); return
        elif action != 'text_input': value = None
        self.execute(answer=value, provide_answer=True)

    def set_variable(self):
        try:
            self.debug.set_variable(self.variable.text(), self.value.value()); self.refresh()
        except ProjectError as error:
            QMessageBox.warning(self, 'Variable', str(error))
