
from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat, StrictFloat, StrictInt, StringConstraints


ArtistID = Annotated[str, StringConstraints(min_length=1, max_length=128)]
CampaignNote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]
ChannelBudget = Annotated[int, Field(strict=True, ge=0, le=100_000)]
Metric = Annotated[StrictInt | StrictFloat, Field(ge=0, le=100)]
MAX_LISTENERS = 1_000_000_000
MAX_SAFE_INTEGER = 2**53 - 1
SafeInteger = Annotated[int, Field(strict=True, ge=-MAX_SAFE_INTEGER, le=MAX_SAFE_INTEGER)]
NonNegativeMoney = Annotated[SafeInteger, Field(ge=0)]


class SignArtistRequest(BaseModel):
    artist_id: ArtistID


class CampaignAllocation(SignArtistRequest):
    social_media: ChannelBudget = 0
    playlist_promotion: ChannelBudget = 0
    influencer_marketing: ChannelBudget = 0
    live_events: ChannelBudget = 0

    weeks: int = Field(default=12, strict=True, ge=1, le=12)
    @property
    def channel_budgets(self):
        return (
            self.social_media,
            self.playlist_promotion,
            self.influencer_marketing,
            self.live_events,
        )

    @property
    def investment(self):
        return sum(self.channel_budgets)


class CampaignRequest(CampaignAllocation):
    seed: SafeInteger | None = None
    objective: CampaignNote | None = None
    concept: CampaignNote | None = None


class CompareCampaignsRequest(BaseModel):
    plan_a: CampaignAllocation
    plan_b: CampaignAllocation
    seed: SafeInteger = 42


class ForecastRange(BaseModel):
    low: FiniteFloat
    median: FiniteFloat
    high: FiniteFloat


class CampaignForecast(BaseModel):
    allocation: CampaignAllocation
    listener_growth_percent: ForecastRange
    profit: ForecastRange
    reputation_change: ForecastRange
    profit_chance_percent: FiniteFloat


class ComparisonResponse(BaseModel):
    samples: int
    investment: NonNegativeMoney
    seed: SafeInteger
    plan_a: CampaignForecast
    plan_b: CampaignForecast


class ArtistMetrics(BaseModel):
    momentum: Metric
    acceleration: Metric
    consistency: Metric
    platform_diversity: Metric
    audience_fit: Metric
    saturation_risk: Metric


class Artist(BaseModel):
    id: ArtistID
    name: str = Field(min_length=1)
    genre: str = Field(min_length=1)
    country: str = Field(min_length=1)
    monthly_listeners: int = Field(strict=True, ge=0, le=MAX_LISTENERS)
    signing_cost: NonNegativeMoney
    metrics: ArtistMetrics
    breakout_score: Metric
    data_source: Literal["fictional_demo", "external_catalog"] | None = None


class SignedArtist(Artist):
    signing_listeners: int = Field(strict=True, ge=0, le=MAX_LISTENERS)


class WeeklyResult(BaseModel):
    week: int
    listeners: int
    streams: int
    growth_percent: FiniteFloat


class CampaignResult(BaseModel):
    campaign_id: int = Field(ge=1)
    simulation_version: int | None = None
    artist_id: ArtistID
    artist_name: str
    investment: int = Field(ge=1)
    initial_listeners: int = Field(ge=0)
    final_listeners: int = Field(ge=0)
    listener_growth_percent: FiniteFloat
    total_streams: int = Field(ge=0)
    streaming_revenue: int = Field(ge=0)
    event_revenue: int = Field(ge=0)
    sponsorship_revenue: int = Field(ge=0)
    total_revenue: int = Field(ge=0)
    profit: int
    roi: FiniteFloat
    reputation_change: int
    weekly_results: list[WeeklyResult]
    allocation: CampaignRequest
    start_week: int | None = None
    end_week: int | None = None


GameWeek = Annotated[SafeInteger, Field(ge=1)]


class AdvanceWeekRequest(BaseModel):
    expected_week: GameWeek


class ActiveCampaignPlan(BaseModel):
    start_week: GameWeek
    weeks_elapsed: int = Field(strict=True, ge=0, le=11)
    result: CampaignResult


class ActiveCampaign(BaseModel):
    campaign_id: int
    artist_id: ArtistID
    artist_name: str
    investment: NonNegativeMoney
    start_week: GameWeek
    end_week: GameWeek
    weeks_elapsed: int
    duration: int
    initial_listeners: int
    current_listeners: int
    revenue_to_date: NonNegativeMoney
    weekly_results: list[WeeklyResult]
    allocation: CampaignRequest


class ArtistFinances(BaseModel):
    artist_id: ArtistID
    name: str
    signing_cost: NonNegativeMoney
    marketing_investment: NonNegativeMoney
    total_revenue: NonNegativeMoney
    profit: SafeInteger
    remaining_to_recoup: NonNegativeMoney
    completed_campaigns: int
    active_campaigns: int


class SeasonGoal(BaseModel):
    key: Literal["artist_growth", "reputation", "cash_reserve"]
    actual: FiniteFloat
    target: FiniteFloat
    met: bool


class SeasonProgress(BaseModel):
    number: int
    start_week: GameWeek
    end_week: GameWeek
    weeks_completed: int
    goals_met: int
    goals: list[SeasonGoal]


class LabelLedger(BaseModel):
    name: str
    initial_budget: Annotated[SafeInteger, Field(gt=0)]
    available_budget: NonNegativeMoney
    reputation: int = Field(strict=True, ge=0, le=100)
    signed_artists: list[SignedArtist]
    total_revenue: NonNegativeMoney
    total_expenses: NonNegativeMoney
    total_profit: SafeInteger
    score: int = Field(strict=True, ge=0)
    campaign_history: list[CampaignResult]
    game_week: GameWeek
    season_history: list[SeasonProgress]


class SavedLabel(LabelLedger):
    active_campaigns: list[ActiveCampaignPlan]
    season_listeners: dict[ArtistID, Annotated[StrictInt, Field(ge=0, le=MAX_LISTENERS)]]


class LabelState(LabelLedger):
    active_campaigns: list[ActiveCampaign]
    season: SeasonProgress
    artist_finances: list[ArtistFinances]


class LabelResponse(BaseModel):
    message: str
    label: LabelState


class SignResponse(LabelResponse):
    artist: SignedArtist


class LaunchResponse(LabelResponse):
    result: CampaignResult


class ScheduleResponse(LabelResponse):
    campaign: ActiveCampaign


class AdvanceWeekResponse(LabelResponse):
    played_week: GameWeek
    revenue_earned: NonNegativeMoney
    completed_campaigns: list[CampaignResult]
    completed_season: SeasonProgress | None


class LeaderboardEntry(BaseModel):
    name: str
    score: int
    reputation: int
    profit: int
    signed_artists: int


class ArenaEntry(LeaderboardEntry):
    rank: int
    simulated: bool
