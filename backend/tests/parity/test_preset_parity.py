"""Static S0 parity tests for preset Prueba(Temixco) against legacy Placa_Prueba."""

from typing import Final, NamedTuple

import pytest

from sunergy.plate import PresetPlateInput, build_c06_plates, build_preset_plate, placa_to_c06

# Paridad estatica (no contra una captura ejecutada):
# La frontera S0 (Placa_Prueba) vive en memoria dentro de la aplicacion Dash legacy y no fue
# capturada a disco en F0-003, por lo que no existe un artefacto S0 ejecutado en
# tests/fixtures/legacy/. Ademas, Placa_Prueba ignora sus 11 argumentos y devuelve literales
# fijos del modulo de prueba, por lo que esta prueba compara la salida de plate.py de forma
# estatica contra los valores y tipos leidos directamente de
# legacy/Input_File_DIV_Mac_Informe.py:982-1015, sin importar ni ejecutar el codigo legacy.
PARITY_MODE: Final[str] = "static"
PARITY_LIMITATION_NOTE: Final[str] = (
    "S0 boundary (Placa_Prueba) was not captured to disk (lives in memory); "
    "comparison is static against legacy/Input_File_DIV_Mac_Informe.py:982-1015."
)


class LegacyPlateEntry(NamedTuple):
    key: str
    value: float | str
    source_line: str


# Extraido manualmente de legacy/Input_File_DIV_Mac_Informe.py:984-1013 (y :18 para constants).
LEGACY_PLACA_PRUEBA_ENTRIES: Final[tuple[LegacyPlateEntry, ...]] = (
    LegacyPlateEntry("Pmax", 250.0, "legacy/Input_File_DIV_Mac_Informe.py:984,999"),
    LegacyPlateEntry("Vmax60", 30.12, "legacy/Input_File_DIV_Mac_Informe.py:985,1000"),
    LegacyPlateEntry("Imax", 8.3, "legacy/Input_File_DIV_Mac_Informe.py:986,1001"),
    LegacyPlateEntry("Voc", 37.85, "legacy/Input_File_DIV_Mac_Informe.py:987,1002"),
    LegacyPlateEntry("Isc", 8.65, "legacy/Input_File_DIV_Mac_Informe.py:988,1003"),
    LegacyPlateEntry("alpha", 0.01, "legacy/Input_File_DIV_Mac_Informe.py:989,1004"),
    LegacyPlateEntry("beta", -0.31, "legacy/Input_File_DIV_Mac_Informe.py:990,1005"),
    LegacyPlateEntry("deltha", -0.5, "legacy/Input_File_DIV_Mac_Informe.py:991,1006"),
    LegacyPlateEntry("cells_in_series", 60.0, "legacy/Input_File_DIV_Mac_Informe.py:992,1007"),
    LegacyPlateEntry("temp_ref", 25.0, "legacy/Input_File_DIV_Mac_Informe.py:993,1008"),
    LegacyPlateEntry("cell_type", "polySi", "legacy/Input_File_DIV_Mac_Informe.py:994,1009"),
    LegacyPlateEntry("A", 1.33, "legacy/Input_File_DIV_Mac_Informe.py:1010"),
    LegacyPlateEntry("Boltzmann", 1.380649e-23, "legacy/Input_File_DIV_Mac_Informe.py:18,1011"),
    LegacyPlateEntry(
        "Elementary_charge", 1.602176634e-19, "legacy/Input_File_DIV_Mac_Informe.py:18,1012"
    ),
)


def test_preset_prueba_temixco_14_keys_parity() -> None:
    assert PARITY_MODE == "static"
    assert len(LEGACY_PLACA_PRUEBA_ENTRIES) == 14

    actual_from_builder = placa_to_c06(build_preset_plate())
    (actual_from_c06_plates,) = build_c06_plates([PresetPlateInput()])

    assert actual_from_builder == actual_from_c06_plates
    assert tuple(actual_from_builder.keys()) == tuple(
        entry.key for entry in LEGACY_PLACA_PRUEBA_ENTRIES
    )

    mismatches: list[str] = []
    type_notes: list[str] = []
    compared_count = 0

    for entry in LEGACY_PLACA_PRUEBA_ENTRIES:
        compared_count += 1
        actual_value = actual_from_builder[entry.key]
        if actual_value != entry.value:
            mismatches.append(
                f"{entry.key}: legacy={entry.value!r} ({entry.source_line}) != "
                f"plate.py={actual_value!r}"
            )
        if type(actual_value) is not type(entry.value):
            type_notes.append(
                f"{entry.key}: legacy type={type(entry.value).__name__} ({entry.value!r}) vs "
                f"plate.py type={type(actual_value).__name__} ({actual_value!r})"
            )

    print(
        f"{compared_count} claves comparadas ({PARITY_MODE}) · "
        f"{compared_count - len(mismatches)}/{compared_count} coinciden en valor"
    )
    if type_notes:
        print("Diferencias de tipo Python: " + "; ".join(type_notes))

    assert not mismatches, "Preset parity mismatches:\n" + "\n".join(mismatches)


@pytest.mark.parametrize(
    ("key", "legacy_value", "source_line"),
    LEGACY_PLACA_PRUEBA_ENTRIES,
    ids=[entry.key for entry in LEGACY_PLACA_PRUEBA_ENTRIES],
)
def test_preset_prueba_temixco_key_by_key(
    key: str,
    legacy_value: float | str,
    source_line: str,
) -> None:
    actual = placa_to_c06(build_preset_plate())
    assert key in actual, f"Missing key {key!r} (expected from {source_line})"
    assert actual[key] == legacy_value, (
        f"Key {key!r} mismatch vs {source_line}: legacy={legacy_value!r}, plate.py={actual[key]!r}"
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
