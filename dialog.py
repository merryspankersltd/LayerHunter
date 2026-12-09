from qgis.core import Qgis, QgsApplication, QgsProject, QgsProviderSublayerDetails
from qgis.gui import QgsFileWidget
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from . import scanner as sc

GEOM_CHOICES = [
    ("Toutes", sc.GEOM_ANY),
    ("Point", sc.GEOM_POINT),
    ("Ligne", sc.GEOM_LINE),
    ("Polygone", sc.GEOM_POLYGON),
    ("Sans géométrie (table)", sc.GEOM_NONE),
]
GEOM_LABEL = {k: l for l, k in GEOM_CHOICES}
GEOM_LABEL["unknown"] = "?"


class LayerHunterDialog(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.task = None
        self.setWindowTitle("Layer Hunter")
        self.resize(900, 600)

        # --- critères ---
        self.folder = QgsFileWidget()
        self.folder.setStorageMode(QgsFileWidget.StorageMode.GetDirectory)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("nom de couche ou de fichier (vide = tout)")
        self.regex_cb = QCheckBox("Regex")
        self.file_cb = QCheckBox("Chercher aussi dans le nom du fichier")
        self.file_cb.setChecked(True)
        self.rec_cb = QCheckBox("Récursif")
        self.rec_cb.setChecked(True)
        self.geom_combo = QComboBox()
        for label, key in GEOM_CHOICES:
            self.geom_combo.addItem(label, key)

        self.fmt_list = QListWidget()
        self.fmt_list.setMaximumHeight(110)
        self.fmt_list.setFlow(QListWidget.Flow.LeftToRight)
        self.fmt_list.setWrapping(True)
        for ext, label in sc.FORMATS.items():
            it = QListWidgetItem(f"{ext}")
            it.setToolTip(label)
            it.setData(Qt.ItemDataRole.UserRole, ext)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.fmt_list.addItem(it)

        form = QFormLayout()
        form.addRow("Dossier", self.folder)
        row = QHBoxLayout()
        row.addWidget(self.name_edit, 1)
        row.addWidget(self.regex_cb)
        form.addRow("Nom", row)
        form.addRow("", self.file_cb)
        form.addRow("Géométrie", self.geom_combo)
        form.addRow("Formats", self.fmt_list)
        form.addRow("", self.rec_cb)
        box = QGroupBox("Critères")
        box.setLayout(form)

        # --- résultats ---
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Couche", "Géométrie", "Format", "Fichier"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSortingEnabled(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setColumnWidth(0, 220)
        self.tree.itemDoubleClicked.connect(lambda *_: self.add_selected())

        self.status = QLabel("")
        self.search_btn = QPushButton("Rechercher")
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.add_btn = QPushButton("Ajouter au projet")
        self.search_btn.clicked.connect(self.start)
        self.stop_btn.clicked.connect(self.stop)
        self.add_btn.clicked.connect(self.add_selected)

        btns = QHBoxLayout()
        btns.addWidget(self.status, 1)
        btns.addWidget(self.search_btn)
        btns.addWidget(self.stop_btn)
        btns.addWidget(self.add_btn)

        lay = QVBoxLayout(self)
        lay.addWidget(box)
        lay.addWidget(self.tree, 1)
        lay.addLayout(btns)

    # -- recherche ----------------------------------------------------
    def start(self):
        root = self.folder.filePath()
        if not root:
            self.status.setText("Choisissez un dossier.")
            return
        exts = [self.fmt_list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.fmt_list.count())
                if self.fmt_list.item(i).checkState() == Qt.CheckState.Checked]
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        self.task = sc.ScanTask(
            root, exts, self.name_edit.text().strip(),
            self.geom_combo.currentData(),
            recursive=self.rec_cb.isChecked(),
            use_regex=self.regex_cb.isChecked(),
            match_file_name=self.file_cb.isChecked(),
        )
        self.task.found.connect(self.on_found)
        self.task.scanFinished.connect(self.on_done)
        self.task.progressChanged.connect(
            lambda p: self.status.setText(f"Scan… {p:.0f} %"))
        self.search_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        QgsApplication.taskManager().addTask(self.task)

    def stop(self):
        if self.task:
            self.task.cancel()

    def on_found(self, sub, path, fmt, gk):
        item = QTreeWidgetItem([sub.name(), GEOM_LABEL.get(gk, gk), fmt, path])
        item.setData(0, Qt.ItemDataRole.UserRole, sub)
        item.setToolTip(3, sub.uri())
        self.tree.addTopLevelItem(item)

    def on_done(self, n_files, n_layers, cancelled):
        self.search_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.tree.setSortingEnabled(True)
        suffix = " (interrompu)" if cancelled else ""
        self.status.setText(f"{n_layers} couche(s) dans {n_files} fichier(s){suffix}")

    # -- ajout --------------------------------------------------------
    def add_selected(self):
        opts = QgsProviderSublayerDetails.LayerOptions(
            QgsProject.instance().transformContext())
        added = 0
        for item in self.tree.selectedItems():
            sub = item.data(0, Qt.ItemDataRole.UserRole)
            layer = sub.toLayer(opts)
            if layer and layer.isValid():
                QgsProject.instance().addMapLayer(layer)
                added += 1
        self.iface.messageBar().pushMessage(
            "Layer Hunter", f"{added} couche(s) ajoutée(s)", Qgis.MessageLevel.Info, 4)
