import hmac
import os
import re
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter

from app.firebase_storage import FirebaseLabelStore, firebase_saves
from app.game import (
    advance_week,
    compare_campaigns,
    credit_revenue,
    finish_campaign,
    label_view,
    prepare_campaign,
    schedule_campaign,
    update_totals,
)
from app.models import (
    AdvanceWeekRequest,
    AdvanceWeekResponse,
    Artist,
    CompareCampaignsRequest,
    ComparisonResponse,
    CampaignRequest,
    CampaignResult,
    LabelResponse,
    LabelState,
    LaunchResponse,
    LeaderboardEntry,
    ScheduleResponse,
    SignArtistRequest,
    SignResponse,
)
from app.simulator import create_label
from app.storage import LabelStore, StorageError


BASE_DIR = Path(__file__).resolve().parent.parent
ARTISTS_FILE = BASE_DIR / "data" / "artists.json"
VERSION = "3.2.0"
ARTIST_LIST = TypeAdapter(list[Artist])


def create_app(
    *,
    state_path: Path | None = None,
    artists_path: Path | None = None,
    cors_origins: list[str] | None = None,
):
    gateway_token = os.environ.get("LABEL_SIMULATOR_TOKEN", "").strip()
    player_saves = Path(os.environ.get("VYBE_SIMULATOR_DATA_DIR") or BASE_DIR / ".progress")
    vercel = os.environ.get("VERCEL") == "1"
    environment = os.environ.get("VERCEL_ENV", "") if vercel else "development"
    if environment not in {"development", "preview", "production"}:
        environment = "production"
    # The chart collector's key works too: the database rules still limit the simulator to labelSimulator/.
    firebase_key = (
        os.environ.get("VYBE_SIMULATOR_FIREBASE_CREDENTIALS", "").strip()
        or os.environ.get("VYBE_CHARTS_FIREBASE_CREDENTIALS", "").strip()
    )
    firebase_url = os.environ.get("VYBE_SIMULATOR_FIREBASE_DATABASE_URL", "").strip()
    firebase_root = None
    storage_problem = None
    if state_path is None and (firebase_key or firebase_url or (vercel and environment != "development")):
        database_url = firebase_url or os.environ.get("NEXT_PUBLIC_FIREBASE_DATABASE_URL", "").strip()
        try:
            firebase_root = firebase_saves(database_url, firebase_key, environment)
        except StorageError as exc:
            storage_problem = str(exc)

    def get_store(request: Request):
        if state_path is not None:
            return LabelStore(state_path)
        if not gateway_token:
            raise HTTPException(
                503,
                "Label Simulator: LABEL_SIMULATOR_TOKEN is not set for the label-simulator service. "
                "Use the same value as the app service, then redeploy.",
            )
        supplied = request.headers.get("x-vybe-gateway", "")
        if not hmac.compare_digest(supplied.encode(), gateway_token.encode()):
            raise HTTPException(401, "Simulator gateway authentication required")
        player = request.headers.get("x-vybe-player", "")
        if not re.fullmatch(r"[a-f0-9]{64}", player):
            raise HTTPException(400, "A valid player scope is required")
        if storage_problem:
            raise StorageError(storage_problem)
        if firebase_root is not None:
            return FirebaseLabelStore(firebase_root.child(player))
        return LabelStore(player_saves / f"{player}.json")
    catalog_path = (artists_path or Path(os.environ.get("VYBE_ARTISTS_FILE") or ARTISTS_FILE)).resolve()
    catalog_source = "fictional_demo" if catalog_path == ARTISTS_FILE else "external_catalog"
    if cors_origins is None:
        cors_origins = [
            origin.strip().rstrip("/")
            for origin in os.environ.get("VYBE_CORS_ORIGINS", "").split(",")
            if origin.strip()
        ]

    api = FastAPI(
        title="VYBE Label Simulator",
        description="Music industry simulation engine",
        version=VERSION,
    )
    api.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    def load_artists():
        try:
            artists = ARTIST_LIST.validate_json(catalog_path.read_bytes())
            if len({artist.id for artist in artists}) != len(artists):
                raise ValueError("Duplicate artist IDs")
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Artist catalog is unavailable or invalid") from exc
        return [
            {**artist.model_dump(exclude_none=True), "data_source": artist.data_source or catalog_source}
            for artist in artists
        ]

    def find_artist(artist_id):
        for artist in load_artists():
            if artist["id"] == artist_id:
                return artist
        raise HTTPException(404, "Artist not found")

    def check_origin(request: Request):
        origin = request.headers.get("origin")
        same_origin = str(request.base_url).rstrip("/")
        if origin and origin != same_origin and origin not in cors_origins and "*" not in cors_origins:
            raise HTTPException(403, "This browser origin is not allowed to change the game")

    write_dependencies = [Depends(check_origin)]

    @api.exception_handler(StorageError)
    async def storage_error(_request: Request, exc: StorageError):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @api.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        # Return field errors without echoing input that may not be valid JSON (e.g. NaN).
        errors = [
            {key: error[key] for key in ("loc", "msg", "type")}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": errors})

    @api.get("/")
    def home():
        return {"service": "VYBE Label Simulator", "status": "online", "version": VERSION}

    @api.get("/api/health")
    def health(store: LabelStore = Depends(get_store)):
        store.read()
        return {"status": "healthy", "port": 8001, "persistent_storage": True}

    @api.get("/api/artists", response_model=list[Artist])
    def get_artists():
        return load_artists()

    @api.get("/api/artists/{artist_id}", response_model=Artist)
    def get_artist(artist_id: str):
        return find_artist(artist_id)

    @api.get("/api/label", response_model=LabelState, response_model_exclude_unset=True)
    def get_label(store: LabelStore = Depends(get_store)):
        return label_view(store.read())

    def sign_snapshot(artist, store):
        artist = {**artist, "signing_listeners": artist["monthly_listeners"]}

        def sign(label):
            if any(entry["id"] == artist["id"] for entry in label["signed_artists"]):
                raise HTTPException(400, "Artist already signed")
            cost = artist["signing_cost"]
            if cost > label["available_budget"]:
                raise HTTPException(400, "Insufficient budget")

            label["available_budget"] -= cost
            label["total_expenses"] += cost
            label["signed_artists"].append(artist)
            label["season_listeners"][artist["id"]] = artist["monthly_listeners"]
            update_totals(label)
            return {"message": "Artist signed successfully", "artist": artist, "label": label_view(label)}

        return store.update(sign)

    @api.post(
        "/api/label/sign", response_model=SignResponse, response_model_exclude_unset=True,
        dependencies=write_dependencies,
    )
    def sign_artist(request: SignArtistRequest, store: LabelStore = Depends(get_store)):
        return sign_snapshot(find_artist(request.artist_id), store)

    @api.post(
        "/api/label/sign-intelligence", response_model=SignResponse, response_model_exclude_unset=True,
        dependencies=write_dependencies,
    )
    def sign_intelligence_artist(artist: Artist, store: LabelStore = Depends(get_store)):
        existing = next((entry for entry in load_artists() if entry["id"] == artist.id), None)
        if existing:
            return sign_snapshot(existing, store)
        return sign_snapshot(artist.model_dump(exclude_none=True), store)

    def eligible_artist(label, request):
        artist = next(
            (artist for artist in label["signed_artists"] if artist["id"] == request.artist_id),
            None,
        )
        if artist is None:
            raise HTTPException(400, "Sign the artist before launching a campaign")
        if request.investment == 0:
            raise HTTPException(400, "Campaign budget must be greater than zero")
        if request.investment > label["available_budget"]:
            raise HTTPException(400, "Insufficient campaign budget")
        if any(plan["result"]["artist_id"] == request.artist_id for plan in label["active_campaigns"]):
            raise HTTPException(409, "This artist already has an active campaign")
        return artist

    @api.post("/api/campaigns/compare", response_model=ComparisonResponse)
    def compare(request: CompareCampaignsRequest, store: LabelStore = Depends(get_store)):
        first, second = request.plan_a, request.plan_b
        if first.artist_id != second.artist_id:
            raise HTTPException(400, "Both plans must use the same artist")
        if first.investment != second.investment:
            raise HTTPException(400, "Both plans must use the same total budget")
        label = store.read()
        artist = eligible_artist(label, first)
        return compare_campaigns(artist, label["reputation"], request)

    @api.post(
        "/api/campaigns/schedule", response_model=ScheduleResponse, response_model_exclude_unset=True,
        dependencies=write_dependencies,
    )
    def schedule(request: CampaignRequest, store: LabelStore = Depends(get_store)):
        def apply(label):
            artist = eligible_artist(label, request)
            campaign = schedule_campaign(label, artist, request)
            return {"message": "Campaign scheduled", "campaign": campaign, "label": label_view(label)}

        return store.update(apply)

    @api.post(
        "/api/game/advance", response_model=AdvanceWeekResponse, response_model_exclude_unset=True,
        dependencies=write_dependencies,
    )
    def advance(request: AdvanceWeekRequest, store: LabelStore = Depends(get_store)):
        def apply(label):
            if request.expected_week != label["game_week"]:
                raise HTTPException(409, "The game week has changed. Refresh before advancing.")
            outcome = advance_week(label)
            return {"message": "Game week completed", **outcome, "label": label_view(label)}

        return store.update(apply)

    @api.post(
        "/api/campaigns/launch", response_model=LaunchResponse, response_model_exclude_unset=True,
        dependencies=write_dependencies,
    )
    def launch_campaign(request: CampaignRequest, store: LabelStore = Depends(get_store)):
        def apply(label):
            artist = eligible_artist(label, request)
            result = prepare_campaign(label, artist, request)
            credit_revenue(label, result["total_revenue"])
            artist["monthly_listeners"] = result["final_listeners"]
            finish_campaign(label, result)
            update_totals(label)
            return {"message": "Campaign completed successfully", "result": result, "label": label_view(label)}

        return store.update(apply)

    @api.get(
        "/api/campaigns/history",
        response_model=list[CampaignResult],
        response_model_exclude_unset=True,
    )
    def campaign_history(store: LabelStore = Depends(get_store)):
        return store.read()["campaign_history"]

    @api.get("/api/leaderboard", response_model=list[LeaderboardEntry])
    def leaderboard(store: LabelStore = Depends(get_store)):
        label = store.read()
        return [
            {
                "name": label["name"],
                "score": label["score"],
                "reputation": label["reputation"],
                "profit": label["total_profit"],
                "signed_artists": len(label["signed_artists"]),
            }
        ]

    @api.post(
        "/api/label/reset", response_model=LabelResponse, dependencies=write_dependencies,
    )
    def reset_label(store: LabelStore = Depends(get_store)):
        def apply(label):
            label.clear()
            label.update(create_label())
            return {"message": "Game reset successfully", "label": label_view(label)}

        return store.update(apply)

    return api


app = create_app()
