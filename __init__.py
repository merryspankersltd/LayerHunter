def classFactory(iface):
    from .plugin import LayerHunterPlugin
    return LayerHunterPlugin(iface)
