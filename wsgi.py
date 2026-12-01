from pathlib import Path
import csv
from datetime import datetime, timedelta, timezone
import json
import math
import os
import statistics
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import urlopen

from matplotlib import pyplot as plt
from flask import Flask, jsonify, render_template, request

from classes.NumericalMethods import NumericalMethods
from to_refactor.forces import acc_gravity
from utils.pdf_metadata import extract_pdf_metadata

app = Flask(__name__)
_ant_history_cache = {"fetched_at": 0.0, "bars": []}
ANT_HISTORY_CSV = Path(app.root_path) / "data" / "ant_minute_bars.csv"
ANT_HISTORY_COLUMNS = ["t", "timestamp_utc", "o", "h", "l", "c", "v", "n", "vw"]


def load_ant_history_csv():
    if not ANT_HISTORY_CSV.exists():
        return []

    bars = []
    with ANT_HISTORY_CSV.open("r", newline="", encoding="utf-8") as history_file:
        for row in csv.DictReader(history_file):
            bars.append(
                {
                    "t": int(row["t"]),
                    "o": float(row["o"]),
                    "h": float(row["h"]),
                    "l": float(row["l"]),
                    "c": float(row["c"]),
                    "v": float(row["v"]) if row["v"] else 0.0,
                    "n": int(row["n"]) if row["n"] else 0,
                    "vw": float(row["vw"]) if row["vw"] else 0.0,
                }
            )
    return bars


def save_ant_history_csv(bars):
    ANT_HISTORY_CSV.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = ANT_HISTORY_CSV.with_suffix(".csv.tmp")
    with temporary_path.open("w", newline="", encoding="utf-8") as history_file:
        writer = csv.DictWriter(history_file, fieldnames=ANT_HISTORY_COLUMNS)
        writer.writeheader()
        for bar in sorted(bars, key=lambda item: item["t"]):
            writer.writerow(
                {
                    "t": bar["t"],
                    "timestamp_utc": datetime.fromtimestamp(
                        bar["t"] / 1000, timezone.utc
                    ).isoformat(timespec="seconds"),
                    "o": bar["o"],
                    "h": bar["h"],
                    "l": bar["l"],
                    "c": bar["c"],
                    "v": bar.get("v", 0),
                    "n": bar.get("n", 0),
                    "vw": bar.get("vw", 0),
                }
            )
    temporary_path.replace(ANT_HISTORY_CSV)


def get_ant_minute_history():
    stored_bars = load_ant_history_csv()
    api_key = os.environ.get("MASSIVE_API_KEY")
    if not api_key:
        if stored_bars:
            return stored_bars, None, None
        return None, "MASSIVE_API_KEY is not configured on the server yet.", 503

    if (
        time.monotonic() - _ant_history_cache["fetched_at"] < 300
        and _ant_history_cache["bars"]
    ):
        return _ant_history_cache["bars"], None, None

    end_date = datetime.now(timezone.utc).date()
    if stored_bars:
        latest_stored_date = datetime.fromtimestamp(
            max(bar["t"] for bar in stored_bars) / 1000, timezone.utc
        ).date()
        start_date = latest_stored_date - timedelta(days=2)
    else:
        start_date = end_date - timedelta(days=365 * 2)
    params = urlencode(
        {"apiKey": api_key, "sort": "asc", "limit": 50000, "adjusted": "true"}
    )
    next_url = (
        "https://api.massive.com/v2/aggs/ticker/ANT/range/1/minute/"
        f"{start_date.isoformat()}/{end_date.isoformat()}?{params}"
    )
    downloaded_bars = []

    try:
        while next_url:
            parts = urlsplit(next_url)
            if parts.scheme != "https" or parts.netloc != "api.massive.com":
                return None, "Massive returned an unexpected pagination URL.", 502
            query = dict(parse_qsl(parts.query))
            query.setdefault("apiKey", api_key)
            page_url = urlunsplit(
                (
                    parts.scheme,
                    parts.netloc,
                    parts.path,
                    urlencode(query),
                    parts.fragment,
                )
            )
            with urlopen(page_url, timeout=20) as response:
                payload = json.load(response)
            downloaded_bars.extend(payload.get("results") or [])
            next_url = payload.get("next_url")
    except HTTPError as error:
        if error.code == 403:
            message = "Massive denied access to ANT historical minute bars. Check the API key, plan, and history entitlement."
        elif error.code == 401:
            message = "Massive rejected the API key. Check MASSIVE_API_KEY."
        else:
            message = f"Massive returned HTTP {error.code} while searching ANT history."
        return None, message, 502
    except (TimeoutError, URLError):
        return None, "Could not reach Massive while searching ANT history.", 502
    except (json.JSONDecodeError, OSError):
        return (
            None,
            "Massive returned an unreadable response while searching ANT history.",
            502,
        )

    if not downloaded_bars and not stored_bars:
        return (
            None,
            "Massive returned no ANT historical minute bars in the available search window.",
            404,
        )

    # Re-download a two-day overlap so recently revised bars replace old copies.
    bars_by_timestamp = {bar["t"]: bar for bar in stored_bars}
    bars_by_timestamp.update({bar["t"]: bar for bar in downloaded_bars})
    bars = list(bars_by_timestamp.values())
    bars.sort(key=lambda bar: bar["t"])
    if downloaded_bars:
        save_ant_history_csv(bars)
    _ant_history_cache["bars"] = bars
    _ant_history_cache["fetched_at"] = time.monotonic()
    return bars, None, None


@app.route("/")
def home():
    return render_template(
        template_name_or_list="index.html",
        problem_sets_lvl_1=extract_pdf_metadata(
            Path(app.root_path, "static", "problem_sets_lvl_1")
        ),
        problem_sets_lvl_2=extract_pdf_metadata(
            Path(app.root_path, "static", "problem_sets_lvl_2")
        ),
    )


@app.route("/planet-trajectory", methods=["GET", "POST"])
def planet_trajectory():

    if request.method == "POST":

        x = float(request.form["x"])
        y = float(request.form["y"])
        vx = float(request.form["vx"])
        vy = float(request.form["vy"])

        delta_t = float(request.form["delta_t"])
        iterations = int(request.form["iterations"])

        planet = NumericalMethods(
            initial_x=x, initial_y=y, initial_vx=vx, initial_vy=vy
        )

        fig, ax = planet.plot_trajectory(
            numerical_method=NumericalMethods.perform_euler,
            acc_function=acc_gravity,
            iterations=iterations,
            delta_t=delta_t,
        )

        output_path = (
            Path(app.root_path) / "static" / "planet_trajectory" / "trajectory.svg"
        )

        fig.savefig(output_path, format="svg")

        plt.close(fig)

    return render_template("planet_trajectory.html")


@app.route("/investment-simulation", methods=["GET", "POST"])
def investment_simulation():
    return render_template("investment_simulation.html")


def build_historical_baseline(bars, investment, target_price):
    # Bars are sorted chronologically, so ties naturally select the earliest bar.
    start_index = min(
        range(len(bars)), key=lambda index: abs(bars[index]["c"] - target_price)
    )
    start_bar = bars[start_index]
    entry_price = start_bar["c"]
    shares = investment / entry_price
    timeline = []

    for bar in bars[start_index:]:
        portfolio_value = shares * bar["c"]
        timeline.append(
            {
                "timestamp": datetime.fromtimestamp(
                    bar["t"] / 1000, timezone.utc
                ).isoformat(timespec="seconds"),
                "price": bar["c"],
                "cash": 0.0,
                "shares": shares,
                "portfolio_value": portfolio_value,
                "profit_loss": portfolio_value - investment,
            }
        )

    final_value = timeline[-1]["portfolio_value"]
    return {
        "requested_price": target_price,
        "entry_price": entry_price,
        "price_difference": abs(entry_price - target_price),
        "start_timestamp": timeline[0]["timestamp"],
        "end_timestamp": timeline[-1]["timestamp"],
        "investment": investment,
        "shares": shares,
        "ending_price": bars[-1]["c"],
        "ending_value": final_value,
        "profit_loss": final_value - investment,
        "return_percent": ((final_value / investment) - 1) * 100,
        "data_points": len(timeline),
        "trades": [
            {
                "timestamp": timeline[0]["timestamp"],
                "side": "BUY",
                "shares": shares,
                "price": entry_price,
                "cash_amount": investment,
                "status": "executed",
                "reason": "Initial investment",
            }
        ],
        "executed_buy_count": 1,
        "executed_sell_count": 0,
        "executed_trade_count": 1,
        "timeline": timeline,
    }


def build_sell_high_buy_low_simulation(
    bars, investment, target_price, upper_limit, lower_limit, trade_quantity
):
    start_index = min(
        range(len(bars)), key=lambda index: abs(bars[index]["c"] - target_price)
    )
    entry_bar = bars[start_index]
    entry_price = entry_bar["c"]
    cash = 0.0
    shares = investment / entry_price
    timeline = []
    trades = [
        {
            "timestamp": datetime.fromtimestamp(
                entry_bar["t"] / 1000, timezone.utc
            ).isoformat(timespec="seconds"),
            "side": "BUY",
            "shares": shares,
            "price": entry_price,
            "cash_amount": investment,
            "status": "executed",
            "reason": "Initial investment",
        }
    ]
    triggers = 0

    def add_timeline_point(bar):
        market_value = shares * bar["c"]
        portfolio_value = cash + market_value
        timeline.append(
            {
                "timestamp": datetime.fromtimestamp(
                    bar["t"] / 1000, timezone.utc
                ).isoformat(timespec="seconds"),
                "price": bar["c"],
                "cash": cash,
                "shares": shares,
                "portfolio_value": portfolio_value,
                "profit_loss": portfolio_value - investment,
            }
        )

    add_timeline_point(entry_bar)
    previous_close = entry_price

    for bar in bars[start_index + 1 :]:
        current_close = bar["c"]
        side = None
        if previous_close <= upper_limit and current_close > upper_limit:
            side = "SELL"
        elif previous_close >= lower_limit and current_close < lower_limit:
            side = "BUY"

        if side:
            triggers += 1
            timestamp = datetime.fromtimestamp(bar["t"] / 1000, timezone.utc).isoformat(
                timespec="seconds"
            )
            if side == "SELL":
                if shares + 1e-9 >= trade_quantity:
                    shares = max(0.0, shares - trade_quantity)
                    cash += trade_quantity * current_close
                    status = "executed"
                    reason = "Upper limit crossed"
                else:
                    status = "skipped"
                    reason = "Not enough shares to sell the full quantity"
            elif cash + 1e-9 >= trade_quantity * current_close:
                cash = max(0.0, cash - trade_quantity * current_close)
                shares += trade_quantity
                status = "executed"
                reason = "Lower limit crossed"
            else:
                status = "skipped"
                reason = "Not enough cash to buy the full quantity"

            trades.append(
                {
                    "timestamp": timestamp,
                    "side": side,
                    "shares": trade_quantity,
                    "price": current_close,
                    "cash_amount": trade_quantity * current_close,
                    "status": status,
                    "reason": reason,
                }
            )

        add_timeline_point(bar)
        previous_close = current_close

    final_point = timeline[-1]
    strategy_trades = trades[1:]
    executed_trades = [
        trade for trade in strategy_trades if trade["status"] == "executed"
    ]
    executed_buy_count = sum(
        trade["side"] == "BUY" and trade["status"] == "executed" for trade in trades
    )
    executed_sell_count = sum(
        trade["side"] == "SELL" and trade["status"] == "executed" for trade in trades
    )
    return {
        "requested_price": target_price,
        "entry_price": entry_price,
        "price_difference": abs(entry_price - target_price),
        "start_timestamp": timeline[0]["timestamp"],
        "end_timestamp": timeline[-1]["timestamp"],
        "investment": investment,
        "upper_limit": upper_limit,
        "lower_limit": lower_limit,
        "trade_quantity": trade_quantity,
        "ending_price": bars[-1]["c"],
        "ending_cash": cash,
        "ending_shares": shares,
        "ending_value": final_point["portfolio_value"],
        "profit_loss": final_point["portfolio_value"] - investment,
        "return_percent": ((final_point["portfolio_value"] / investment) - 1) * 100,
        "data_points": len(timeline),
        "trigger_count": triggers,
        "executed_trade_count": executed_buy_count + executed_sell_count,
        "strategy_trade_count": len(executed_trades),
        "executed_buy_count": executed_buy_count,
        "executed_sell_count": executed_sell_count,
        "skipped_trade_count": triggers - len(executed_trades),
        "trades": trades,
        "timeline": timeline,
    }


@app.route("/investment-simulation/data-source-check")
def test_investment_data_source():
    api_key = os.environ.get("MASSIVE_API_KEY")
    if not api_key:
        return (
            jsonify(error="MASSIVE_API_KEY is not configured on the server yet."),
            503,
        )

    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=10)
    params = urlencode({"apiKey": api_key, "sort": "desc", "limit": 5000})
    url = (
        "https://api.massive.com/v2/aggs/ticker/ANT/range/1/minute/"
        f"{start.isoformat()}/{today.isoformat()}?{params}"
    )

    try:
        with urlopen(url, timeout=12) as response:
            payload = json.load(response)
    except HTTPError as error:
        if error.code == 403:
            message = "Massive denied access to ANT minute bars. Check the API key, plan, and intraday data entitlement."
        elif error.code == 401:
            message = "Massive rejected the API key. Check MASSIVE_API_KEY."
        else:
            message = f"Massive returned HTTP {error.code} while checking ANT data."
        return jsonify(error=message), 502
    except (TimeoutError, URLError):
        return (
            jsonify(
                error="Could not reach Massive. Check the server's network connection and try again."
            ),
            502,
        )
    except (json.JSONDecodeError, OSError):
        return (
            jsonify(error="Massive returned an unreadable response. Try again later."),
            502,
        )

    bars = payload.get("results") or []
    if not bars:
        provider_status = payload.get("status", "no data")
        return (
            jsonify(
                error=f"Massive returned no recent ANT minute bars (status: {provider_status})."
            ),
            404,
        )

    bars.reverse()

    def format_timestamp(bar):
        return datetime.fromtimestamp(bar["t"] / 1000, timezone.utc).isoformat(
            timespec="seconds"
        )

    return jsonify(
        ticker=payload.get("ticker", "ANT"),
        count=len(bars),
        first_timestamp=format_timestamp(bars[0]),
        latest_timestamp=format_timestamp(bars[-1]),
        latest_close=bars[-1]["c"],
    )


@app.route("/investment-simulation/starting-price-match")
def match_investment_starting_price():
    raw_price = request.args.get("price", "")
    try:
        target_price = float(raw_price)
    except ValueError:
        return jsonify(error="Enter a valid starting price."), 400
    if not math.isfinite(target_price) or target_price <= 0:
        return jsonify(error="Starting price must be greater than zero."), 400

    bars, error, status = get_ant_minute_history()
    if error:
        return jsonify(error=error), status

    best_bar = min(bars, key=lambda bar: abs(bar["c"] - target_price))
    matched_price = best_bar["c"]
    return jsonify(
        requested_price=target_price,
        matched_price=matched_price,
        difference=abs(matched_price - target_price),
        timestamp=datetime.fromtimestamp(best_bar["t"] / 1000, timezone.utc).isoformat(
            timespec="seconds"
        ),
        bar_count=len(bars),
        first_timestamp=datetime.fromtimestamp(
            bars[0]["t"] / 1000, timezone.utc
        ).isoformat(timespec="seconds"),
        latest_timestamp=datetime.fromtimestamp(
            bars[-1]["t"] / 1000, timezone.utc
        ).isoformat(timespec="seconds"),
    )


@app.route("/investment-simulation/run-baseline")
def run_investment_baseline():
    try:
        investment = float(request.args.get("investment", ""))
        target_price = float(request.args.get("price", ""))
    except ValueError:
        return jsonify(error="Enter a valid investment amount and starting price."), 400
    if not math.isfinite(investment) or investment <= 0:
        return jsonify(error="Investment X must be greater than zero."), 400
    if not math.isfinite(target_price) or target_price <= 0:
        return jsonify(error="Starting price Y must be greater than zero."), 400

    bars, error, status = get_ant_minute_history()
    if error:
        return jsonify(error=error), status

    return jsonify(build_historical_baseline(bars, investment, target_price))


@app.route("/investment-simulation/run-strategy")
def run_investment_strategy():
    try:
        investment = float(request.args.get("investment", ""))
        target_price = float(request.args.get("price", ""))
        upper_limit = float(request.args.get("upper_limit", ""))
        lower_limit = float(request.args.get("lower_limit", ""))
        trade_quantity = int(request.args.get("trade_quantity", ""))
    except ValueError:
        return (
            jsonify(
                error="Enter valid values for investment, price limits, and share quantity."
            ),
            400,
        )

    if not all(
        math.isfinite(value) and value > 0
        for value in (investment, target_price, upper_limit, lower_limit)
    ):
        return (
            jsonify(
                error="Investment, starting price, and both limits must be greater than zero."
            ),
            400,
        )
    if upper_limit <= lower_limit:
        return jsonify(error="Upper limit must be greater than lower limit."), 400
    if trade_quantity < 1:
        return jsonify(error="Shares per trigger must be at least one."), 400

    bars, error, status = get_ant_minute_history()
    if error:
        return jsonify(error=error), status

    result = build_sell_high_buy_low_simulation(
        bars,
        investment,
        target_price,
        upper_limit,
        lower_limit,
        trade_quantity,
    )
    return jsonify(result)


@app.route("/investment-simulation/history-summary")
def investment_history_summary():
    bars, error, status = get_ant_minute_history()
    if error:
        return jsonify(error=error), status

    closes = [bar["c"] for bar in bars]
    return jsonify(
        first_date=datetime.fromtimestamp(bars[0]["t"] / 1000, timezone.utc)
        .date()
        .isoformat(),
        latest_date=datetime.fromtimestamp(bars[-1]["t"] / 1000, timezone.utc)
        .date()
        .isoformat(),
        data_points=len(bars),
        average=statistics.fmean(closes),
        median=statistics.median(closes),
        maximum=max(closes),
        minimum=min(closes),
    )


if __name__ == "__main__":
    app.run(debug=True)
