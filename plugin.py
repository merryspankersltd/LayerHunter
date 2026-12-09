from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsApplication


class LayerHunterPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dlg = None

    def initGui(self):
        icon = QgsApplication.getThemeIcon("/mActionFileOpen.svg")
        self.action = QAction(icon, "Layer Hunter", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&Layer Hunter", self.action)

    def unload(self):
        self.iface.removeToolBarIcon(self.action)
        self.iface.removePluginMenu("&Layer Hunter", self.action)
        if self.dlg:
            self.dlg.stop()
            self.dlg.deleteLater()

    def run(self):
        from .dialog import LayerHunterDialog
        if self.dlg is None:
            self.dlg = LayerHunterDialog(self.iface, self.iface.mainWindow())
        self.dlg.show()
        self.dlg.raise_()
