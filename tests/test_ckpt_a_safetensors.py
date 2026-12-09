"""Conversión de ``model.ckpt`` a ``model.safetensors`` (tarea 3.8; design §6.10).

Sin pesos reales (RNF-05): cada prueba arma un checkpoint de pocos bytes con
``torch.save`` en ``tmp_path``, con su propio ``SHA256SUMS``.

``sin_pesos`` (conftest) hace fallar ``torch.load`` y ``safetensors.safe_open`` en toda
prueba sin la marca ``integracion``. Por eso las pruebas le pasan al script las
funciones originales (``inspect.unwrap``), que solo leen los archivos de ``tmp_path``.
``CONVERSOR3D_MODELOS`` sigue apuntando a la carpeta vacía de ``sin_pesos``: ninguna
prueba lee ``models/``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
import safetensors
import torch

RAIZ_REPO = Path(__file__).resolve().parents[1]


def _cargar_script():
    ruta = RAIZ_REPO / "scripts" / "ckpt_a_safetensors.py"
    spec = importlib.util.spec_from_file_location("ckpt_a_safetensors", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses busca el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


cs = _cargar_script()

CARGAR = inspect.unwrap(torch.load)
ABRIR = inspect.unwrap(safetensors.safe_open)
FECHA = datetime(2026, 12, 7, 15, 30, tzinfo=UTC)


class DictPropio(dict):
    """Un ``dict`` que ``weights_only=True`` no conoce: obliga a usar ``--confiar-pickle``."""


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _estado() -> dict[str, torch.Tensor]:
    """Un state_dict con los casos difíciles: almacenamiento compartido, vistas, NaN."""
    base = torch.arange(24, dtype=torch.float32).reshape(4, 6)
    return {
        "capa.weight": base,
        "capa_atada.weight": base,  # pesos atados: el mismo tensor con dos claves
        "fila": base[1],  # vista contigua: comparte almacenamiento con base
        "traspuesta": base.t(),  # vista no contigua: contiguous() la copia
        "media": torch.linspace(-1, 1, 7, dtype=torch.float16),
        "bf16": torch.tensor([1.5, -2.0], dtype=torch.bfloat16),
        "indices": torch.tensor([3, 1, 4], dtype=torch.int64),
        "mascara": torch.tensor([True, False]),
        "escalar": torch.tensor(2.5),
        "raros": torch.tensor([float("nan"), 1.0, float("inf"), -0.0]),
        "vacio": torch.zeros(0, 3),
    }


def _caso(tmp_path: Path, estado, *, linea_registro: str | None = None) -> tuple[Path, Path, Path]:
    """``triposr/model.ckpt`` con ``estado`` y un registro que lo da por bueno (o ``linea_registro``)."""
    carpeta = tmp_path / "triposr"
    carpeta.mkdir()
    ckpt = carpeta / "model.ckpt"
    torch.save(estado, ckpt)
    registro = tmp_path / "SHA256SUMS"
    registro.write_text(
        linea_registro if linea_registro is not None else f"{_sha(ckpt)}  model.ckpt\n",
        encoding="utf-8",
    )
    return ckpt, carpeta / "model.safetensors", registro


def _convertir(ckpt, destino, registro, **opciones):
    opciones = {"cargar": CARGAR, "abrir": ABRIR, "ahora": FECHA, "informar": lambda _: None} | opciones
    return cs.convertir(ckpt, destino, registro=registro, **opciones)


def _temporales(carpeta: Path) -> list[Path]:
    return sorted(carpeta.glob(f"{cs.PREFIJO_TEMPORAL}*"))


class _Espia:
    """Doble de ``torch.load`` que anota cada ``weights_only`` y delega en el original."""

    def __init__(self) -> None:
        self.weights_only: list[bool] = []

    def __call__(self, *args, **kwargs):
        self.weights_only.append(kwargs["weights_only"])
        return CARGAR(*args, **kwargs)


# --- Conversión y relectura ----------------------------------------------------------


def test_convierte_y_la_relectura_coincide_en_claves_formas_dtypes_y_valores(tmp_path):
    estado = _estado()
    ckpt, destino, registro = _caso(tmp_path, estado)
    bytes_ckpt = ckpt.read_bytes()
    registro_antes = registro.read_bytes()

    resultado = _convertir(ckpt, destino, registro)

    with ABRIR(str(destino), framework="pt", device="cpu") as archivo:
        assert set(archivo.keys()) == set(estado)
        for clave, original in estado.items():
            leido = archivo.get_tensor(clave)
            assert leido.shape == original.shape, clave
            assert leido.dtype == original.dtype, clave
            if clave != "raros":
                assert torch.equal(leido, original), clave
        raros = archivo.get_tensor("raros")
        metadatos = archivo.metadata()
    assert torch.isnan(raros[0]) and torch.equal(raros[1:3], estado["raros"][1:3])
    assert torch.signbit(raros[3])  # el -0.0 sale tal cual

    assert metadatos == {
        "format": "pt",
        "origen": "model.ckpt",
        "sha256_origen": _sha(ckpt),
        "registro_sha256": "SHA256SUMS",  # fuera del repo: solo el nombre, sin ruta local
        "carga": "weights_only=True",
        "fecha_utc": "2026-12-07T15:30:00+00:00",
        "conversor": "scripts/ckpt_a_safetensors.py (conversor3d, tarea 3.8)",
    }
    assert resultado.tensores == len(estado)
    assert resultado.parametros == sum(tensor.numel() for tensor in estado.values())
    assert resultado.clonados == ("capa.weight", "capa_atada.weight", "fila")
    assert resultado.carga == "weights_only=True"
    assert resultado.sha256_origen == _sha(ckpt)
    assert resultado.sha256_destino == _sha(destino)
    assert resultado.bytes_destino == destino.stat().st_size
    assert resultado.metadatos == metadatos

    assert ckpt.read_bytes() == bytes_ckpt  # model.ckpt no se toca
    assert registro.read_bytes() == registro_antes  # el registro tampoco
    assert _temporales(destino.parent) == []


def test_reemplaza_un_safetensors_anterior(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, {"w": torch.ones(3)})
    destino.write_bytes(b"version vieja")

    _convertir(ckpt, destino, registro)

    with ABRIR(str(destino), framework="pt", device="cpu") as archivo:
        assert torch.equal(archivo.get_tensor("w"), torch.ones(3))


def test_usa_la_clave_state_dict_si_el_checkpoint_la_trae(tmp_path):
    ckpt, destino, registro = _caso(
        tmp_path, {"state_dict": {"w": torch.ones(2)}, "epoca": 5, "notas": "entrenamiento"}
    )

    mensajes = []

    resultado = _convertir(ckpt, destino, registro, informar=mensajes.append)

    assert resultado.tensores == 1
    with ABRIR(str(destino), framework="pt", device="cpu") as archivo:
        assert list(archivo.keys()) == ["w"]
    assert "se convierte solo 'state_dict'; quedan afuera: 'epoca', 'notas'" in mensajes


def test_preparar_deja_todo_contiguo_y_sin_almacenamiento_compartido():
    tensores, clonados = cs.preparar(_estado())

    assert all(tensor.is_contiguous() for tensor in tensores.values())
    punteros = [t.untyped_storage().data_ptr() for t in tensores.values() if t.numel()]
    assert len(punteros) == len(set(punteros))
    assert clonados == ("capa.weight", "capa_atada.weight", "fila")


def test_mismos_valores_compara_bits_solo_cuando_torch_equal_no_alcanza():
    nan = torch.tensor([float("nan"), 1.0])
    assert cs.mismos_valores(nan, nan.clone())
    assert not cs.mismos_valores(nan, torch.tensor([float("nan"), 2.0]))
    assert not cs.mismos_valores(torch.tensor([1, 2]), torch.tensor([1, 3]))


# --- Hash: sin coincidencia no se carga nada -----------------------------------------


@pytest.mark.parametrize(
    ("linea", "mensaje"),
    [
        pytest.param(f"{'0' * 64}  model.ckpt\n", "no se convierte", id="hash-distinto"),
        pytest.param(f"{'0' * 64}  config.yaml\n", "no registra model.ckpt", id="sin-entrada"),
        pytest.param("esto no es una suma\n", "línea 1", id="mal-formado"),
        pytest.param(
            f"{'0' * 64}  model.ckpt\n{'1' * 64}  model.ckpt\n", "SHA-256 distintos", id="duplicado"
        ),
    ],
)
@pytest.mark.parametrize("confiar_pickle", [False, True], ids=["seguro", "confiar-pickle"])
def test_sin_el_hash_registrado_no_carga_nada(tmp_path, linea, mensaje, confiar_pickle):
    ckpt, destino, registro = _caso(tmp_path, {"w": torch.ones(2)}, linea_registro=linea)
    espia = _Espia()

    with pytest.raises(cs.ErrorConversion, match=mensaje):
        _convertir(ckpt, destino, registro, cargar=espia, confiar_pickle=confiar_pickle)

    assert espia.weights_only == []  # ni weights_only=True ni False
    assert not destino.exists()


def test_sin_registro_no_carga_nada(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, {"w": torch.ones(2)})
    registro.unlink()
    espia = _Espia()

    with pytest.raises(cs.ErrorConversion, match="no se puede leer el registro"):
        _convertir(ckpt, destino, registro, cargar=espia)

    assert espia.weights_only == []


def test_si_falta_model_ckpt_lo_dice_con_el_comando_para_obtenerlo(tmp_path):
    with pytest.raises(cs.ErrorConversion, match="obtener_modelos"):
        _convertir(tmp_path / "model.ckpt", tmp_path / "model.safetensors", tmp_path / "SHA256SUMS")


# --- weights_only y --confiar-pickle ---------------------------------------------------


def test_si_weights_only_lo_rechaza_aborta_y_sugiere_confiar_pickle(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, DictPropio(w=torch.ones(2)))
    espia = _Espia()

    with pytest.raises(cs.ErrorConversion, match="--confiar-pickle") as info:
        _convertir(ckpt, destino, registro, cargar=espia)

    assert "DictPropio" in str(info.value)  # el motivo del rechazo
    assert espia.weights_only == [True]
    assert not destino.exists()
    assert _temporales(destino.parent) == []


def test_con_confiar_pickle_y_el_hash_correcto_usa_weights_only_false(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, DictPropio(w=torch.ones(2)))
    espia = _Espia()

    resultado = _convertir(ckpt, destino, registro, cargar=espia, confiar_pickle=True)

    assert espia.weights_only == [True, False]
    assert resultado.carga == "weights_only=False"
    with ABRIR(str(destino), framework="pt", device="cpu") as archivo:
        assert archivo.metadata()["carga"] == "weights_only=False"
        assert torch.equal(archivo.get_tensor("w"), torch.ones(2))


def test_si_el_archivo_cambia_despues_del_hash_no_lo_lee_con_weights_only_false(tmp_path):
    # Entre la verificación del hash y el respaldo, otro proceso reemplaza el archivo.
    ckpt, destino, registro = _caso(tmp_path, DictPropio(w=torch.ones(2)))
    espia = _Espia()

    def cargar_y_cambiar(*args, **kwargs):
        if kwargs["weights_only"]:
            # Sin mmap: Windows no deja reescribir un archivo mapeado (error 1224).
            try:
                return espia(*args, **{**kwargs, "mmap": False})
            finally:
                torch.save(DictPropio(w=torch.zeros(2)), ckpt)
        return espia(*args, **kwargs)

    with pytest.raises(cs.ErrorConversion, match="cambió después de verificar"):
        _convertir(ckpt, destino, registro, cargar=cargar_y_cambiar, confiar_pickle=True)

    assert espia.weights_only == [True]  # nunca weights_only=False
    assert not destino.exists()


def test_un_checkpoint_danado_falla_sin_traza(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, {"w": torch.ones(64)})
    datos = ckpt.read_bytes()
    ckpt.write_bytes(datos[: len(datos) // 2])  # zip cortado a la mitad
    registro.write_text(f"{_sha(ckpt)}  model.ckpt\n", encoding="utf-8")

    with pytest.raises(cs.ErrorConversion, match="no se pudo leer"):
        _convertir(ckpt, destino, registro)

    assert not destino.exists()


def test_si_el_respaldo_tambien_falla_lo_informa(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, DictPropio(w=torch.ones(2)))

    def cargar(*args, **kwargs):
        if not kwargs["weights_only"]:
            raise AttributeError("clase inexistente en el pickle")
        return CARGAR(*args, **kwargs)

    with pytest.raises(cs.ErrorConversion, match="con weights_only=False: clase inexistente"):
        _convertir(ckpt, destino, registro, cargar=cargar, confiar_pickle=True)

    assert not destino.exists()


def test_confiar_pickle_no_hace_falta_si_weights_only_alcanza(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, {"w": torch.ones(2)})
    espia = _Espia()

    resultado = _convertir(ckpt, destino, registro, cargar=espia, confiar_pickle=True)

    assert espia.weights_only == [True]
    assert resultado.carga == "weights_only=True"


# --- Contenido que safetensors no guarda ---------------------------------------------


def test_falla_nombrando_las_entradas_que_no_son_tensores(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, {"w": torch.ones(2), "paso": 3, "nombre": "x"})

    with pytest.raises(cs.ErrorConversion, match="'paso' \\(int\\), 'nombre' \\(str\\)"):
        _convertir(ckpt, destino, registro)

    assert not destino.exists()


def test_falla_si_no_hay_un_state_dict(tmp_path):
    ckpt, destino, registro = _caso(tmp_path, [torch.ones(2)])

    with pytest.raises(cs.ErrorConversion, match="no contiene un state_dict"):
        _convertir(ckpt, destino, registro)


# --- Una relectura distinta nunca llega a model.safetensors -----------------------------


class _ArchivoAlterado:
    """Envuelve el ``safe_open`` real y cambia lo que devuelve, según ``alteracion``."""

    def __init__(self, real, alteracion: str) -> None:
        self._real = real
        self._alteracion = alteracion

    def __enter__(self):
        self._real.__enter__()
        return self

    def __exit__(self, *error):
        return self._real.__exit__(*error)

    def metadata(self):
        meta = dict(self._real.metadata())
        if self._alteracion == "metadatos":
            meta["sha256_origen"] = "0" * 64
        return meta

    def keys(self):
        claves = list(self._real.keys())
        if self._alteracion == "falta":
            claves.remove("b")
        if self._alteracion == "sobra":
            claves.append("extra")
        return claves

    def get_tensor(self, clave):
        if clave == "extra":
            return torch.zeros(1)
        tensor = self._real.get_tensor(clave)
        if clave == "b":
            if self._alteracion == "valor":
                return tensor + 1
            if self._alteracion == "forma":
                return tensor.reshape(-1)
            if self._alteracion == "dtype":
                return tensor.double()
        return tensor


@pytest.mark.parametrize(
    ("alteracion", "mensaje"),
    [
        ("valor", "b: valores distintos"),
        ("forma", r"b: forma \(4,\) en lugar de \(2, 2\)"),
        ("dtype", "b: dtype torch.float64 en lugar de torch.float32"),
        ("falta", "b: falta"),
        ("sobra", "extra: sobra"),
        ("metadatos", "metadatos distintos"),
    ],
)
def test_si_la_relectura_no_coincide_no_publica_nada(tmp_path, alteracion, mensaje):
    ckpt, destino, registro = _caso(tmp_path, {"a": torch.ones(3), "b": torch.eye(2)})
    destino.write_bytes(b"version vieja")

    def abrir_alterado(ruta, **opciones):
        return _ArchivoAlterado(ABRIR(ruta, **opciones), alteracion)

    with pytest.raises(cs.ErrorConversion, match=mensaje):
        _convertir(ckpt, destino, registro, abrir=abrir_alterado)

    assert destino.read_bytes() == b"version vieja"  # el anterior queda como estaba
    assert _temporales(destino.parent) == []


# --- CLI -------------------------------------------------------------------------------


def test_main_sin_modelos_falla_con_la_ruta(sin_pesos, capsys):
    assert cs.main([]) == 1

    error = capsys.readouterr().err
    assert str(sin_pesos / "triposr" / "model.ckpt") in error


def test_main_verifica_contra_el_registro_versionado(tmp_path, monkeypatch, capsys):
    # Un checkpoint que no es el de TripoSR no coincide con models/triposr/SHA256SUMS.
    _caso(tmp_path, {"w": torch.ones(2)})
    monkeypatch.setenv(cs.VARIABLE_MODELOS, str(tmp_path))

    assert cs.main([]) == 1

    error = capsys.readouterr().err
    assert str(cs.REGISTRO_SHA256_TRIPOSR) in error and "no se convierte" in error
    assert not (tmp_path / "triposr" / "model.safetensors").exists()


def test_main_convierte_e_informa(tmp_path, monkeypatch, capsys):
    ckpt, destino, registro = _caso(tmp_path, {"w": torch.ones(2, 3)})
    monkeypatch.setenv(cs.VARIABLE_MODELOS, str(tmp_path))
    monkeypatch.setattr(cs, "REGISTRO_SHA256_TRIPOSR", registro)
    monkeypatch.setattr(cs, "_cargadores", lambda: (CARGAR, ABRIR))

    assert cs.main(["--confiar-pickle"]) == 0

    salida = capsys.readouterr().out
    assert f"listo: {destino}" in salida
    assert "1 tensores, 6 parámetros" in salida
    assert _sha(destino) in salida
