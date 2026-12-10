"""Offline tests for NREL/NSRDB PSM4 GOES acquisition (injected transport & mocked HTTP)."""

from __future__ import annotations

import ast
import io
import socket
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest
import requests
from pvlib.iotools import psm4 as pvlib_psm4

from sunergy import nsrdb
from sunergy.weather import WEATHER_INPUT_COLUMNS

REPO_ROOT = Path(__file__).resolve().parents[2]
TMY_RAW_CSV = REPO_ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"


def _block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Network socket access is forbidden in offline NSRDB tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)


def _make_psm4_mapped_frame(
    start: str,
    periods: int,
    interval_minutes: int,
    *,
    with_extra_fill_flag: bool = False,
) -> pd.DataFrame:
    idx = pd.date_range(start=start, periods=periods, freq=f"{interval_minutes}min", tz="Etc/GMT+6")
    data: dict[str, Any] = {
        "Year": idx.year.to_numpy(dtype=np.int64),
        "Month": idx.month.to_numpy(dtype=np.int64),
        "Day": idx.day.to_numpy(dtype=np.int64),
        "Hour": idx.hour.to_numpy(dtype=np.int64),
        "Minute": idx.minute.to_numpy(dtype=np.int64),
        "temp_air": np.full(periods, 21.5, dtype=np.float64),
        "temp_dew": np.full(periods, 9.0, dtype=np.float64),
        "dhi": np.full(periods, 120.0, dtype=np.float64),
        "dni": np.full(periods, 640.0, dtype=np.float64),
        "ghi": np.full(periods, 580.0, dtype=np.float64),
        "albedo": np.full(periods, 0.16, dtype=np.float64),
        "pressure": np.full(periods, 880.0, dtype=np.float64),
        "wind_direction": np.full(periods, 175.0, dtype=np.float64),
        "wind_speed": np.full(periods, 1.8, dtype=np.float64),
    }
    if with_extra_fill_flag:
        data["Fill Flag"] = np.zeros(periods, dtype=np.int64)
    return pd.DataFrame(data, index=idx)


def _make_sam_psm4_csv_bytes(
    start: str,
    periods: int,
    interval_minutes: int,
    *,
    location_id: str = "123456",
) -> bytes:
    idx = pd.date_range(start=start, periods=periods, freq=f"{interval_minutes}min")
    meta_header = (
        "Source,Location ID,City,State,Country,Latitude,Longitude,Time Zone,Elevation,"
        "Local Time Zone,Version"
    )
    meta_values = f"NSRDB,{location_id},Temixco,Morelos,Mexico,18.84,-99.24,-6,1250,-6,4.0.0"
    cols = (
        "Year,Month,Day,Hour,Minute,Temperature,Dew Point,DHI,DNI,GHI,"
        "Surface Albedo,Pressure,Wind Direction,Wind Speed"
    )
    buf = io.StringIO()
    buf.write(meta_header + "\n")
    buf.write(meta_values + "\n")
    buf.write(cols + "\n")
    for ts in idx:
        buf.write(
            f"{ts.year},{ts.month},{ts.day},{ts.hour},{ts.minute},"
            "22.0,8.5,110.0,620.0,560.0,0.16,880.0,180.0,1.5\n"
        )
    return buf.getvalue().encode("utf-8")


def test_nsrdb_separated_from_run_pipeline_and_no_psm3_fallback() -> None:
    app_src = (REPO_ROOT / "backend/src/sunergy/application.py").read_text(encoding="utf-8")
    nsrdb_src = (REPO_ROOT / "backend/src/sunergy/nsrdb.py").read_text(encoding="utf-8")

    app_tree = ast.parse(app_src)
    for node in ast.walk(app_tree):
        if isinstance(node, ast.Import):
            assert all("nsrdb" not in alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert "nsrdb" not in node.module

    assert "get_psm3" not in nsrdb_src
    assert "developer.nrel.gov" not in nsrdb_src
    assert nsrdb.URL_PSM4_TMY.startswith("https://developer.nlr.gov/api/nsrdb/v2/solar/")
    assert nsrdb.URL_PSM4_AGG.startswith("https://developer.nlr.gov/api/nsrdb/v2/solar/")


def test_nsrdb_credentials_and_request_validation_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _block_sockets(monkeypatch)
    monkeypatch.delenv("NREL_API_KEY", raising=False)
    monkeypatch.delenv("NREL_API_EMAIL", raising=False)

    with pytest.raises(nsrdb.NsrdbCredentialsError, match="NREL_API_KEY"):
        nsrdb.download_nsrdb_weather(latitude=18.84045, longitude=-99.23625, weather_mode="tmy")

    monkeypatch.setenv("NREL_API_KEY", "test-secret-key")
    with pytest.raises(nsrdb.NsrdbCredentialsError, match="NREL_API_EMAIL"):
        nsrdb.download_nsrdb_weather(latitude=18.84045, longitude=-99.23625, weather_mode="tmy")

    monkeypatch.setenv("NREL_API_EMAIL", "test@example.com")

    with pytest.raises(nsrdb.NsrdbValidationError, match="TMY solo admite intervalo de 60"):
        nsrdb.download_nsrdb_weather(
            latitude=18.84045, longitude=-99.23625, weather_mode="tmy", interval_minutes=30
        )

    for bad_interval in (15, 5, 10, True):
        with pytest.raises(nsrdb.NsrdbValidationError):
            nsrdb.download_nsrdb_weather(
                latitude=18.84045,
                longitude=-99.23625,
                weather_mode="sy",
                sy_years=[2020],
                interval_minutes=bad_interval,
            )

    with pytest.raises(nsrdb.NsrdbValidationError, match="al menos un año"):
        nsrdb.download_nsrdb_weather(
            latitude=18.84045, longitude=-99.23625, weather_mode="sy", sy_years=[]
        )

    with pytest.raises(nsrdb.NsrdbValidationError, match="consecutivos"):
        nsrdb.download_nsrdb_weather(
            latitude=18.84045, longitude=-99.23625, weather_mode="sy", sy_years=[2019, 2021]
        )

    with pytest.raises(nsrdb.NsrdbValidationError, match="Latitud"):
        nsrdb.download_nsrdb_weather(latitude=95.0, longitude=-99.23625, weather_mode="tmy")


def test_nsrdb_injected_transport_tmy_and_sy_normalize_to_weather_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _block_sockets(monkeypatch)
    monkeypatch.setenv("NREL_API_KEY", "unit-secret-key-123")
    monkeypatch.setenv("NREL_API_EMAIL", "unit@example.com")

    tmy_fixture = pd.read_csv(TMY_RAW_CSV)
    tmy_fixture["Time"] = pd.to_datetime(tmy_fixture["Time"])
    tmy_fixture = tmy_fixture.set_index("Time")
    tmy_fixture["Fill Flag"] = 0

    calls: list[dict[str, Any]] = []

    def _fake_transport(**kwargs: Any) -> tuple[pd.DataFrame, dict[str, Any]]:
        calls.append(kwargs)
        if kwargs["kind"] == "tmy":
            return tmy_fixture.copy(), {"Location ID": 888, "Time Zone": -6}
        year_int = int(kwargs["year"])
        step = int(kwargs["time_step"])
        # 2 days slice per year for fast continuous multi-year / sub-hourly check
        if kwargs["year"] == "2019":
            df = _make_psm4_mapped_frame(
                "2019-12-30 00:00:00", periods=48, interval_minutes=60, with_extra_fill_flag=True
            )
        elif year_int == 2020 and step == 60:
            df = _make_psm4_mapped_frame("2020-01-01 00:00:00", periods=48, interval_minutes=60)
        else:
            df = _make_psm4_mapped_frame("2020-02-28 00:00:00", periods=96, interval_minutes=30)
        return df, {"Location ID": 888, "Time Zone": -6, "api_key": "must-be-stripped"}

    tmy_res = nsrdb.download_nsrdb_weather(
        latitude=18.84045,
        longitude=-99.23625,
        weather_mode="tmy",
        transport=_fake_transport,
    )
    assert tmy_res.weather_mode == "tmy"
    assert tmy_res.interval_minutes == 60
    assert tmy_res.row_count == 8760
    assert tmy_res.endpoint_url == nsrdb.URL_PSM4_TMY
    assert tuple(tmy_res.frame.columns) == WEATHER_INPUT_COLUMNS
    assert tmy_res.frame.index.name == "Time"
    assert calls[-1]["url"] == nsrdb.URL_PSM4_TMY
    assert calls[-1]["leap_day"] is False
    assert calls[-1]["time_step"] == 60

    tmy_records = nsrdb.weather_frame_to_records(tmy_res.frame)
    assert len(tmy_records) == 8760
    assert set(tmy_records[0]) == {"Time", *WEATHER_INPUT_COLUMNS}

    sy_multi = nsrdb.download_nsrdb_weather(
        latitude=18.84045,
        longitude=-99.23625,
        weather_mode="sy",
        sy_years=[2020, 2019],
        interval_minutes=None,
        transport=_fake_transport,
    )
    assert sy_multi.weather_mode == "sy"
    assert sy_multi.interval_minutes == 60
    assert sy_multi.years == (2019, 2020)
    assert sy_multi.row_count == 96
    assert sy_multi.endpoint_url == nsrdb.URL_PSM4_AGG
    assert "api_key" not in sy_multi.metadata
    assert [c["year"] for c in calls[1:3]] == ["2019", "2020"]
    assert all(c["leap_day"] is True and c["url"] == nsrdb.URL_PSM4_AGG for c in calls[1:3])

    sy_30 = nsrdb.download_nsrdb_weather(
        latitude=18.84045,
        longitude=-99.23625,
        weather_mode="sy",
        sy_years=[2020],
        interval_minutes=30,
        transport=_fake_transport,
    )
    assert sy_30.interval_minutes == 30
    assert sy_30.row_count == 96
    assert calls[-1]["time_step"] == 30


def test_nsrdb_default_pvlib_psm4_path_and_secret_sanitization(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _block_sockets(monkeypatch)
    secret_key = "SUPER_SECRET_NREL_KEY_999"
    secret_email = "private-user@example.org"
    monkeypatch.setenv("NREL_API_KEY", secret_key)
    monkeypatch.setenv("NREL_API_EMAIL", secret_email)

    tmy_csv_bytes = _make_sam_psm4_csv_bytes(
        "2019-01-01 00:30:00", periods=8760, interval_minutes=60
    )
    sy_csv_bytes = _make_sam_psm4_csv_bytes("2020-02-28 00:00:00", periods=96, interval_minutes=30)
    requested_urls: list[str] = []

    class _FakeResp:
        def __init__(self, status_code: int, content: bytes, url: str) -> None:
            self.status_code = status_code
            self.ok = 200 <= status_code < 300
            self.content = content
            self.url = url

        def json(self) -> dict[str, Any]:
            raise requests.exceptions.JSONDecodeError("not json", "", 0)

    def _fake_requests_get(url: str, *, params: dict[str, Any], timeout: float) -> _FakeResp:
        requested_urls.append(url)
        assert url.startswith("https://developer.nlr.gov/api/nsrdb/v2/solar/")
        assert params["api_key"] == secret_key
        assert params["email"] == secret_email
        if url == nsrdb.URL_PSM4_TMY:
            return _FakeResp(
                200,
                tmy_csv_bytes,
                f"{url}?api_key={secret_key}&email={secret_email}",
            )
        return _FakeResp(
            200,
            sy_csv_bytes,
            f"{url}?api_key={secret_key}&email={secret_email}",
        )

    monkeypatch.setattr(pvlib_psm4.requests, "get", _fake_requests_get)

    res_tmy = nsrdb.download_nsrdb_weather(
        latitude=18.84045, longitude=-99.23625, weather_mode="tmy"
    )
    assert res_tmy.row_count == 8760
    assert res_tmy.metadata["Location ID"] == "123456"

    res_sy = nsrdb.download_nsrdb_weather(
        latitude=18.84045,
        longitude=-99.23625,
        weather_mode="sy",
        sy_years=[2020],
        interval_minutes=30,
    )
    assert res_sy.row_count == 96
    assert requested_urls == [nsrdb.URL_PSM4_TMY, nsrdb.URL_PSM4_AGG]

    # Simulate HTTP failure whose exception message includes URL query & secrets.
    def _failing_requests_get(url: str, *, params: dict[str, Any], timeout: float) -> Any:
        raise requests.ConnectionError(
            f"Max retries exceeded with url: {url}?api_key={secret_key}&email={secret_email}"
        )

    monkeypatch.setattr(pvlib_psm4.requests, "get", _failing_requests_get)
    with pytest.raises(nsrdb.NsrdbDownloadError) as exc_info:
        nsrdb.download_nsrdb_weather(latitude=18.84045, longitude=-99.23625, weather_mode="tmy")

    err_text = str(exc_info.value)
    assert secret_key not in err_text
    assert secret_email not in err_text
    assert "?api_key=" not in err_text
    assert exc_info.value.__cause__ is None

    captured = capsys.readouterr()
    assert secret_key not in captured.out + captured.err
    assert secret_email not in captured.out + captured.err
    assert "?api_key=" not in captured.out + captured.err
