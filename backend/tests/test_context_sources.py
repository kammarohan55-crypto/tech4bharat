"""F17 context adapters: parsing and point-in-time availability (no network; tiny fixtures)."""

import pandas as pd

from maaru.data.context import reservoirs


def test_reservoir_rows_are_daily_and_available_the_next_day(tmp_path):
    csv = tmp_path / "r.csv"
    csv.write_text(
        'Reservoir Name,Basin,Monitoring Date,Percentage Full,"Live Capacity \n(TMC)",'
        "Canal Withdrawal (Cusecs)\n"
        "K.R.Sagara Dam,Cauvery,01-08-2016 12:08:00,,10.5,1200\n"
        "K.R.Sagara Dam,Cauvery,01-08-2016 18:00:00,,10.6,1300\n"  # same day twice: keep the last reading
        "Kabini Dam,Cauvery,02-08-2016 12:08:00,55,15,\n",
        encoding="utf-8",
    )
    df = reservoirs.normalise(csv)
    assert len(df) == 2  # one row per reservoir per day
    krs = df[df["reservoir"] == "K.R.Sagara Dam"].iloc[0]
    assert krs["date"] == pd.Timestamp("2016-08-01")  # 1 Aug (day first), clock time dropped
    assert krs["available_at"] == pd.Timestamp("2016-08-08")  # protocol: +7 days
    assert krs["live_capacity_tmc"] == 10.6
    assert pd.isna(
        df[df["reservoir"] == "Kabini Dam"].iloc[0]["canal_withdrawal_cusecs"]
    )  # missing stays missing


def test_kmv_parser_fills_market_down_and_strips_district_bullet():
    from maaru.data import kmv

    head = "<tr><td>Report Market</td><td>Date</td><td>Variety</td><td>Grade</td><td>Arrivals</td>"
    head += "<td>Unit</td><td>Min</td><td>Max</td><td>Modal</td><td>District</td></tr>"
    r1 = (
        "<tr>"
        + "".join(
            f"<td>{x}</td>"
            for x in [
                "MANDYA",
                "02/01/2015",
                "SONA",
                "FAQ",
                "1,200",
                "Quintal",
                "1500",
                "1700",
                "1600",
                "Mandya•",
            ]
        )
        + "</tr>"
    )
    r2 = (
        "<tr>"
        + "".join(
            f"<td>{x}</td>"
            for x in ["", "03/01/2015", "SONA", "FAQ", "800", "Quintal", "1500", "1750", "1650", "Mandya•"]
        )
        + "</tr>"
    )
    df = kmv.parse(f"<table>{head}{r1}{r2}</table>".encode(), "paddy", "PADDY")
    assert list(df["market"]) == ["MANDYA", "MANDYA"]  # blank market cell = same group
    assert df["arrivals"].tolist() == [1200, 800]  # thousands separator handled
    assert df["district"].iloc[0] == "Mandya"
    assert df["date"].iloc[0] == pd.Timestamp("2015-01-02")  # day first
    assert df["available_at"].iloc[0] == pd.Timestamp("2015-01-03")
