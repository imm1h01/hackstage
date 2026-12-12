import random
from statistics import median

from app.models import CampaignRequest
from app.simulator import STREAM_REVENUE_RATE, calculate_score, clamp, growth_percent, simulate_campaign


SEASON_WEEKS = 12
FORECAST_SAMPLES = 64


def compare_campaigns(artist, reputation, request):
    rng = random.Random(request.seed)
    market_seeds = [rng.getrandbits(53) for _ in range(FORECAST_SAMPLES)]
    return {
        "samples": FORECAST_SAMPLES,
        "investment": request.plan_a.investment,
        "seed": request.seed,
        "plan_a": _forecast(artist, reputation, request.plan_a, market_seeds),
        "plan_b": _forecast(artist, reputation, request.plan_b, market_seeds),
    }


def _forecast(artist, reputation, allocation, market_seeds):
    campaign = CampaignRequest(**allocation.model_dump())
    outcomes = [
        simulate_campaign(artist, campaign.model_copy(update={"seed": seed}), reputation)
        for seed in market_seeds
    ]
    return {
        "allocation": allocation,
        "listener_growth_percent": _forecast_range(outcomes, "listener_growth_percent"),
        "profit": _forecast_range(outcomes, "profit"),
        "reputation_change": _forecast_range(outcomes, "reputation_change"),
        "profit_chance_percent": round(100 * sum(outcome["profit"] > 0 for outcome in outcomes) / len(outcomes), 1),
    }


def _forecast_range(outcomes, metric):
    values = sorted(outcome[metric] for outcome in outcomes)
    last = len(values) - 1
    return {
        "low": values[round(.10 * last)],
        "median": round(median(values), 2),
        "high": values[round(.90 * last)],
    }


def prepare_campaign(label, artist, request):
    result = simulate_campaign(artist, request, label["reputation"])
    result["campaign_id"] = len(label["campaign_history"]) + len(label["active_campaigns"]) + 1
    result["allocation"] = request.model_dump(exclude_none=True)
    label["available_budget"] -= result["investment"]
    label["total_expenses"] += result["investment"]
    return result


def finish_campaign(label, result):
    result["reputation_change"] = clamp(label["reputation"] + result["reputation_change"], 0, 100) - label["reputation"]
    label["reputation"] += result["reputation_change"]
    label["campaign_history"].append(result)


def credit_revenue(label, revenue):
    label["available_budget"] += revenue
    label["total_revenue"] += revenue


def update_totals(label):
    label["total_profit"] = label["total_revenue"] - label["total_expenses"]
    label["score"] = calculate_score(label)


def schedule_campaign(label, artist, request):
    result = prepare_campaign(label, artist, request)
    week = label["game_week"]
    result["start_week"] = week
    result["end_week"] = week + request.weeks - 1
    plan = {"start_week": week, "weeks_elapsed": 0, "result": result}
    label["active_campaigns"].append(plan)
    update_totals(label)
    return campaign_progress(plan)


def active_campaign_revenue(result, weeks_elapsed):
    weeks = result["weekly_results"]
    if weeks_elapsed == len(weeks):
        return result["total_revenue"]
    return round(STREAM_REVENUE_RATE * sum(week["streams"] for week in weeks[:weeks_elapsed]))


def campaign_progress(plan):
    result = plan["result"]
    weeks_elapsed = plan["weeks_elapsed"]
    weeks = result["weekly_results"][:weeks_elapsed]
    return {
        "campaign_id": result["campaign_id"],
        "artist_id": result["artist_id"],
        "artist_name": result["artist_name"],
        "investment": result["investment"],
        "start_week": plan["start_week"],
        "end_week": result["end_week"],
        "weeks_elapsed": weeks_elapsed,
        "duration": result["allocation"]["weeks"],
        "initial_listeners": result["initial_listeners"],
        "current_listeners": weeks[-1]["listeners"] if weeks else result["initial_listeners"],
        "revenue_to_date": active_campaign_revenue(result, weeks_elapsed),
        "weekly_results": weeks,
        "allocation": result["allocation"],
    }


def season_progress(label, *, closing=False):
    season_index, weeks_completed = divmod(label["game_week"] - 1, SEASON_WEEKS)
    best_growth = max(
        (growth_percent(label["season_listeners"][artist["id"]], artist["monthly_listeners"])
         for artist in label["signed_artists"]),
        default=0,
    )
    goals = [
        {"key": key, "actual": value, "target": target, "met": value >= target}
        for key, value, target in (
            ("artist_growth", best_growth, 20),
            ("reputation", label["reputation"], 65),
            ("cash_reserve", label["available_budget"], 70_000),
        )
    ]
    return {
        "number": season_index + 1,
        "start_week": season_index * SEASON_WEEKS + 1,
        "end_week": (season_index + 1) * SEASON_WEEKS,
        "weeks_completed": SEASON_WEEKS if closing else weeks_completed,
        "goals_met": sum(goal["met"] for goal in goals),
        "goals": goals,
    }


def advance_week(label):
    played_week = label["game_week"]
    roster = {artist["id"]: artist for artist in label["signed_artists"]}
    still_active = []
    completed = []
    revenue_earned = 0
    for plan in label["active_campaigns"]:
        result = plan["result"]
        elapsed = plan["weeks_elapsed"]
        revenue_earned += active_campaign_revenue(result, elapsed + 1) - active_campaign_revenue(result, elapsed)
        roster[result["artist_id"]]["monthly_listeners"] = result["weekly_results"][elapsed]["listeners"]
        plan["weeks_elapsed"] += 1
        if played_week == result["end_week"]:
            finish_campaign(label, result)
            completed.append(result)
        else:
            still_active.append(plan)

    label["active_campaigns"] = still_active
    credit_revenue(label, revenue_earned)
    completed_season = None
    if played_week % SEASON_WEEKS == 0:
        completed_season = season_progress(label, closing=True)
        label["season_history"].append(completed_season)
        label["season_listeners"] = {artist_id: artist["monthly_listeners"] for artist_id, artist in roster.items()}
    label["game_week"] += 1
    update_totals(label)
    return {
        "played_week": played_week,
        "revenue_earned": revenue_earned,
        "completed_campaigns": completed,
        "completed_season": completed_season,
    }


def artist_finances(label):
    rows = {
        artist["id"]: {
            "artist_id": artist["id"],
            "name": artist["name"],
            "signing_cost": artist["signing_cost"],
            "marketing_investment": 0,
            "total_revenue": 0,
            "completed_campaigns": 0,
            "active_campaigns": 0,
        }
        for artist in label["signed_artists"]
    }
    for campaign in label["campaign_history"]:
        row = rows[campaign["artist_id"]]
        row["marketing_investment"] += campaign["investment"]
        row["total_revenue"] += campaign["total_revenue"]
        row["completed_campaigns"] += 1
    for plan in label["active_campaigns"]:
        campaign = plan["result"]
        row = rows[campaign["artist_id"]]
        row["marketing_investment"] += campaign["investment"]
        row["total_revenue"] += active_campaign_revenue(campaign, plan["weeks_elapsed"])
        row["active_campaigns"] += 1
    for row in rows.values():
        row["profit"] = row["total_revenue"] - row["marketing_investment"] - row["signing_cost"]
        row["remaining_to_recoup"] = max(0, -row["profit"])
    return list(rows.values())


def label_view(label):
    view = {key: value for key, value in label.items() if key != "season_listeners"}
    view["active_campaigns"] = [campaign_progress(plan) for plan in label["active_campaigns"]]
    view["season"] = season_progress(label)
    view["artist_finances"] = artist_finances(label)
    return view
