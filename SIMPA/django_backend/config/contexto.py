"""Processadores de contexto dos templates do SIMPA."""
from pathlib import Path

from django.conf import settings

ESTATICOS = ("movimento.js", "movimento.css", "painel.js", "painel.css", "gps.js", "social.js", "atlas.js", "entrar.css")


def versao_estaticos(request=None):
    """Muda sempre que um JS/CSS do SIMPA muda, para o navegador não usar a cópia antiga do cache."""
    pasta = Path(settings.BASE_DIR).parent / "app" / "static" / "simpa"
    datas = [(pasta / n).stat().st_mtime for n in ESTATICOS if (pasta / n).exists()]
    return int(max(datas)) if datas else 0


def estaticos(request):
    return {"versao_estaticos": versao_estaticos()}
