"""Maaru-Mitra command line: `python -m maaru.cli --help`.

Cross-platform on purpose (the team develops on Windows): no bash scripts, no Makefiles.
Groups for later phases are registered now and say which phase builds them.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from maaru import __version__
from maaru.config import REPO_ROOT

console = Console()
app = typer.Typer(
    name="maaru",
    help="Maaru-Mitra (ಮಾರು ಮಿತ್ರ): real-data selling advice for Karnataka farmers.",
    no_args_is_help=True,
    rich_markup_mode="rich",
    add_completion=False,
)


def _phase_group(name: str, phase: str, what: str) -> typer.Typer:
    group = typer.Typer(help=f"{what} [dim](built in {phase})[/dim]", invoke_without_command=True)

    @group.callback()
    def _not_yet(ctx: typer.Context) -> None:
        if ctx.invoked_subcommand is None:
            console.print(f"[yellow]'{name}' is built in {phase}[/yellow]; see docs/BUILD_PLAN.md.")

    return group


config_app = typer.Typer(help="Validate and inspect config/assumptions.yaml and .env.", no_args_is_help=True)
data_app = typer.Typer(
    help="Raw data: fetchers (S3, S3b), manifest; cleaning/validation in P1.", no_args_is_help=True
)
api_app = typer.Typer(help="Run the FastAPI backend.", no_args_is_help=True)
app.add_typer(config_app, name="config")
app.add_typer(data_app, name="data")
geo_app = typer.Typer(help="Mandis, villages and road distances (OSM + OSRM).", no_args_is_help=True)
app.add_typer(geo_app, name="geo")
backtest_app = typer.Typer(help="Walk-forward backtest and reports.", no_args_is_help=True)
quality_app = typer.Typer(help="Produce photo checks: ripeness and days-to-ripe (F15).", no_args_is_help=True)
app.add_typer(quality_app, name="quality")
app.add_typer(backtest_app, name="backtest")
forecast_app = typer.Typer(help="Quantile forecaster and glut warning (walk-forward).", no_args_is_help=True)
app.add_typer(forecast_app, name="forecast")
schemes_app = typer.Typer(help="Government schemes directory: official links, checked.", no_args_is_help=True)
app.add_typer(schemes_app, name="schemes")
app.add_typer(api_app, name="api")


@app.callback()
def _root(
    version: bool = typer.Option(False, "--version", help="Show the version and exit.", is_eager=True),
) -> None:
    if version:
        console.print(f"maaru {__version__}")
        raise typer.Exit()


# -- config ----------------------------------------------------------------------------


@config_app.command("validate")
def config_validate(
    path: Path = typer.Option(None, help="Assumptions file (default: config/assumptions.yaml)."),
) -> None:
    """Check every assumption has a status, a value shape, and a source + year where required."""
    from maaru.config import AssumptionsError, load_assumptions, load_settings

    try:
        store = load_assumptions(path)
    except AssumptionsError as exc:
        console.print(f"[bold red]FAIL[/bold red] {exc}")
        raise typer.Exit(code=1) from None

    console.print(f"[bold green]PASS[/bold green] {store.path} — {len(store.entries)} entries")
    counts = Table(title="Entries by status", show_header=True, header_style="bold")
    counts.add_column("status")
    counts.add_column("count", justify="right")
    for status, n in store.counts_by_status().items():
        counts.add_row(status, str(n))
    console.print(counts)

    open_tbl = Table(title="Open entries (null until sourced; never defaulted)", header_style="bold")
    open_tbl.add_column("path")
    open_tbl.add_column("status")
    open_tbl.add_column("handled by")
    for p, e in store.open_entries().items():
        how = e.backtest_treatment or ("sensitivity grid" if e.sensitivity else "refuse to compute")
        open_tbl.add_row(p, e.status, how)
    console.print(open_tbl)

    # F17 v3 storage limits (config/storage_crops.yaml) and their loss pointers into the real assumptions.
    from maaru.config import ASSUMPTIONS_PATH

    if path is None or Path(path).resolve() == ASSUMPTIONS_PATH.resolve():
        from maaru.data.crops import STORAGE_CROPS_PATH
        from maaru.holdsell.storage_rules import storage_rules

        try:
            rules = storage_rules(store=store)
        except ValueError as exc:
            console.print(f"[bold red]FAIL[/bold red] {STORAGE_CROPS_PATH} {exc}")
            raise typer.Exit(code=1) from None
        n = len(rules)
        sourced_limits = sum(r.max_hold_status == "sourced" for r in rules.values())
        sourced_losses = sum(
            store.entries[r.storage_loss].status in ("sourced", "sourced_stale") for r in rules.values()
        )
        console.print(
            f"[bold green]PASS[/bold green] {STORAGE_CROPS_PATH} storage limits — {n} advisable crops; "
            f"max hold sourced {sourced_limits}, design {n - sourced_limits}; "
            f"storage loss sourced {sourced_losses}, open {n - sourced_losses}"
        )

    secrets = load_settings().secret_presence()
    console.print(
        "Secrets in .env: " + ", ".join(f"{k}={'set' if v else 'missing'}" for k, v in secrets.items())
    )


@config_app.command("show")
def config_show(
    path: str = typer.Argument(..., help="Dotted path, e.g. transport.per_crate_bands_inr"),
) -> None:
    """Show one assumption with its status and source."""
    from maaru.config import assumptions

    entry = assumptions().entries.get(path)
    if entry is None:
        console.print(f"[red]No assumption at '{path}'[/red]")
        raise typer.Exit(code=1)
    console.print_json(data={"path": path, **entry.model_dump(exclude_none=True)})


# -- data ------------------------------------------------------------------------------


@data_app.command("manifest-list")
def manifest_list() -> None:
    """List registered raw files."""
    from maaru.data.manifest import Manifest

    files = Manifest().files()
    tbl = Table(title=f"data/manifest.json — {len(files)} file(s)", header_style="bold")
    for col in ("path", "source", "by", "rows", "bytes", "sha256"):
        tbl.add_column(col)
    for f in files:
        tbl.add_row(
            f["path"],
            f["source_id"],
            f["downloaded_by"],
            str(f.get("rows") or ""),
            str(f["bytes"]),
            f["sha256"][:12],
        )
    console.print(tbl)


@data_app.command("manifest-verify")
def manifest_verify() -> None:
    """Re-hash every registered raw file; fail if any is missing or changed."""
    from maaru.data.manifest import Manifest

    results = Manifest().verify()
    bad = [r for r in results if r.status != "ok"]
    for r in bad:
        console.print(f"[red]{r.status.upper()}[/red] {r.path}")
    console.print(f"{len(results) - len(bad)}/{len(results)} files ok")
    if bad:
        raise typer.Exit(code=1)


@data_app.command("manifest-add")
def manifest_add(
    file: Path = typer.Argument(..., exists=True, dir_okay=False, help="Raw file under data/raw/."),
    source: str = typer.Option(..., help="Source id from docs/DATA_SOURCES.md, e.g. S1."),
    url: str = typer.Option(..., help="URL or page it came from (API keys are stripped)."),
    by: str = typer.Option("human", help="'human' for manual downloads, 'code' for fetchers."),
    rows: int = typer.Option(None, help="Row count, if tabular."),
    notes: str = typer.Option("", help="Free-text notes."),
) -> None:
    """Register a raw file (used for manual downloads such as S1)."""
    from maaru.data.manifest import Manifest, ManifestError

    if by not in ("human", "code"):
        raise typer.BadParameter("--by must be 'human' or 'code'")
    try:
        entry = Manifest().add(
            file, source_id=source, url_or_page=url, downloaded_by=by, rows=rows, notes=notes
        )
    except ManifestError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(
        f"[green]Registered[/green] {entry['path']} sha256={entry['sha256'][:12]}… ({entry['bytes']} bytes)"
    )


@data_app.command("fetch-historical")
def fetch_historical(
    commodity: list[str] = typer.Option(
        None, help="Commodity names as data.gov.in spells them (default: config/crops.yaml)."
    ),
    state: str = typer.Option("Karnataka"),
) -> None:
    """S3b: verified price history (sorted paging + boundary re-fetch + spot checks). Resumable."""
    from maaru.data.crops import advisory_crop_names
    from maaru.data.ogd import OgdError, fetch_history

    try:
        runs = fetch_history(list(commodity or advisory_crop_names()), state=state, log=console.print)
    except OgdError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    for r in runs:
        s = r.summary
        tag = "[green]COMPLETE[/green]" if r.complete else "[red]NOT COMPLETE[/red]"
        ok = sum(c["match"] for c in s["spot_checks"])
        console.print(
            f"{s['commodity']}: {s['assembled_rows']:,} rows vs API total {s['total_reported']:,}, "
            f"{len(s['boundary_dates'])} boundary dates re-fetched, "
            f"spot checks {ok}/{len(s['spot_checks'])} — {tag}"
        )
    if not all(r.complete for r in runs):
        raise typer.Exit(code=1)


@data_app.command("build")
def data_build() -> None:
    """Clean + validate the latest S3b run into data/processed/ and write coverage reports."""
    from maaru.data.pipeline import build_s3b

    v = build_s3b(log=console.print)
    console.print_json(data={k: v[k] for k in ("raw_rows", "clean_rows", "date_min", "date_max", "counts")})


@data_app.command("fetch-imd")
def fetch_imd_cmd(
    force: bool = typer.Option(False, help="Check the official publications now."),
) -> None:
    """Check and archive the matched Karnataka agromet PDFs in Kannada and English."""
    from maaru.data.imd_refresh import refresh

    state = refresh(force=force)
    if state.check_failed or not state.bulletin:
        console.print("IMD did not return a new verified pair. Any prior edition is still available.")
        raise typer.Exit(code=1)
    bulletin = state.bulletin
    console.print(
        f"IMD {bulletin.issue_number} · issued {bulletin.issue_date} · through {bulletin.coverage_end}"
    )


@data_app.command("fetch-live")
def fetch_live_cmd(
    state: str = typer.Option("Karnataka"),
    force: bool = typer.Option(False, help="Ignore the minimum refresh gap."),
) -> None:
    """Refresh live prices: S3 today + S3b date-by-date for the look-back window (raw + manifest)."""
    from maaru.data import live
    from maaru.data.ogd import OgdError

    try:
        ref = live.refresh(state=state, force=force, log=console.print)
    except live.RefreshTooSoon as exc:
        console.print(f"[yellow]Skipped: {exc}[/yellow] (use --force to override)")
        return
    except OgdError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    df, stats = live.load_refresh(ref)
    tag = (
        "[green]complete[/green]"
        if ref.complete
        else "[red]INCOMPLETE (see data/interim/live/latest_refresh.json)[/red]"
    )
    console.print(
        f"Refreshed {ref.fetched_at}: {len(ref.pages)} pages, {len(df):,} valid rows of "
        f"{stats['raw_rows']:,} (dropped: {stats['dropped']}), {df['commodity'].nunique()} commodities, "
        f"{df['market'].nunique()} markets — {tag}"
    )
    if not ref.complete:
        raise typer.Exit(code=1)


@schemes_app.command("check-links")
def schemes_check_links() -> None:
    """Visit every scheme link; record status, final URL and title in reports/schemes/."""
    from maaru.schemes import check_links

    rep = check_links(log=console.print)
    console.print(f"{rep['passed']}/{rep['total']} links passed (official host, HTTP < 400)")


@geo_app.command("build")
def geo_build(districts: list[str] = typer.Option(["Kolar", "Chikkaballapura", "Chikkaballapur"])) -> None:
    """Villages (Overpass) -> mandis.yaml (Nominatim, interim) -> village-mandi distances (OSRM)."""
    from maaru.geo import distances, mandis, osm

    raw = osm.fetch_villages(list(districts))
    towns = osm.fetch_villages(list(districts), place="town|city")
    console.print(
        f"towns: {len(osm.load_villages(towns, kind='town')):,} from {towns.name} (place lookup only)"
    )
    console.print(f"villages: {len(osm.load_villages(raw)):,} from {raw.name}")
    found = mandis.build(log=console.print)
    console.print(
        f"mandis located: {sum(1 for m in found if m['lat'])}/{len(found)} (INTERIM, human check needed)"
    )
    console.print_json(data=distances.build(raw))


@backtest_app.command("crop-evidence")
def backtest_crop_evidence() -> None:
    """Evaluate comparable onion, potato and beans prices and the route costs a switch could cover."""
    from maaru.backtest.crop_evidence import run

    console.print(run())


@backtest_app.command("baselines")
def backtest_baselines() -> None:
    """P3: B0 / B1 / OR on real tomato prices over the declared cost grid (writes reports/backtest/<run>/)."""
    from maaru.backtest.baselines import RunConfig, run
    from maaru.config import assumptions, get_assumption
    from maaru.costs.net import Scenario

    mults = get_assumption("transport.multiplier_sensitivity").value
    comms = assumptions().entries["mandi_charges.commission_agent_pct_of_gross"].sensitivity
    out = run(RunConfig(), [Scenario(m, commission_pct=c) for m in mults for c in comms])
    console.print(f"[green]wrote[/green] {out}")


@forecast_app.command("run")
def forecast_run() -> None:
    """P4: walk-forward P10/P50/P90 forecaster + shuffle test (reports/forecast/<run>/, sets LATEST)."""
    from maaru.forecast.quantile import run

    console.print(f"[green]wrote[/green] {run()}")


@forecast_app.command("glut")
def forecast_glut() -> None:
    """P4: walk-forward glut warning with leak-free calibration (reports/forecast/<run>_tomato_glut/)."""
    from maaru.forecast.glut import run

    console.print(f"[green]wrote[/green] {run()}")


@backtest_app.command("mm")
def backtest_mm() -> None:
    """P5: Maaru-Mitra vs B0 vs B1 on the development period (uses reports/forecast/LATEST)."""
    from maaru.backtest.mm import run
    from maaru.config import assumptions, get_assumption
    from maaru.costs.net import Scenario

    mults = get_assumption("transport.multiplier_sensitivity").value
    tols = assumptions().entries["decision_policy.risk_tolerance_inr_per_quintal"].sensitivity
    out = run([(Scenario(m, commission_pct=5), t) for m in mults for t in tols])
    console.print(f"[green]wrote[/green] {out}")


# -- api -------------------------------------------------------------------------------


@api_app.command("serve")
def api_serve(
    host: str = typer.Option("127.0.0.1"),
    port: int = typer.Option(8000),
    reload: bool = typer.Option(False, help="Auto-reload on code changes (development)."),
    prod: bool = typer.Option(False, help="Serve the built PWA at / and the API at /api (maaru.api.prod)."),
) -> None:
    """Start the API (uvicorn maaru.api.main:app), or the production app with --prod."""
    import uvicorn

    target = "maaru.api.prod:app" if prod else "maaru.api.main:app"
    uvicorn.run(target, host=host, port=port, reload=reload and not prod, proxy_headers=prod)


@quality_app.command("evaluate")
def quality_evaluate() -> None:
    """Tune the colour method on Laboro Tomato TRAIN, score colour + MobileNetV2 head on TEST, write
    reports/quality."""
    from maaru.quality.evaluate import run

    out = run()
    console.print(f"wrote {out}")


@quality_app.command("vision-check")
def quality_vision_check(
    commons_dir: Path = typer.Option(REPO_ROOT / "data" / "raw" / "commons_spotcheck"),
    per_class: int = typer.Option(20),
) -> None:
    """Measure the prebuilt vision model: tomato vs hand labels + public-photo spot check (F16)."""
    from maaru.quality.vision_check import run

    out = run(commons_dir, per_class)
    (out.parent / "LATEST_VISION").write_text(out.name, "utf-8")
    console.print(f"wrote {out}")


hold_app = typer.Typer(
    help="F17 store-or-sell: build, evaluate, gate and publish (docs/F17_PROTOCOL.md).", no_args_is_help=True
)
app.add_typer(hold_app, name="hold")


@hold_app.command("build")
def hold_build() -> None:
    """Storable-crop prices -> weekly Karnataka index -> feature table (point in time)."""
    from maaru.holdsell import run

    console.print(run.build_all(log=console.print))
    console.print(f"feature rows: {len(run.feature_rows(refresh=True)):,}")


@hold_app.command("baselines")
def hold_baselines() -> None:
    """Score B0/B1/B2 on development data (walk-forward)."""
    from maaru.holdsell import run

    out, _ = run.baselines(log=console.print)
    console.print(f"wrote {out}")


@hold_app.command("ceda")
def hold_ceda() -> None:
    """S22 CEDA Karnataka arrivals for every storable crop (needs CEDA_API_KEY in .env; resumable)."""
    from maaru.data import ceda

    df = ceda.backfill(log=console.print)
    console.print(f"rows: {len(df):,}; crops: {df['crop'].nunique() if len(df) else 0}")


@hold_app.command("kmv")
def hold_kmv(start_year: int = typer.Option(2002, help="first year to fetch")) -> None:
    """S21 Krishi Marata Vahini: fetch missing months (polite, resumable), then rebuild the parquet."""
    from maaru.data import kmv

    console.print(f"new pages: {kmv.backfill(start_year=start_year, log=console.print)}")
    console.print(f"rows: {len(kmv.build()):,}")


@hold_app.command("tariff")
def hold_tariff(warehouse: str, crop: str, bag_kg: float, on: str | None = typer.Option(None)) -> None:
    """Look up the dated CWC bag-storage rate. Use paddy_non_basmati, maize or wheat."""
    from datetime import date

    from maaru.costs.cwc import bag_tariff, market_date

    try:
        day = date.fromisoformat(on) if on else market_date()
        console.print_json(data=bag_tariff(warehouse, crop, bag_kg, day))
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None


contacts_app = typer.Typer(help="Official phone numbers shown to farmers (D84)")
app.add_typer(contacts_app, name="contacts")


@contacts_app.command("import-horticulture")
def contacts_import_horticulture() -> None:
    """Fetch the Horticulture Department office list (S27) into config/contacts_horticulture.yaml."""
    from maaru.contacts_import import import_horticulture

    typer.echo(import_horticulture())


@hold_app.command("event-studies")
def hold_event_studies() -> None:
    """Compare dated policy news to earlier seasonal price changes in the development period."""
    from maaru.holdsell.public_context import write_studies

    typer.echo(write_studies())


@hold_app.command("covariates")
def hold_covariates(crop: str | None = None) -> None:
    """Freeze paired price-only and covariate forecasts in the separate research archive."""
    from maaru.holdsell.advice import release
    from maaru.holdsell.covariates import experiment
    from maaru.holdsell.market import latest_id

    run_id = latest_id()
    for key in ([crop] if crop else sorted(release()["crops"])):
        typer.echo(experiment(key, run_id))


@hold_app.command("score")
def hold_score() -> None:
    """Score the archived weekly forecasts against first-observed completed windows."""
    from maaru.holdsell.refresh import score

    typer.echo(score())


@hold_app.command("covariate-scores")
def hold_covariate_scores() -> None:
    """Score prospective paired forecasts against first-observed weekly outcomes."""
    from maaru.holdsell.covariates import score_experiments

    typer.echo(score_experiments())


@hold_app.command("refresh")
def hold_refresh() -> None:
    """Update recent KMV months and publish this week's frozen F17 ensemble outlook."""
    from maaru.holdsell.refresh import refresh

    refresh()


@hold_app.command("release")
def hold_release(
    model_run: str = typer.Option(..., help="reports/storage/<run> of the frozen model"),
) -> None:
    """Publish this week's outlook + evidence (reports/storage/LATEST_RELEASE)."""
    import json

    import pandas as pd
    import yaml

    from maaru.holdsell import REPORTS, issue
    from maaru.holdsell import context_features as CF
    from maaru.holdsell import run as R

    cfg = yaml.safe_load((REPORTS / model_run / "config.yaml").read_text(encoding="utf-8"))
    label, feats = str(cfg.get("label", "")), list(cfg["features"])
    kind = {"V3": "ets", "V4": "chronos2", "V5": "timesfm", "V6": "ensemble"}.get(label, "lgbm")
    driver_features = feats if kind == "lgbm" else None
    if driver_features is None:  # evidence cards come from the admitted LightGBM spec of the same ledger
        led = pd.read_csv(R.LEDGER)
        summ = REPORTS / model_run / "summary_forecast.json"
        want = json.loads(summ.read_text("utf-8"))["lgbm_features"] if summ.exists() else None
        lg = led[led["label"].isin(["V1", "V2"])]
        row = lg[lg["features"].map(json.loads).map(lambda f: f == want)] if want else lg.tail(1)
        driver_features = json.loads((row if len(row) else lg.tail(1)).iloc[-1]["features"])
    console.print(
        issue.release(
            feats if kind == "lgbm" else driver_features,
            CF.MONOTONE,
            model_run,
            log=console.print,
            kind=kind,
            driver_features=driver_features,
            components=feats if kind == "ensemble" else None,
        )
    )


@hold_app.command("lockbox")
def hold_lockbox(
    model_run: str = typer.Option(..., help="reports/storage/<run> holding the frozen final spec"),
) -> None:
    """Open the F17 lockbox ONCE (frozen spec, committed tree); scores the model, baselines and Chronos-2."""
    from maaru.holdsell import lockbox, run

    console.print(lockbox.open_lockbox(model_run, run.feature_rows(), log=console.print))


if __name__ == "__main__":
    app()
