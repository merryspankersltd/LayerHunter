"""Tâche d'arrière-plan : parcourt un dossier et résout les sous-couches."""
import os
import re

from qgis.core import (
    Qgis, QgsApplication, QgsProviderRegistry, QgsTask, QgsWkbTypes,
)
from qgis.PyQt.QtCore import pyqtSignal

# extension -> libellé de format (les dossiers *.gdb sont gérés à part)
FORMATS = {
    ".shp": "Shapefile",
    ".gpkg": "GeoPackage",
    ".geojson": "GeoJSON",
    ".json": "GeoJSON/JSON",
    ".geojsonl": "GeoJSONSeq",
    ".fgb": "FlatGeobuf",
    ".parquet": "(Geo)Parquet",
    ".geoparquet": "(Geo)Parquet",
    ".gml": "GML",
    ".kml": "KML",
    ".gpx": "GPX",
    ".gdb": "FileGDB",
    ".xlsx": "Excel",
    ".xls": "Excel",
    ".ods": "ODS",
    ".csv": "CSV",
    ".tab": "MapInfo TAB",
    ".mif": "MapInfo MIF",
    ".dxf": "DXF",
    ".sqlite": "SQLite",
}

# clés de géométrie utilisées par le filtre
GEOM_ANY, GEOM_POINT, GEOM_LINE, GEOM_POLYGON, GEOM_NONE = (
    "any", "point", "line", "polygon", "none")


def geom_key(wkb_type):
    gt = QgsWkbTypes.geometryType(wkb_type)
    if gt == Qgis.GeometryType.Point:
        return GEOM_POINT
    if gt == Qgis.GeometryType.Line:
        return GEOM_LINE
    if gt == Qgis.GeometryType.Polygon:
        return GEOM_POLYGON
    if gt == Qgis.GeometryType.Null:
        return GEOM_NONE
    return "unknown"


class ScanTask(QgsTask):
    # (détails sous-couche, chemin fichier, libellé format, clé géométrie)
    found = pyqtSignal(object, str, str, str)
    scanFinished = pyqtSignal(int, int, bool)  # fichiers, couches, annulé

    def __init__(self, root, extensions, name_pattern, geom_filter,
                 recursive=True, use_regex=False, match_file_name=True):
        super().__init__("Layer Hunter : scan", QgsTask.Flag.CanCancel)
        self.root = root
        self.extensions = {e.lower() for e in extensions}
        self.geom_filter = geom_filter
        self.recursive = recursive
        self.match_file_name = match_file_name
        self.name_rx = None
        if name_pattern:
            pat = name_pattern if use_regex else re.escape(name_pattern)
            self.name_rx = re.compile(pat, re.IGNORECASE)
        self.n_files = 0
        self.n_layers = 0

    # -- parcours -----------------------------------------------------
    def _collect(self):
        files = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            if self.isCanceled():
                return files
            # une FileGDB est un dossier : on la traite comme une source
            for d in list(dirnames):
                if d.lower().endswith(".gdb"):
                    dirnames.remove(d)
                    if ".gdb" in self.extensions:
                        files.append(os.path.join(dirpath, d))
            for f in filenames:
                if os.path.splitext(f)[1].lower() in self.extensions:
                    files.append(os.path.join(dirpath, f))
            if not self.recursive:
                break
        return files

    def _name_ok(self, layer_name, path):
        if self.name_rx is None:
            return True
        if self.name_rx.search(layer_name):
            return True
        return bool(self.match_file_name
                    and self.name_rx.search(os.path.basename(path)))

    # -- exécution (thread secondaire) -------------------------------
    def run(self):
        files = self._collect()
        flags = Qgis.SublayerQueryFlags()
        if self.geom_filter != GEOM_ANY:
            flags |= Qgis.SublayerQueryFlag.ResolveGeometryType
        reg = QgsProviderRegistry.instance()
        total = max(len(files), 1)

        for i, path in enumerate(files):
            if self.isCanceled():
                return False
            self.setProgress(100.0 * i / total)
            self.n_files += 1
            fmt = FORMATS.get(os.path.splitext(path)[1].lower(), "?")
            try:
                subs = reg.querySublayers(path, flags)
            except Exception:  # fichier illisible : on passe
                continue
            for sub in subs:
                if sub.type() != Qgis.LayerType.Vector:
                    continue  # (rasters ignorés dans ce premier jet)
                gk = geom_key(sub.wkbType())
                if self.geom_filter != GEOM_ANY and gk != self.geom_filter:
                    continue
                if not self._name_ok(sub.name(), path):
                    continue
                self.n_layers += 1
                self.found.emit(sub, path, fmt, gk)
        return True

    def finished(self, result):
        self.scanFinished.emit(self.n_files, self.n_layers, self.isCanceled())
