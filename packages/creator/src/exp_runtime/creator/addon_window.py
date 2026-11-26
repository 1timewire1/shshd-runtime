"""shshd-runtime: the Creator's add-on window (CREATOR_ADDON_MAKER_PLAN.md stage 2): an add-on folder (addon_folder.py)
made or opened from the toolbar, its files by kind with a preview, what the add-on declares, and Check, Pack and Install.

Everything is written to the folder as it changes (there's no Save): the folder is the project.
"""
from pathlib import Path
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox, QSplitter, QVBoxLayout, QWidget)

from .addon_folder import FACES, KINDS, LOOK_BASE, AddonFolder, AddonFolderError

PAGES = (('backdrop', 'Backdrops'), ('portrait', 'Portraits'), ('looks', 'Looks'), ('music', 'Music'),
         ('sound', 'Sounds'), ('picture', 'Pictures'), ('font', 'Fonts'), ('file', 'Other files'),
         ('settings', 'Settings'))
FILTERS = {'backdrop': 'Pictures (*.png *.jpg *.jpeg)', 'portrait': 'Pictures (*.png *.jpg *.jpeg)',
           'picture': 'Pictures (*.png *.jpg *.jpeg)', 'music': 'Sound (*.mp3 *.wav *.ogg)',
           'sound': 'Sound (*.mp3 *.wav *.ogg)', 'font': 'Fonts and licences (*.ttf *.otf *.txt)', 'file': 'Any file (*)'}
GAME_NAMES = {'cod': 'Cause of Death', 'shs': 'Surviving High School'}
PREVIEW = (420, 360)


class NewAddonDialog(QDialog):
    """A new add-on's folder, id, title and game."""

    def __init__(self, game='cod', parent=None):
        super().__init__(parent)
        self.setWindowTitle('New add-on')
        form = QFormLayout(self)
        self.title = QLineEdit()
        self.title.setPlaceholderText('What players see: "Mystery Manor"')
        self.addon_id = QLineEdit()
        self.addon_id.setPlaceholderText('2-24 lower case letters, digits and _: "manor"')
        self.title.textEdited.connect(self.suggest_id)
        self.game = QComboBox()
        for key, name in GAME_NAMES.items():
            self.game.addItem(name, key)
        self.game.setCurrentIndex(max(0, self.game.findData(game)))
        where = QHBoxLayout()
        self.where = QLineEdit()
        self.where.setPlaceholderText('A new or empty folder')
        browse = QPushButton('Choose…')
        browse.clicked.connect(self.choose)
        where.addWidget(self.where, 1)
        where.addWidget(browse)
        form.addRow('Title', self.title)
        form.addRow('Id', self.addon_id)
        form.addRow('Game', self.game)
        form.addRow('Folder', where)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Make add-on')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def suggest_id(self, title):
        import re
        if not self.addon_id.isModified():
            self.addon_id.setText(re.sub(r'[^a-z0-9_]+', '', title.lower().replace(' ', '_'))[:24])

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, 'Where the add-on goes')
        if path:
            self.where.setText(str(Path(path) / (self.addon_id.text() or 'addon')))

    def values(self):
        return dict(path=self.where.text().strip(), addon_id=self.addon_id.text().strip(), title=self.title.text().strip(),
                    game=self.game.currentData())


class SlicePreview(QLabel):
    """A picture, with its 4:3 slice drawn over it (the rest shaded) when it has one."""

    def __init__(self):
        super().__init__('Choose a file to see it.')
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(*PREVIEW)
        self.setWordWrap(True)
        self.pixmap_, self.slice_x = None, None

    def show_picture(self, data, slice_x=None):
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            self.pixmap_ = None
            self.setText('This picture could not be read.')
            return
        self.pixmap_, self.slice_x = pixmap, slice_x
        self.redraw()

    def redraw(self):
        if self.pixmap_ is None:
            return
        shown = self.pixmap_.scaled(*PREVIEW, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        if self.slice_x is not None:
            k = shown.width() / self.pixmap_.width()
            width = shown.height() * 4 / 3
            left = self.slice_x * k - width / 2
            painter = QPainter(shown)
            painter.fillRect(0, 0, max(0, round(left)), shown.height(), QColor(0, 0, 0, 140))
            painter.fillRect(round(left + width), 0, shown.width(), shown.height(), QColor(0, 0, 0, 140))
            painter.setPen(QPen(QColor('#ffd34d'), 2))
            painter.drawRect(round(left), 1, round(width), shown.height() - 2)
            painter.end()
        self.setPixmap(shown)

    def show_text(self, text):
        self.pixmap_ = None
        self.clear()
        self.setText(text)


class AddonWindow(QMainWindow):
    """One add-on folder."""

    def __init__(self, folder, library='', parent=None):
        super().__init__(parent)
        self.folder, self.library = folder, library
        self.resize(1080, 720)
        self.check_timer = QTimer(self)
        self.check_timer.setSingleShot(True)
        self.check_timer.timeout.connect(self.check)
        root = QWidget()
        column = QVBoxLayout(root)
        # who it is
        identity = QHBoxLayout()
        self.title_edit = QLineEdit(folder.about.get('title', ''))
        self.title_edit.editingFinished.connect(lambda: self.guard(folder.set_identity, title=self.title_edit.text()))
        self.revision = QSpinBox()
        self.revision.setRange(1, 65535)
        self.revision.setValue(int(folder.about.get('revision', 1)))
        self.revision.valueChanged.connect(lambda value: self.guard(folder.set_identity, revision=value))
        self.revision.setToolTip('Raise it for each release: a player keeps the highest revision it has.')
        identity.addWidget(QLabel('Title'))
        identity.addWidget(self.title_edit, 1)
        identity.addWidget(QLabel(f'Id: <b>{folder.addon_id}</b> · {GAME_NAMES.get(folder.game, folder.game)}'))
        identity.addWidget(QLabel('Revision'))
        identity.addWidget(self.revision)
        column.addLayout(identity)
        split = QSplitter()
        self.pages = QListWidget()
        for key, name in PAGES:
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.pages.addItem(item)
        self.pages.setMaximumWidth(170)
        split.addWidget(self.pages)
        middle = QWidget()
        middle_column = QVBoxLayout(middle)
        middle_column.setContentsMargins(0, 0, 0, 0)
        self.items = QListWidget()
        middle_column.addWidget(self.items, 1)
        buttons = QHBoxLayout()
        self.add_button = QPushButton('Add…')
        self.add_button.clicked.connect(self.add_files)
        self.remove_button = QPushButton('Remove')
        self.remove_button.clicked.connect(self.remove_item)
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        middle_column.addLayout(buttons)
        split.addWidget(middle)
        self.detail_area = QScrollArea()
        self.detail_area.setWidgetResizable(True)
        split.addWidget(self.detail_area)
        split.setSizes([150, 330, 600])
        column.addWidget(split, 1)
        # what's wrong, and what to do with it
        self.problems = QListWidget()
        self.problems.setMaximumHeight(80)
        self.problems.hide()                    # (shown when there's something to fix)
        column.addWidget(self.problems)
        actions = QHBoxLayout()
        self.status = QLabel()
        actions.addWidget(self.status, 1)
        for label, callback in (('Open folder', self.open_folder), ('Pack add-on…', self.pack),
                                ('Install in library…', self.install)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            actions.addWidget(button)
        column.addLayout(actions)
        self.setCentralWidget(root)
        self.pages.currentRowChanged.connect(self.show_page)
        self.items.currentRowChanged.connect(self.show_item)
        self.pages.setCurrentRow(0)
        self.refresh_title()
        self.check()

    # -- helpers -------------------------------------------------------------------------------------------------------
    def guard(self, action, *args, **kwargs):
        """Run a folder change; say what's wrong instead of raising; check again soon."""
        try:
            result = action(*args, **kwargs)
        except (AddonFolderError, ValueError, OSError) as error:
            QMessageBox.warning(self, 'Add-on', str(error))
            return None
        self.refresh_title()
        self.check_timer.start(300)
        return result

    def refresh_title(self):
        self.setWindowTitle(f'Add-on: {self.folder.about.get("title", "")} — {self.folder.path}')

    def page(self):
        item = self.pages.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else 'backdrop'

    def current_number(self):
        item = self.items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def label(self, number):
        entry = self.folder.entries.get(number)
        return f'{number} · {entry.name}' if entry else str(number)

    def numbers(self, *kinds):
        return [entry.number for kind in kinds for entry in self.folder.of_kind(kind)]

    def combo(self, numbers, current, on_change, none='None'):
        box = QComboBox()
        box.addItem(none, None)
        for number in numbers:
            box.addItem(self.label(number), number)
        box.setCurrentIndex(max(0, box.findData(current)))
        box.currentIndexChanged.connect(lambda _: on_change(box.currentData()))
        return box

    def set_detail(self, widget):
        old = self.detail_area.takeWidget()
        if old is not None:
            old.deleteLater()
        self.detail_area.setWidget(widget)

    # -- pages -----------------------------------------------------------------------------------------------------------
    def show_page(self, _row=None):
        page = self.page()
        self.items.blockSignals(True)
        self.items.clear()
        if page == 'looks':
            for n, look in enumerate(self.folder.looks):
                item = QListWidgetItem(f'{LOOK_BASE + 5 * n} · {look["name"]}')
                item.setData(Qt.ItemDataRole.UserRole, n)
                self.items.addItem(item)
        elif page != 'settings':
            for entry in self.folder.of_kind(page):
                item = QListWidgetItem(self.label(entry.number))
                item.setData(Qt.ItemDataRole.UserRole, entry.number)
                self.items.addItem(item)
        self.items.blockSignals(False)
        self.items.setEnabled(page != 'settings')
        self.add_button.setEnabled(page != 'settings')
        self.remove_button.setEnabled(page != 'settings')
        self.add_button.setText('New look…' if page == 'looks' else 'Add…')
        if page == 'settings':
            self.set_detail(self.settings_page())
        elif self.items.count():
            self.items.setCurrentRow(0)
        else:
            self.set_detail(QLabel(self.empty_text(page)))

    def empty_text(self, page):
        if page == 'looks':
            return ('A look is a character\'s five faces (Normal, Angry, Happy, Sad, Surprised) from the Portraits; an episode\n'
                    "sets a character's portrait to the look's number. Add portraits first, then New look….")
        if page == 'file':
            return ('Files kept as they are, with a number of your choosing: a skin, a set of rounds, a spec made elsewhere\n'
                    '(docs/ADDONS.md "Writing your own").')
        return f'No {dict(PAGES)[page].lower()} yet: Add… puts files in.'

    def reselect(self, number):
        self.show_page()
        for row in range(self.items.count()):
            if self.items.item(row).data(Qt.ItemDataRole.UserRole) == number:
                self.items.setCurrentRow(row)
                return

    # -- a file --------------------------------------------------------------------------------------------------------
    def show_item(self, _row=None):
        number = self.current_number()
        if number is None:
            return
        if self.page() == 'looks':
            self.set_detail(self.look_page(number))
            return
        entry = self.folder.entries.get(number)
        if entry is None:
            return
        widget = QWidget()
        form = QVBoxLayout(widget)
        preview = SlicePreview()
        data = self.folder.read(number)
        suffix = Path(entry.file).suffix.lower()
        if suffix in ('.png', '.jpg', '.jpeg'):
            preview.show_picture(data, self.folder.slices.get(number))
        elif suffix in ('.mp3', '.wav', '.ogg'):
            preview.show_text(f'A sound, {len(data) // 1024} KB ({suffix[1:].upper()}).')
        else:
            preview.show_text(f'{entry.file}: {len(data) // 1024} KB, kept as it is.')
        form.addWidget(preview)
        row = QHBoxLayout()
        name = QLineEdit(entry.name)
        name.editingFinished.connect(lambda: name.text() != entry.name and self.guard(self.folder.rename, number, name.text())
                                     and self.reselect(number))
        row.addWidget(QLabel(f'{number}'))
        row.addWidget(name, 1)
        replace = QPushButton('Replace…')
        replace.clicked.connect(lambda: self.replace_file(number))
        row.addWidget(replace)
        form.addLayout(row)
        uses = self.uses(number)
        if uses:
            form.addWidget(QLabel('Used as: ' + ', '.join(uses)))
        if entry.kind == 'backdrop':
            form.addWidget(self.backdrop_controls(number, preview))
        if entry.kind == 'portrait':
            mirror = QPushButton('Mirror (face the other way)')
            mirror.clicked.connect(lambda: self.guard(self.folder.mirror, number) is None and self.show_item())
            form.addWidget(QLabel('Portraits face left, toward the line they speak; the player mirrors them on the right.'))
            form.addWidget(mirror)
        form.addStretch(1)
        self.set_detail(widget)

    def uses(self, number):
        """What the add-on declares a file as."""
        m, out = self.folder.full_manifest(), []
        if m.get('frame_backdrop') == number:
            out.append('the frame backdrop')
        if (m.get('side_backdrop') or {}).get('resource') == number:
            out.append('a Backdrop choice')
        if (m.get('title_music') or {}).get('resource') == number:
            out.append('Title Screen Music')
        if number in (self.folder.title_look.get('background'), self.folder.title_look.get('logo')):
            out.append('the Title Screen Look')
        loops = (m.get('ambience') or {}).get('loops') or {}
        if any(loop[0] == number for loop in loops.values()):
            out.append('an ambience loop')
        if any(number in look['faces'] for look in self.folder.looks):
            out.append('a look\'s face')
        return out

    def backdrop_controls(self, number, preview):
        box = QWidget()
        form = QFormLayout(box)
        size = self.folder.picture_size(number) or (1024, 768)
        sliced = QCheckBox('Show a 4:3 part of it in the 4:3 Scenes frame')
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, size[0])
        current = self.folder.slices.get(number)
        sliced.setChecked(current is not None)
        slider.setValue(current if current is not None else size[0] // 2)
        slider.setEnabled(current is not None)
        slider.setToolTip('Where the 4:3 part is centred, in the picture\'s pixels.')

        def changed():
            slider.setEnabled(sliced.isChecked())
            value = slider.value() if sliced.isChecked() else None
            preview.slice_x = value
            preview.redraw()
            self.guard(self.folder.set_slice, number, value)
        sliced.toggled.connect(lambda _: changed())
        slider.sliderReleased.connect(changed)
        slider.valueChanged.connect(lambda value: (setattr(preview, 'slice_x', value), preview.redraw())
                                    if sliced.isChecked() else None)
        form.addRow(sliced)
        form.addRow('Slice centre', slider)
        loop = ((self.folder.manifest.get('ambience') or {}).get('loops') or {}).get(str(number))
        share = QDoubleSpinBox()
        share.setRange(0.05, 1.0)
        share.setSingleStep(0.05)
        share.setValue(loop[1] if loop else 0.5)
        share.setToolTip("The loop's share of the Sound volume.")
        sound = self.combo(self.numbers('sound'), loop[0] if loop else None,
                           lambda value: self.guard(self.folder.set_ambience, number, value, share.value()))
        share.valueChanged.connect(lambda value: sound.currentData() is not None
                                   and self.guard(self.folder.set_ambience, number, sound.currentData(), value))
        form.addRow('Ambience loop', sound)
        form.addRow('Its volume', share)
        return box

    # -- adding, replacing, removing ------------------------------------------------------------------------------------
    def add_files(self):
        page = self.page()
        if page == 'looks':
            self.new_look()
            return
        paths, _ = QFileDialog.getOpenFileNames(self, f'Add {dict(PAGES)[page].lower()}', '', FILTERS[page])
        self.add_paths(page, paths)

    def add_paths(self, page, paths):
        """Put files in (the dialog's, or a test's)."""
        last = None
        for path in map(Path, paths):
            number = None
            if page == 'file':
                number, ok = QInputDialog.getInt(self, 'Its number', f'The resource number for {path.name}',
                                                 29000, 10, 65535)
                if not ok:
                    continue
            name = re.sub(r'^\d+[ ._-]+', '', path.stem) or path.stem       # (a packer folder's "26000 Beach": Beach)
            last = self.guard(self.folder.add, page, path.read_bytes(), path.suffix, name, number=number)
        if last is not None:
            self.reselect(last)

    def replace_file(self, number):
        entry = self.folder.entry(number)
        path, _ = QFileDialog.getOpenFileName(self, f'Replace {entry.name}', '', FILTERS.get(entry.kind, 'Any file (*)'))
        if path:
            self.guard(self.folder.replace, number, Path(path).read_bytes(), Path(path).suffix)
            self.reselect(number)

    def remove_item(self):
        number = self.current_number()
        if number is None:
            return
        if self.page() == 'looks':
            name = self.folder.looks[number]['name']
            if QMessageBox.question(self, 'Remove look', f'Remove the look {name}? Later looks\' numbers move down one.') \
                    == QMessageBox.StandardButton.Yes:
                self.guard(self.folder.remove_look, number)
                self.show_page()
            return
        entry = self.folder.entry(number)
        uses = self.uses(number)
        warning = f'\n\nIt is used as {", ".join(uses)}; that goes too.' if uses else ''
        if QMessageBox.question(self, 'Remove file', f'Remove {entry.file} from the add-on folder?{warning}') \
                == QMessageBox.StandardButton.Yes:
            self.guard(self.folder.remove, number)
            self.show_page()

    # -- looks (stage 3) -------------------------------------------------------------------------------------------------
    def new_look(self):
        portraits = self.numbers('portrait')
        if not portraits:
            QMessageBox.information(self, 'New look', 'Add the portraits first: a look is five of them.')
            return
        name, ok = QInputDialog.getText(self, 'New look', 'Whose look is it? ("Alex", "Sam in a suit")')
        if ok and name.strip():
            if self.guard(self.folder.add_look, name, [portraits[0]] * 5) is not None:
                self.reselect(len(self.folder.looks) - 1)

    def look_page(self, index):
        look = self.folder.looks[index]
        widget = QWidget()
        column = QVBoxLayout(widget)
        column.addWidget(QLabel(f'<b>{look["name"]}</b> · look {LOOK_BASE + 5 * index}: set a character\'s portrait '
                                'to this number in an episode using the add-on.'))
        name = QLineEdit(look['name'])
        name.editingFinished.connect(lambda: self.guard(self.folder.set_look, index, name=name.text()))
        column.addWidget(name)
        faces = QHBoxLayout()
        portraits = self.numbers('portrait')
        for slot, face in enumerate(FACES):
            cell = QVBoxLayout()
            picture = QLabel()
            picture.setFixedSize(120, 120)
            picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number = look['faces'][slot]
            if number is not None and number in self.folder.entries:
                pixmap = QPixmap()
                if pixmap.loadFromData(self.folder.read(number)):
                    picture.setPixmap(pixmap.scaled(120, 120, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation))
            cell.addWidget(picture)
            cell.addWidget(QLabel(face))

            def chosen(value, slot=slot):
                new = list(self.folder.looks[index]['faces'])
                new[slot] = value
                if value is not None and all(type(v) is int for v in new):
                    self.guard(self.folder.set_look, index, faces=new)
                    self.show_item()
            choice = self.combo(portraits, number, chosen, none='(none)')
            choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            choice.setMinimumContentsLength(10)
            choice.setMaximumWidth(150)
            cell.addWidget(choice)
            faces.addLayout(cell)
        column.addLayout(faces)
        column.addWidget(QLabel('Faces may repeat: a character with one picture uses it five times.'))
        column.addStretch(1)
        return widget

    # -- settings ------------------------------------------------------------------------------------------------------
    def settings_page(self):
        f, m = self.folder, self.folder.manifest
        widget = QWidget()
        form = QFormLayout(widget)
        form.addRow(QLabel('<b>What the add-on brings.</b> Its episodes (and Creator episodes taking it as their primary) '
                           'get these settings.'))
        pack = QSpinBox()
        pack.setRange(1, 65535)
        pack.setValue(int(m.get('pack', 0) or 1))
        pack.setToolTip('The number its settings are kept under. Episodes made from a script (as User Test\'s) use it as '
                        'their own pack.')
        pack.valueChanged.connect(lambda value: self.guard(f.set_identity, pack=value))
        form.addRow('Pack', pack)
        primary = QCheckBox('Creator episodes can take it as their primary add-on')
        primary.setChecked(bool(m.get('primary')))
        primary.toggled.connect(lambda on: self.guard(f.set_flag, 'primary', on))
        form.addRow(primary)
        tag = m.get('tag') or {}
        tagged = QCheckBox('Tag its episodes\' titles')
        tagged.setChecked(bool(tag))
        code = QLineEdit(tag.get('code', f.addon_id.upper()[:8]))
        code.setToolTip('2-8 capitals and digits: " (UST)" after a title.')
        badge = QLineEdit(tag.get('badge', code.text()[:4]))
        category = QLineEdit(tag.get('category', f.about.get('title', '')))
        colour = QPushButton()
        current = list(tag.get('colour', (52, 120, 40)))
        colour.setStyleSheet(f'background: rgb({current[0]}, {current[1]}, {current[2]})')

        def apply_tag():
            if tagged.isChecked():
                self.guard(f.set_tag, code.text().strip(), badge=badge.text().strip(), colour=current,
                           category=category.text().strip())
            else:
                self.guard(f.set_tag, None)

        def pick_colour():
            chosen = QColorDialog.getColor(QColor(*current), self, 'Badge colour')
            if chosen.isValid():
                current[:] = [chosen.red(), chosen.green(), chosen.blue()]
                colour.setStyleSheet(f'background: rgb({current[0]}, {current[1]}, {current[2]})')
                apply_tag()
        tagged.toggled.connect(lambda _: apply_tag())
        for edit in (code, badge, category):
            edit.editingFinished.connect(apply_tag)
        colour.clicked.connect(pick_colour)
        form.addRow(tagged)
        form.addRow('Tag', code)
        form.addRow('Badge', badge)
        form.addRow('Category', category)
        form.addRow('Badge colour', colour)
        pictures = self.numbers('backdrop', 'picture')
        form.addRow(QLabel('<b>Behind and beside the frame</b>'))
        form.addRow('Frame backdrop', self.combo(pictures, m.get('frame_backdrop'),
                                                 lambda value: self.guard(f.set_frame_backdrop, value)))
        form.addRow('Backdrop choice', self.combo(pictures, (m.get('side_backdrop') or {}).get('resource'),
                                                  lambda value: self.guard(f.set_side_backdrop, value)))
        form.addRow(QLabel('<b>The title screen</b>'))
        form.addRow('Title Screen Music', self.combo(self.numbers('music'), (m.get('title_music') or {}).get('resource'),
                                                     lambda value: self.guard(f.set_title_music, value)))
        look = dict(f.title_look)
        centre_x, centre_y = QSpinBox(), QSpinBox()
        centre_x.setRange(0, 768)
        centre_y.setRange(0, 1024)
        centre = look.get('centre') or [384, 300]
        centre_x.setValue(centre[0])
        centre_y.setValue(centre[1])
        scale = QDoubleSpinBox()
        scale.setRange(0.1, 4.0)
        scale.setSingleStep(0.05)
        scale.setValue(float(look.get('scale', 1.0)))
        background = self.combo(pictures, look.get('background'), lambda _: apply_look())
        logo = self.combo(pictures, look.get('logo'), lambda _: apply_look(), none='No logo')

        def apply_look():
            self.guard(f.set_title_look, background.currentData(), logo.currentData(),
                       centre=(centre_x.value(), centre_y.value()), scale=scale.value())
        for spin in (centre_x, centre_y, scale):
            spin.editingFinished.connect(apply_look)
        form.addRow('Title background', background)
        form.addRow('Title logo', logo)
        place = QHBoxLayout()
        place.addWidget(centre_x)
        place.addWidget(centre_y)
        place.addWidget(QLabel('in its 768 × 1024 frame, scale'))
        place.addWidget(scale)
        form.addRow('Logo centre', place)
        pixel = QCheckBox('Pixel art (scaled sharp)')
        icon = self.combo(self.numbers('picture', 'portrait'), f.icon.get('picture'),
                          lambda value: self.guard(f.set_icon, value, not pixel.isChecked()))
        pixel.setChecked(f.icon.get('smooth') is False)
        pixel.toggled.connect(lambda on: icon.currentData() is not None and self.guard(f.set_icon, icon.currentData(), not on))
        icon.setToolTip('A square picture for the game chooser.')
        form.addRow('Picker icon', icon)
        form.addRow('', pixel)
        if f.game == 'cod':
            form.addRow(QLabel('<b>Cause of Death presentation</b>'))
            for flag, text in (('narration_portraits', 'Narration shows the speaker\'s portrait'),
                               ('story_photo', 'A story object\'s photo'), ('case_titles', 'Case titles in the preview')):
                box = QCheckBox(text)
                box.setChecked(bool(m.get(flag)))
                box.toggled.connect(lambda on, flag=flag: self.guard(f.set_flag, flag, on))
                form.addRow(box)
        return widget

    # -- check, pack, install --------------------------------------------------------------------------------------------
    def closeEvent(self, event):
        self.check_timer.stop()
        super().closeEvent(event)

    def check(self):
        self.problems.clear()
        try:
            problems = self.folder.check()
        except OSError as error:                # (a file taken out of the folder by hand)
            problems = [f'{error.filename or error}: missing; Open folder, or remove it here']
        for problem in problems:
            self.problems.addItem('⚠ ' + problem)
        self.problems.setVisible(bool(problems))
        files = len(self.folder.entries)
        self.status.setText(f'{files} files · ' + ('ready to pack' if not problems else f'{len(problems)} to fix'))
        return problems

    def open_folder(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder.path)))

    def pack(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Pack add-on', str(self.folder.path.parent / f'{self.folder.addon_id}.exp'),
                                              'Add-on (*.exp)')
        if path:
            if self.guard(self.folder.pack, write_to=path) is not None:
                self.status.setText(f'Packed: {path}')

    def install(self):
        library = self.library or QFileDialog.getExistingDirectory(self, 'The player library to install it in')
        if not library:
            return
        out = self.guard(self.folder.install, library)
        if out is not None:
            self.status.setText(f'Installed in {library} (revision {self.folder.about.get("revision")})')


def open_addon_window(parent, path, library=''):
    """The window on the add-on folder at `path` (its error shown, None, if it isn't one)."""
    try:
        folder = AddonFolder.open(path)
    except AddonFolderError as error:
        QMessageBox.warning(parent, 'Open add-on', str(error))
        return None
    window = AddonWindow(folder, library, parent)
    window.show()
    return window


def new_addon_window(parent, game='cod', library=''):
    dialog = NewAddonDialog(game, parent)
    while dialog.exec() == QDialog.DialogCode.Accepted:
        values = dialog.values()
        try:
            folder = AddonFolder.create(values['path'], values['addon_id'], values['title'], values['game'])
        except (AddonFolderError, OSError) as error:
            QMessageBox.warning(parent, 'New add-on', str(error))
            continue
        window = AddonWindow(folder, library, parent)
        window.show()
        return window
    return None
