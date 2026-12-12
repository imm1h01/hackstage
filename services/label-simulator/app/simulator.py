import math
import random

from app.models import MAX_LISTENERS, CampaignRequest


STARTING_BUDGET = 100_000
STARTING_REPUTATION = 50
SIMULATION_VERSION = 2
STREAM_REVENUE_RATE = 0.0035


def create_label():
    return {
        "name": "VYBE Records",
        "initial_budget": STARTING_BUDGET,
        "available_budget": STARTING_BUDGET,
        "reputation": STARTING_REPUTATION,
        "signed_artists": [],
        "total_revenue": 0,
        "total_expenses": 0,
        "total_profit": 0,
        "score": 0,
        "campaign_history": [],
        "game_week": 1,
        "active_campaigns": [],
        "season_listeners": {},
        "season_history": [],
    }


def clamp(value, lower, upper):
    return max(lower, min(upper, value))


def calculate_score(label):
    signing_costs = sum(artist["signing_cost"] for artist in label["signed_artists"])
    investment = label["total_expenses"] - signing_costs
    if not investment:
        return 0

    baseline = sum(
        artist.get("signing_listeners", artist["monthly_listeners"]) for artist in label["signed_artists"]
    )
    gained = sum(
        max(0, artist["monthly_listeners"] - artist.get("signing_listeners", artist["monthly_listeners"]))
        for artist in label["signed_artists"]
    )
    return_ratio = (label["total_revenue"] - investment) / investment

    finance = clamp(label["total_profit"] / 2_000, -20, 20)
    growth = 25 * clamp(2 * gained / max(20_000, baseline), 0, 1)
    reputation = 20 * clamp((label["reputation"] - 40) / 60, 0, 1)
    efficiency = 20 * clamp((return_ratio + 1) / 1.5, 0, 1)
    reserves = 15 * clamp(label["available_budget"] / label["initial_budget"], 0, 1)
    return clamp(round(finance + growth + reputation + efficiency + reserves), 0, 100)


def growth_percent(before, after):
    return round((after - before) / before * 100, 2) if before else 0.0


def simulate_campaign(artist, campaign: CampaignRequest, reputation):
    metrics = artist["metrics"]
    momentum = metrics["momentum"] / 100
    acceleration = metrics["acceleration"] / 100
    consistency = metrics["consistency"] / 100
    diversity = metrics["platform_diversity"] / 100
    audience_fit = metrics["audience_fit"] / 100
    saturation = metrics["saturation_risk"] / 100
    breakout = artist["breakout_score"] / 100
    investment = campaign.investment
    if investment <= 0:
        raise ValueError("Campaign investment must be positive")

    initial = artist["monthly_listeners"]
    baseline = artist.get("signing_listeners", initial)
    audience_scale = max(20_000, baseline)
    # Reach is finite across campaigns and anchored to the signing audience.
    audience_cap = min(MAX_LISTENERS, baseline + round(0.85 * baseline + 15_000))
    remaining = max(0, audience_cap - initial)
    headroom = remaining / max(1, audience_cap - baseline)
    headroom = clamp(headroom, 0, 1)

    budgets = campaign.channel_budgets
    channel_fits = (momentum, diversity, acceleration, audience_fit)
    channel_scale = 3_000 + 0.025 * audience_scale
    effective_spend = sum(
        channel_scale * math.log1p(spend / channel_scale) * (0.55 + 0.90 * fit)
        for spend, fit in zip(budgets, channel_fits)
    )
    # A token allocation earns almost no diversification benefit.
    balance = 1 - sum((spend / investment) ** 2 for spend in budgets)
    duration = math.sqrt(campaign.weeks / 12)
    artist_quality = 0.55 + 0.15 * momentum + 0.10 * acceleration + 0.20 * breakout
    market_rng = random.Random(campaign.seed)
    market = market_rng.uniform(0.88, 1.12)
    projected_gain = (
        3.2 * effective_spend * artist_quality * (0.85 + 0.15 * consistency)
        * (1 - 0.55 * saturation) * (0.80 + 0.004 * reputation)
        * (1 + 0.18 * balance) * (0.75 + 0.25 * duration) * market * headroom
    )
    target_gain = min(remaining, round(projected_gain))

    volatility = 0.30 * (1 - consistency)
    weekly_weights = [
        market_rng.uniform(1 - volatility, 1 + volatility) / math.sqrt(week)
        for week in range(1, campaign.weeks + 1)
    ]
    weight_total = sum(weekly_weights)
    cumulative_weight = 0.0
    listeners = initial
    weekly_results = []
    for week, weight in enumerate(weekly_weights, start=1):
        cumulative_weight += weight
        gained = round(target_gain * cumulative_weight / weight_total)
        current = initial + gained
        weekly_results.append({
            "week": week,
            "listeners": current,
            "streams": round(0.45 * gained),
            "growth_percent": growth_percent(listeners, current),
        })
        listeners = current

    total_streams = sum(row["streams"] for row in weekly_results)
    streaming_revenue = round(STREAM_REVENUE_RATE * total_streams)
    event_budget = campaign.live_events
    influencer_budget = campaign.influencer_marketing
    fatigue = 0.45 + 0.55 * headroom
    event_revenue = round(
        event_budget * (0.20 + 3.10 * audience_fit * breakout)
        * (event_budget / (event_budget + 175))
        / (1 + event_budget / (3_000 + 0.08 * audience_scale))
        * (1 - 0.35 * saturation) * (0.65 + 0.35 * duration) * market * fatigue
    )
    sponsorship_revenue = round(
        influencer_budget * (0.14 + 0.68 * momentum * breakout)
        * (influencer_budget / (influencer_budget + 125))
        / (1 + influencer_budget / (2_500 + 0.05 * audience_scale))
        * (1 - 0.30 * saturation) * market * fatigue
    )
    revenue = streaming_revenue + event_revenue + sponsorship_revenue
    profit = revenue - investment
    return_ratio = profit / investment

    exposure = investment / (investment + 2_500)
    reputation_delta = round(
        65 * (listeners - initial) / max(20_000, initial)
        + exposure * (4 * clamp(return_ratio, -1, 1) - 3 * saturation + 2 * balance)
    )
    reputation_after = clamp(reputation + clamp(reputation_delta, -10, 15), 0, 100)

    return {
        "simulation_version": SIMULATION_VERSION,
        "artist_id": artist["id"],
        "artist_name": artist["name"],
        "investment": investment,
        "initial_listeners": initial,
        "final_listeners": listeners,
        "listener_growth_percent": growth_percent(initial, listeners),
        "total_streams": total_streams,
        "streaming_revenue": streaming_revenue,
        "event_revenue": event_revenue,
        "sponsorship_revenue": sponsorship_revenue,
        "total_revenue": revenue,
        "profit": profit,
        "roi": round(return_ratio * 100, 2),
        "reputation_change": reputation_after - reputation,
        "weekly_results": weekly_results,
    }
