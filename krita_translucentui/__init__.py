from krita import Krita
from .extension import KritaTranslucentUI

Krita.instance().addExtension(KritaTranslucentUI(Krita.instance()))
