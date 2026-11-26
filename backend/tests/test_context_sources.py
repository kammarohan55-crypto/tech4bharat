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
