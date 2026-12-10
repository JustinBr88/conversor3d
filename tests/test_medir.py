"""Mediciones (tarea 9.1): ``scripts/medir.py`` sin pesos (RNF-05).

Las conversiones usan ``deps_falsas``: se prueba la lógica del script (etapas, mediana,
picos, metas y formato), no los tiempos reales, que están en ``docs/mediciones.md``.
Spec reconstruccion-3d (RNF-02, RNF-03), design §2.3 y §7.
"""

import datetime
import importlib.util
import json
import sys
from dataclasses import asdict, fields
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest
from PIL import Image

from conversor3d.modelos import ARCHIVOS_OBLIGATORIOS, VARIABLE_MODELOS
from conversor3d.tipos import ETAPAS, Parametros, Tiempos

RAIZ_REPO = Path(__file__).resolve().parents[1]
GIB = 2**30
HOY = datetime.date(2026, 12, 9)


def _cargar_script():
    ruta = RAIZ_REPO / "scripts" / "medir.py"
    spec = importlib.util.spec_from_file_location("medir", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses busca el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


medir = _cargar_script()


def _tiempos(base: float, total: float) -> Tiempos:
    return Tiempos(base, base + 1, base + 2, base + 3, base + 4, base + 5, total)


def _corrida(total: float = 60.0, **cambios) -> "medir.Corrida":
    datos = {
        "tiempos": _tiempos(1.0, total),
        "pico_ram_bytes": 4 * GIB,
        "ram_por_etapa": dict.fromkeys(ETAPAS, GIB),
        "pico_vram_bytes": None,
        "ram_libre_bytes": 2 * GIB,
        "cpu_ajena_pct": 12.0,
        "dispositivo": "cpu",
        "triangulos": 19_991,
        "dimensiones": (0.9, 1.0, 0.8),
    }
    return medir.Corrida(**{**datos, **cambios})


# --- Observador y mediana ---------------------------------------------------------


def test_el_observador_mide_cada_etapa_y_separa_la_carga_del_modelo():
    reloj = iter([10.0, 12.0, 40.0, 41.0, 47.0])
    vistas = []
    observador = medir.ObservadorMedicion(vistas.append, lambda: next(reloj))
    for etapa in ETAPAS:
        observador.etapa(etapa)

    tiempos = observador.tiempos(fin=47.5, carga_modelo=20.0)

    assert vistas == [*ETAPAS]
    assert tiempos == Tiempos(2.0, 20.0, 8.0, 1.0, 6.0, 0.5, 37.5)


def test_la_mediana_es_por_campo():
    tiempos = [_tiempos(1.0, 100.0), _tiempos(9.0, 50.0), _tiempos(2.0, 80.0)]

    assert medir.mediana_tiempos(tiempos) == _tiempos(2.0, 80.0)


# --- Memoria ----------------------------------------------------------------------


class ProcesoFalso:
    def __init__(self, rss: int, pid: int = 1, hijos: tuple = ()) -> None:
        self.rss, self.pid, self.hijos = rss, pid, list(hijos)
        self.muerto = False

    def memory_info(self):
        if self.muerto:
            raise psutil.NoSuchProcess(self.pid)
        return SimpleNamespace(rss=self.rss)

    def cpu_times(self):
        return SimpleNamespace(user=1.0, system=0.5)

    def children(self, recursive: bool):
        return list(self.hijos)


def test_el_monitor_suma_los_hijos_y_guarda_el_pico_de_cada_etapa():
    hijo = ProcesoFalso(30, pid=2)
    proceso = ProcesoFalso(100, hijos=(hijo,))
    monitor = medir.MonitorMemoria(proceso, cada_hijos=1)

    monitor.etapa("recorte")
    proceso.rss = 500
    monitor.muestrear()
    proceso.rss = 200
    monitor.etapa("horneado")
    hijo.muerto = True  # terminó entre dos muestras: no rompe y deja de sumar
    monitor.muestrear()

    assert monitor.pico_bytes == 530
    assert monitor.por_etapa == {"recorte": 530, "horneado": 230}
    assert monitor.cpu_hijos_s == 1.5  # se guarda el último valor de cada hijo, no la suma


# --- Conversiones con dobles ------------------------------------------------------


def test_cada_corrida_registra_etapas_memoria_y_resultado(
    tmp_path, deps_falsas, archivo_imagen, imagen_sintetica
):
    foto = archivo_imagen(imagen_sintetica(200, 150), "foto.png")
    deps = deps_falsas(demora_carga=0.2)

    primera, segunda = medir.correr_conversiones(foto, Parametros(textura=512), 2, deps.deps)

    assert set(primera.ram_por_etapa) == set(ETAPAS)
    assert primera.pico_ram_bytes >= max(primera.ram_por_etapa.values()) > 0
    assert primera.tiempos.carga_modelo >= 0.19 > segunda.tiempos.carga_modelo
    etapas = sum(getattr(primera.tiempos, c.name) for c in fields(Tiempos)) - primera.tiempos.total
    assert etapas == pytest.approx(primera.tiempos.total)
    assert (primera.dispositivo, primera.triangulos, primera.pico_vram_bytes) == ("cpu", 1280, None)
    assert primera.ram_libre_bytes > 0 and primera.cpu_ajena_pct >= 0
    assert deps.cargas == 1


def test_con_cuda_lee_el_pico_de_vram_de_cada_corrida(
    deps_falsas, archivo_imagen, imagen_sintetica, monkeypatch
):
    llamadas = []
    cuda = SimpleNamespace(
        reset_peak_memory_stats=lambda: llamadas.append("reinicio"),
        max_memory_allocated=lambda: llamadas.append("pico") or 3 * GIB,
    )
    monkeypatch.setattr(medir, "_torch_cuda", lambda: cuda)
    foto = archivo_imagen(imagen_sintetica(200, 150), "foto.png")
    deps = deps_falsas(dispositivo="cuda")

    corridas = medir.correr_conversiones(foto, Parametros(textura=512), 2, deps.deps)

    assert [c.pico_vram_bytes for c in corridas] == [3 * GIB, 3 * GIB]
    assert llamadas == ["reinicio", "pico", "reinicio", "pico"]


# --- Metas ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("corridas", "cumple"),
    [
        ([_corrida(100.0), _corrida(299.0), _corrida(900.0)], True),  # cuenta la mediana
        ([_corrida(300.0)], False),
        ([_corrida(299.0, proceso_s=301.0)], False),  # en frío manda el reloj del proceso
        ([_corrida(29.0, dispositivo="cuda", pico_vram_bytes=6 * GIB)], True),
        ([_corrida(30.0, dispositivo="cuda", pico_vram_bytes=GIB)], False),
        ([_corrida(10.0, dispositivo="cuda", pico_vram_bytes=6 * GIB + 1)], False),
    ],
)
def test_cumple_meta_segun_el_dispositivo(corridas, cumple):
    medicion = medir.resumir("frio", corridas, Parametros(), "equipo", HOY)

    assert medicion.cumple_meta is cumple


def test_la_medicion_tiene_los_campos_del_diseno_y_los_picos_son_el_maximo():
    corridas = [_corrida(pico_ram_bytes=n * GIB, pico_vram_bytes=n) for n in (3, 5, 4)]

    medicion = medir.resumir("caliente", corridas, Parametros(), "equipo", HOY)

    assert [c.name for c in fields(medicion)] == [  # design §2.3
        "hardware",
        "fecha",
        "dispositivo",
        "modo",
        "repeticiones",
        "tiempos",
        "pico_ram_bytes",
        "pico_vram_bytes",
        "parametros",
        "cumple_meta",
    ]
    assert (medicion.repeticiones, medicion.pico_ram_bytes, medicion.pico_vram_bytes) == (
        3,
        5 * GIB,
        5,
    )


# --- Foto y nvidia-smi ------------------------------------------------------------


def test_la_foto_se_mide_a_1024_px_de_lado_largo(tmp_path):
    origen = tmp_path / "alta.jpg"
    Image.new("RGB", (1004, 1599), "blue").save(origen)
    carpeta = tmp_path / "copia"
    carpeta.mkdir()

    destino, datos = medir.preparar_foto(origen, carpeta)

    assert destino == carpeta / "alta.png"
    with Image.open(destino) as copia:
        assert copia.size == (643, 1024)
    assert (datos["original_px"], datos["medida_px"]) == ([1004, 1599], [643, 1024])
    assert len(datos["sha256"]) == 64
    assert medir.preparar_foto(destino, carpeta)[0] == destino  # ya mide 1024: se usa tal cual


def test_la_copia_redimensionada_conserva_la_orientacion_y_la_transparencia(tmp_path):
    girada = tmp_path / "girada.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # girar 90°
    Image.new("RGB", (200, 100), "red").save(girada, exif=exif)
    transparente = tmp_path / "alfa.png"
    Image.new("RGBA", (100, 50), (0, 0, 0, 0)).save(transparente)
    carpeta = tmp_path / "copia"
    carpeta.mkdir()

    with Image.open(medir.preparar_foto(girada, carpeta, 50)[0]) as copia:
        assert copia.size == (25, 50)
    with Image.open(medir.preparar_foto(transparente, carpeta, 50)[0]) as copia:
        assert (copia.mode, copia.size) == ("RGBA", (50, 25))


def test_el_pico_de_nvidia_smi_ignora_lo_que_no_es_un_numero():
    assert medir.pico_de_smi(["512\n", "[N/A]\n", " 2048 \n", ""]) == 2048 * 2**20
    assert medir.pico_de_smi([]) is None


# --- De punta a punta -------------------------------------------------------------


def _modelos_vacios(base: Path) -> Path:
    for _, relativa in ARCHIVOS_OBLIGATORIOS:
        ruta = base.joinpath(*relativa.parts)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.touch()
    return base


def test_main_mide_en_frio_y_en_caliente_y_escribe_json_y_markdown(
    tmp_path, monkeypatch, deps_falsas, archivo_imagen, imagen_sintetica
):
    monkeypatch.setenv(VARIABLE_MODELOS, str(_modelos_vacios(tmp_path / "models")))
    foto = archivo_imagen(imagen_sintetica(200, 150), "taza.png")
    pedidos = []

    def lanzar(ruta, p, corridas):
        pedidos.append(corridas)
        with Image.open(ruta) as medida:
            assert max(medida.size) == 128
        medidas = medir.correr_conversiones(ruta, p, corridas, deps_falsas().deps)
        torch = {"hilos": 4, "cuda": None, "gpu": None}
        datos = {"corridas": [asdict(c) for c in medidas], "torch": torch, "proceso_s": 12.5}
        return json.loads(json.dumps(datos))  # como llega del proceso hijo

    salida = tmp_path / "medicion"
    argv = [str(foto), "--salida", str(salida), "--lado", "128", "--textura", "512"]

    assert medir.main(argv, lanzar=lanzar) == 0

    assert pedidos == [1, 1, 1, 4]  # tres procesos nuevos y uno con calentamiento
    informe = json.loads((salida / "medicion.json").read_text(encoding="utf-8"))
    assert informe["formato"] == medir.FORMATO
    assert [m["modo"] for m in informe["mediciones"]] == ["frio", "caliente"]
    assert [m["repeticiones"] for m in informe["mediciones"]] == [3, 3]
    assert [len(informe["corridas"][c]) for c in ("frio", "calentamiento", "caliente")] == [3, 1, 3]
    assert informe["mediciones"][0]["parametros"]["textura"] == 512
    assert informe["foto"]["medida_px"] == [128, 96]
    assert {"python", "torch", "psutil"} <= set(informe["versiones"])

    markdown = (salida / "medicion.md").read_bytes().decode("utf-8")
    assert "\r" not in markdown
    assert "- **Dispositivo:** `cpu`; torch con 4 hilos." in markdown
    assert informe["bytecode"] is (not sys.dont_write_bytecode)
    assert "- **Bytecode de Python:** " in markdown
    assert "| Carga del modelo |" in markdown
    assert "| Proceso completo (reloj) | 12,5 s | no aplica |" in markdown
    assert "| **Cumple la meta (< 5 min)** | **sí** | **sí** |" in markdown
    assert "| calentamiento (no cuenta) |" in markdown
    assert "| frío 3 |" in markdown and "| caliente 3 |" in markdown


def test_sin_foto_o_sin_modelos_termina_con_2_sin_lanzar_nada(
    tmp_path, capsys, archivo_imagen, imagen_sintetica
):
    def lanzar(*_):
        raise AssertionError("no debía medir")

    assert medir.main([str(tmp_path / "no.jpg")], lanzar=lanzar) == 2
    foto = archivo_imagen(imagen_sintetica(64, 64), "foto.png")
    assert medir.main([str(foto)], lanzar=lanzar) == 2  # sin_pesos: no hay modelos

    errores = capsys.readouterr().err
    assert "no existe la foto" in errores and "falta el archivo de modelo" in errores


def test_una_foto_ilegible_termina_con_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(VARIABLE_MODELOS, str(_modelos_vacios(tmp_path / "models")))
    notas = tmp_path / "notas.jpg"
    notas.write_text("no es una foto", encoding="utf-8")

    assert medir.main([str(notas), "--salida", str(tmp_path / "medicion")]) == 2

    assert "no se pudo leer la foto" in capsys.readouterr().err
    assert not (tmp_path / "medicion").exists()


def test_el_proceso_hijo_informa_el_error_de_la_conversion(archivo_imagen, imagen_sintetica):
    """Un proceso real: sin modelos (``sin_pesos`` lo hereda) falla antes de cargar nada."""
    foto = archivo_imagen(imagen_sintetica(64, 64), "foto.png")

    with pytest.raises(medir.ErrorMedicion, match=r"código 1[\s\S]*falta el archivo de modelo"):
        medir.lanzar_proceso(foto, Parametros(), 1)
