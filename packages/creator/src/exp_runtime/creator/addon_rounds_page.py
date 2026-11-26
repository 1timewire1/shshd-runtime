"""shshd-runtime: the add-on window's Rounds page (CREATOR_ADDON_MAKER_PLAN.md stage 7): the rounds' rules, each scene
with its objects dragged into place over its picture, counted groups and list pictures, and the rounds (each with the key an
episode's hidden-object round names) with what they always list. Try in player plays one.
"""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGraphicsItem, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget)

PICTURE_FILTER = 'Pictures (*.png *.jpg *.jpeg)'
OBJECT_FILTER = 'Transparent pictures (*.png)'


class ObjectItem(QGraphicsPixmapItem):
    """An object's picture over its scene, dragged into place."""

    def __init__(self, pixmap, index, moved):
        super().__init__(pixmap)
        self.index, self.moved = index, moved
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.moved(self.index, self.pos())

    def paint(self, painter, option, widget=None):
        super().paint(painter, option, widget)
        if self.isSelected():
            painter.setPen(QPen(QColor('#ffd34d'), 3))
            painter.drawRect(self.boundingRect())


class RoundsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window, self.folder = window, window.folder
        self.scene_name = next(iter(self.folder.rounds.get('scenes', {})), None) if self.folder.rounds else None
        column = QVBoxLayout(self)
        if not self.folder.rounds:
            column.addWidget(QLabel('<b>Hidden-object rounds</b>: a scene is its picture without its objects, and each '
                                    'object a transparent picture placed on it. A round plays a scene; an episode\'s '
                                    'Hidden-object round node names its key.<br>The rounds play on the Secret in the '
                                    'Shadows add-on\'s round screen (players need it), or on the add-on\'s own HUD files '
                                    '(Other files; docs/ADDONS.md "Rounds").'))
            start = QPushButton('Start rounds')
            start.clicked.connect(lambda: window.guard(self.folder.start_rounds) is None and window.show_page())
            column.addWidget(start)
            column.addStretch(1)
            return
        column.addLayout(self.rules_form())
        scenes = QHBoxLayout()
        self.scenes = QComboBox()
        self.scenes.addItems(list(self.folder.rounds['scenes']))
        if self.scene_name:
            self.scenes.setCurrentText(self.scene_name)
        self.scenes.currentTextChanged.connect(self.choose_scene)
        scenes.addWidget(QLabel('Scene'))
        scenes.addWidget(self.scenes, 1)
        for text, callback in (('New scene…', self.new_scene), ('Rename…', self.rename_scene),
                               ('Remove scene', self.remove_scene)):
            button = QPushButton(text)
            button.clicked.connect(callback)
            scenes.addWidget(button)
        column.addLayout(scenes)
        self.view = QGraphicsView()
        self.view.setMinimumHeight(360)
        self.view.setDragMode(QGraphicsView.DragMode.NoDrag)
        column.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.objects = QListWidget()
        self.objects.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.objects.itemSelectionChanged.connect(self.select_items)
        row.addWidget(self.objects, 1)
        buttons = QVBoxLayout()
        for text, callback in (('Add objects…', self.add_objects), ('Rename…', self.rename_object),
                               ('Remove', self.remove_object), ('Count together…', self.group),
                               ('Ungroup', self.ungroup), ('List picture…', self.list_picture)):
            button = QPushButton(text)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        sizes = QFormLayout()
        self.list_size, self.to_find = QSpinBox(), QSpinBox()
        for spin, key, high in ((self.list_size, 'list_size', 9), (self.to_find, 'to_find', 18)):
            spin.setRange(0, high)
            spin.setSpecialValueText('rules\'')
            spin.editingFinished.connect(lambda spin=spin, key=key: self.scene_name and window.guard(
                self.folder.set_scene, self.scene_name, **{key: spin.value() or None}))
        sizes.addRow('Listed at once', self.list_size)
        sizes.addRow('Finds', self.to_find)
        buttons.addLayout(sizes)
        buttons.addStretch(1)
        row.addLayout(buttons)
        column.addLayout(row)
        column.addWidget(QLabel('<b>Rounds</b> (an episode\'s Hidden-object round names a round\'s key)'))
        rounds = QHBoxLayout()
        self.rounds = QListWidget()
        self.rounds.currentRowChanged.connect(self.show_round)
        rounds.addWidget(self.rounds, 1)
        right = QVBoxLayout()
        for text, callback in (('New round', self.new_round), ('Remove round', self.remove_round),
                               ('Try in player…', self.try_round)):
            button = QPushButton(text)
            button.clicked.connect(callback)
            right.addWidget(button)
        self.round_title = QLabel()
        right.addWidget(self.round_title)
        self.spotlight = QCheckBox('Spotlight (the scene dark but for a light)')
        self.spotlight.toggled.connect(lambda on: self.rounds.currentRow() >= 0 and window.guard(
            self.folder.set_round, self.rounds.currentRow(), spotlight=on))
        right.addWidget(self.spotlight)
        right.addWidget(QLabel('Always listed (tick objects):'))
        self.always = QListWidget()
        self.always.itemChanged.connect(self.always_changed)
        right.addWidget(self.always, 1)
        rounds.addLayout(right, 1)
        column.addLayout(rounds)
        self.choose_scene(self.scene_name or '')
        self.fill_rounds()

    # -- rules -----------------------------------------------------------------------------------------------------------
    def rules_form(self):
        rules, record = self.folder.rounds['rules'], self.folder.rounds
        row = QHBoxLayout()
        set_rules = lambda **kw: self.window.guard(self.folder.set_rules, **kw)
        for key, label, low, high in (('list_size', 'Listed', 1, 9), ('to_find', 'Finds', 1, 18)):
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setValue(int(rules.get(key, 6)))
            spin.editingFinished.connect(lambda spin=spin, key=key: set_rules(**{key: spin.value()}))
            row.addWidget(QLabel(label))
            row.addWidget(spin)
        scoring = QCheckBox('Score')
        scoring.setChecked(bool(rules.get('scoring', True)))
        scoring.toggled.connect(lambda on: set_rules(scoring=on))
        row.addWidget(scoring)
        power = QComboBox()
        power.addItem('Secret in the Shadows\' power-ups', 'sequel')
        power.addItem('One Hint, refilling', 'hint')
        power.setCurrentIndex(max(0, power.findData(rules.get('powerups', 'sequel'))))
        power.currentIndexChanged.connect(lambda _: set_rules(powerups=power.currentData()))
        row.addWidget(power)
        refill = QSpinBox()
        refill.setRange(1, 600)
        refill.setSuffix(' s')
        refill.setValue(int(rules.get('hint_refill_s', 45)))
        refill.editingFinished.connect(lambda: set_rules(hint_refill_s=refill.value()))
        row.addWidget(refill)
        spam = QCheckBox('"Not So Fast"')
        spam.setChecked(bool(rules.get('spam', True)))
        spam.toggled.connect(lambda on: set_rules(spam=on))
        row.addWidget(spam)
        base = QSpinBox()
        base.setRange(30800, 32667)
        base.setSingleStep(100)
        base.setValue(int(record.get('key_base', 30800)))
        base.setToolTip('Its rounds\' keys follow this number; another add-on\'s rounds mustn\'t share them.')
        base.editingFinished.connect(lambda: set_rules(key_base=base.value()) is not False and self.fill_rounds())
        row.addWidget(QLabel('Keys from'))
        row.addWidget(base)
        row.addStretch(1)
        return row

    # -- the scene -------------------------------------------------------------------------------------------------------
    def held(self):
        return self.folder.rounds['scenes'].get(self.scene_name) if self.scene_name else None

    def choose_scene(self, name):
        self.scene_name = name or None
        scene = QGraphicsScene()
        self.items = []
        self.objects.blockSignals(True)
        self.objects.clear()
        held = self.held()
        if held is not None:
            base = QPixmap()
            base.loadFromData(self.folder.read(held['base']))
            scene.addPixmap(base)
            groups = {m: g['name'] for g in held['groups'] for m in g['members']}
            for k, obj in enumerate(held['objects']):
                pixmap = QPixmap()
                pixmap.loadFromData(self.folder.read(obj['picture']))
                item = ObjectItem(pixmap, k, self.moved)
                item.setPos(*obj['at'])
                scene.addItem(item)
                self.items.append(item)
                label = obj['name'] + (f'  (counted: {groups[k]})' if k in groups else '') + \
                    ('  [list picture]' if obj.get('list_picture') is not None else '')
                self.objects.addItem(QListWidgetItem(label))
            scene.selectionChanged.connect(self.select_list)
            self.list_size.setValue(held.get('list_size', 0))
            self.to_find.setValue(held.get('to_find', 0))
        self.objects.blockSignals(False)
        self.view.setScene(scene)
        self.graphics = scene
        if held is not None:
            self.view.fitInView(scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, 'graphics', None) is not None and self.held() is not None:
            self.view.fitInView(self.graphics.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def moved(self, index, pos):
        self.window.guard(self.folder.set_object, self.scene_name, index, at=(pos.x(), pos.y()))

    def select_items(self):
        rows = {self.objects.row(item) for item in self.objects.selectedItems()}
        self.graphics.blockSignals(True)
        for k, item in enumerate(self.items):
            item.setSelected(k in rows)
        self.graphics.blockSignals(False)
        self.graphics.update()

    def select_list(self):
        rows = {item.index for item in self.graphics.selectedItems() if isinstance(item, ObjectItem)}
        self.objects.blockSignals(True)
        for k in range(self.objects.count()):
            self.objects.item(k).setSelected(k in rows)
        self.objects.blockSignals(False)

    def selected(self):
        return sorted(self.objects.row(item) for item in self.objects.selectedItems())

    def redraw(self):
        self.choose_scene(self.scene_name or '')
        self.fill_rounds()

    # -- scene buttons ---------------------------------------------------------------------------------------------------
    def new_scene(self, path=None, name=None):
        path = path or QFileDialog.getOpenFileName(self, 'The scene, without its objects', '', PICTURE_FILTER)[0]
        if not path:
            return
        name = name or QInputDialog.getText(self, 'New scene', 'Its name', text=Path(path).stem)[0]
        if not name:
            return
        made = self.window.guard(self.folder.add_scene, name, Path(path).read_bytes(), Path(path).suffix)
        if made is not None:
            self.scenes.blockSignals(True)
            self.scenes.addItem(made)
            self.scenes.setCurrentText(made)
            self.scenes.blockSignals(False)
            self.choose_scene(made)

    def rename_scene(self):
        if not self.scene_name:
            return
        name, ok = QInputDialog.getText(self, 'Rename scene', 'Its name', text=self.scene_name)
        if ok and name and self.window.guard(self.folder.set_scene, self.scene_name, rename=name) is None:
            self.window.show_page()

    def remove_scene(self):
        if self.scene_name and QMessageBox.question(self, 'Remove scene', f'Remove {self.scene_name} and its rounds? Its '
                                                    'pictures stay (Round pictures).') == QMessageBox.StandardButton.Yes:
            self.window.guard(self.folder.remove_scene, self.scene_name)
            self.window.show_page()

    def add_objects(self, paths=None):
        if not self.scene_name:
            return
        paths = paths or QFileDialog.getOpenFileNames(self, 'Its objects (transparent pictures)', '', OBJECT_FILTER)[0]
        for path in map(Path, paths):
            self.window.guard(self.folder.add_object, self.scene_name, path.read_bytes(), path.suffix, path.stem)
        self.redraw()

    def rename_object(self):
        rows = self.selected()
        if len(rows) == 1:
            obj = self.held()['objects'][rows[0]]
            name, ok = QInputDialog.getText(self, 'Rename', 'What the list calls it', text=obj['name'])
            if ok and name:
                self.window.guard(self.folder.set_object, self.scene_name, rows[0], name=name)
                self.redraw()

    def remove_object(self):
        for row in reversed(self.selected()):
            self.window.guard(self.folder.remove_object, self.scene_name, row)
        self.redraw()

    def group(self):
        rows = self.selected()
        if len(rows) < 2:
            QMessageBox.information(self, 'Count together', 'Select two or more objects (Ctrl-click) to count together: '
                                    '"Bird ×3", found in any order.')
            return
        first = self.held()['objects'][rows[0]]['name']
        name, ok = QInputDialog.getText(self, 'Count together', 'What the list calls them', text=first)
        if ok and name:
            self.window.guard(self.folder.group_objects, self.scene_name, name, rows)
            self.redraw()

    def ungroup(self):
        rows = set(self.selected())
        for g, group in reversed(list(enumerate(self.held()['groups']))):
            if rows & set(group['members']):
                self.window.guard(self.folder.ungroup, self.scene_name, g)
        self.redraw()

    def list_picture(self):
        rows = self.selected()
        if len(rows) != 1:
            return
        options = ['(its name)'] + [f'{e.number} · {e.name}' for e in self.folder.of_kind('round')
                                    + self.folder.of_kind('picture')]
        choice, ok = QInputDialog.getItem(self, 'List picture', 'Shown in the list for it (a silhouette)', options, 0, False)
        if ok:
            value = None if choice == options[0] else int(choice.split(' ', 1)[0])
            self.window.guard(self.folder.set_object, self.scene_name, rows[0], list_picture=value)
            self.redraw()

    # -- rounds ----------------------------------------------------------------------------------------------------------
    def fill_rounds(self):
        from .addon_rounds import round_key
        row = self.rounds.currentRow()
        self.rounds.blockSignals(True)
        self.rounds.clear()
        for k, entry in enumerate(self.folder.rounds['rounds']):
            self.rounds.addItem(f'{round_key(self.folder.rounds, k)} · {entry["title"]} ({entry["scene"]})')
        self.rounds.blockSignals(False)
        self.rounds.setCurrentRow(min(max(row, 0), self.rounds.count() - 1))
        self.show_round(self.rounds.currentRow())

    def show_round(self, row):
        from .addon_rounds import round_key
        self.always.blockSignals(True)
        self.always.clear()
        if row < 0 or row >= len(self.folder.rounds['rounds']):
            self.round_title.setText('No round chosen.')
            self.always.blockSignals(False)
            return
        entry = self.folder.rounds['rounds'][row]
        self.round_title.setText(f'Key <b>{round_key(self.folder.rounds, row)}</b>: {entry["title"]}, in {entry["scene"]}')
        self.spotlight.blockSignals(True)
        self.spotlight.setChecked(bool(entry.get('spotlight')))
        self.spotlight.blockSignals(False)
        for k, obj in enumerate(self.folder.rounds['scenes'][entry['scene']]['objects']):
            item = QListWidgetItem(obj['name'])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if k in entry.get('always', []) else Qt.CheckState.Unchecked)
            self.always.addItem(item)
        self.always.blockSignals(False)

    def always_changed(self, _item):
        row = self.rounds.currentRow()
        if row >= 0:
            ticked = [k for k in range(self.always.count())
                      if self.always.item(k).checkState() == Qt.CheckState.Checked]
            self.window.guard(self.folder.set_round, row, always=ticked)

    def new_round(self, title=None):
        if not self.scene_name:
            QMessageBox.information(self, 'New round', 'Make a scene first: a round plays one.')
            return
        title = title or QInputDialog.getText(self, 'New round', 'Its title on the round\'s screen',
                                              text=self.scene_name)[0]
        if title:
            self.window.guard(self.folder.add_round, self.scene_name, title)
            self.fill_rounds()
            self.rounds.setCurrentRow(self.rounds.count() - 1)

    def remove_round(self):
        row = self.rounds.currentRow()
        if row >= 0 and QMessageBox.question(self, 'Remove round', 'Remove this round? Later rounds\' keys move down one.') \
                == QMessageBox.StandardButton.Yes:
            self.window.guard(self.folder.remove_round, row)
            self.fill_rounds()

    def test_episode(self, library, row):
        """A short episode playing round `row` (for Try in player): a line, the round, a line after."""
        from exp_runtime.content import ContentLibrary
        from .addon_rounds import round_key
        from .addons import require_addon
        from .model import Node, Project
        f = self.folder
        project = Project(title=f'{f.about.get("title")}: round test', game=f.game, pack_id=30998, library=str(library))
        with ContentLibrary(Path(library)) as content:
            held = content.addon(f.addon_id)
            require_addon(project, f.addon_id, held[0]['revision'] if held else int(f.about.get('revision', 1)))
        project.nodes = [Node('start', speaker='', text='A round from the add-on.', next='ask'),
                         Node('ask', 'minigames_available', params={'for': 'addon_round', 'result': 'real'}, next='check'),
                         Node('check', 'branch', variable='real', operator='==', value=1, next='round', otherwise='none'),
                         Node('none', speaker='', text="This player can't play the add-on's rounds here (Use Translated "
                              'Mini-Games off, or no round screen).', next='end'),
                         Node('round', 'claire_round', params={'round': round_key(f.rounds, row), 'result': 'score'},
                              next='after'),
                         Node('after', speaker='', text='The round is over.', next='end'),
                         Node('end', 'end')]
        return project

    def try_round(self):
        import sys
        import tempfile
        from PySide6.QtCore import QProcess
        from .compiler import export_project
        row = self.rounds.currentRow()
        if row < 0:
            QMessageBox.information(self, 'Try in player', 'Choose a round first.')
            return
        library = self.window.library or QFileDialog.getExistingDirectory(self, 'The player library to try it in')
        if not library or self.window.guard(self.folder.install, library) is None:
            return
        try:
            path = Path(tempfile.mkdtemp(prefix='exp-round-')) / 'round-test.exp'
            export_project(self.test_episode(library, row), path)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, 'Try in player', str(error))
            return
        process = QProcess(self)
        process.setProgram(sys.executable)
        process.setArguments(([] if getattr(sys, 'frozen', False) else ['-m', 'exp_runtime.creator'])
                             + ['--preview', str(path), '--library', str(library), '--game', self.folder.game])
        process.start()
        self._process = process
