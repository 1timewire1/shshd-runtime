"""shshd-runtime: the add-on window's Help page (ADDON_HELP_PLAN.md stage 6; owner, 2026-12-17): the pages its game's
Help & About shows in the pause menu, written here with the input token, and how each reads with a touch screen, a mouse
or a controller. "Start with the usual pages" adds drafts to edit (addon_help_starter).
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget)

from exp_runtime import addon_help

NOTE = ('<b>Help</b>: the pages its game\'s Help &amp; About shows, before this player\'s own page. Blank lines start '
        'paragraphs; <code>~game~</code> is the game\'s title. Write what the player does in braces so it reads right '
        'on each input: <code>{tap}</code>, <code>{Tap}</code>, <code>{pick}</code>, <code>{pause}</code> (and '
        '<code>{Tap}</code>-style capitals) read "tap", "click" or "press A"; <code>{Touch the screen|Click|Press A}</code> '
        'gives the three forms yourself. A page titled About gets this player\'s notice and versions after it.')
INPUTS = (('Touch screen', addon_help.TOUCH), ('Mouse', addon_help.MOUSE), ('Controller', addon_help.CONTROLLER))


class HelpPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window, self.folder = window, window.folder
        self.at = None                              # the page in the editor, whose text is saved on leaving it
        column = QVBoxLayout(self)
        note = QLabel(NOTE)
        note.setWordWrap(True)
        column.addWidget(note)
        if not (self.folder.icon and (self.folder.title_look or self.folder.manifest.get('title_look'))):
            warning = QLabel('Help shows in an add-on game of its own: give this add-on a picker icon and a Title Screen '
                             'Look (Settings) for players to see these pages.')
            warning.setWordWrap(True)
            column.addWidget(warning)
        row = QHBoxLayout()
        self.list = QListWidget()
        self.list.setMaximumWidth(220)
        row.addWidget(self.list)
        edit = QVBoxLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText('Page title')
        self.title.editingFinished.connect(self.save_title)
        edit.addWidget(self.title)
        self.body = QPlainTextEdit()
        self.body.textChanged.connect(self.preview)
        edit.addWidget(self.body, 2)
        shown = QHBoxLayout()
        shown.addWidget(QLabel('Reads as, with a'))
        self.input = QComboBox()
        for label, kind in INPUTS:
            self.input.addItem(label, kind)
        self.input.currentIndexChanged.connect(self.preview)
        shown.addWidget(self.input)
        shown.addStretch(1)
        edit.addLayout(shown)
        self.shown = QLabel()
        self.shown.setWordWrap(True)
        self.shown.setTextFormat(Qt.TextFormat.PlainText)
        self.shown.setAlignment(Qt.AlignmentFlag.AlignTop)
        edit.addWidget(self.shown, 1)
        row.addLayout(edit, 1)
        column.addLayout(row, 1)
        buttons = QHBoxLayout()
        for label, callback in (('New page', self.new_page), ('Remove', self.remove), ('Up', lambda: self.move(-1)),
                                ('Down', lambda: self.move(1)), ('Start with the usual pages', self.starter)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        column.addLayout(buttons)
        self.list.currentRowChanged.connect(self.show)
        self.fill(0)

    # -- the list ------------------------------------------------------------------------------------------------------
    def fill(self, row):
        self.at = None
        self.list.blockSignals(True)
        self.list.clear()
        for page in self.folder.help:
            self.list.addItem(QListWidgetItem(page['title']))
        self.list.blockSignals(False)
        if self.folder.help:
            self.list.setCurrentRow(max(0, min(row, len(self.folder.help) - 1)))
        self.show(self.list.currentRow())

    def index(self):
        row = self.list.currentRow()
        return row if 0 <= row < len(self.folder.help) else None

    def show(self, _row=None):
        self.save_body()
        index = self.at = self.index()
        page = self.folder.help[index] if index is not None else None
        for widget in (self.title, self.body):
            widget.setEnabled(page is not None)
        self.title.setText(page['title'] if page else '')
        self.body.blockSignals(True)
        self.body.setPlainText(page['body'] if page else '')
        self.body.blockSignals(False)
        self.preview()

    def preview(self, _=None):
        text = self.body.toPlainText()
        title = self.folder.about.get('title') or 'This game'
        shown = addon_help.fill(text.replace('~game~', title), self.input.currentData())
        wrong = addon_help.unknown_tokens(text)
        self.shown.setText(shown + (f'\n\n⚠ Not read: {", ".join(dict.fromkeys(wrong))}' if wrong else ''))

    # -- changes -------------------------------------------------------------------------------------------------------
    def save_body(self):
        index = self.at
        if index is not None and index < len(self.folder.help) and self.body.toPlainText() != self.folder.help[index]['body']:
            self.window.guard(self.folder.set_help_page, index, body=self.body.toPlainText())

    def save_title(self):
        index = self.index()
        if index is not None and self.title.text().strip() and self.title.text() != self.folder.help[index]['title']:
            if self.window.guard(self.folder.set_help_page, index, title=self.title.text()) is None:
                self.list.item(index).setText(self.folder.help[index]['title'])

    def new_page(self):
        self.save_body()
        index = self.index()
        at = self.window.guard(self.folder.add_help_page, 'New page', '', None if index is None else index + 1)
        if at is not None:
            self.fill(at)
            self.title.setFocus()
            self.title.selectAll()

    def remove(self):
        index = self.index()
        if index is not None and self.window.guard(self.folder.remove_help_page, index) is None:
            self.fill(index)

    def move(self, step):
        self.save_body()
        index = self.index()
        if index is not None and 0 <= index + step < len(self.folder.help):
            if self.window.guard(self.folder.move_help_page, index, index + step) is None:
                self.fill(index + step)

    def starter(self):
        self.save_body()
        added = self.window.guard(self.folder.starter_help)
        if added:
            self.fill(added[0])

    def hideEvent(self, event):                     # (leaving the page keeps what was typed)
        self.save_body()
        super().hideEvent(event)
