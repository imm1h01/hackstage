import json
import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock

import psycopg
from psycopg.types.json import Jsonb

from app.game import SEASON_WEEKS, active_campaign_revenue
from app.models import SavedLabel
from app.simulator import create_label

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class StorageError(Exception):
    pass


def _reject_constant(value):
    raise ValueError(f"{value} is outside the JSON number format")


def _upgrade_label(label):
    """Derive each legacy roster entry's signing audience from its earliest saved result."""
    first_audiences = {}
    for campaign in label["campaign_history"]:
        first_audiences.setdefault(campaign["artist_id"], campaign["initial_listeners"])
    for artist in label["signed_artists"]:
        artist.setdefault(
            "signing_listeners", first_audiences.get(artist["id"], artist["monthly_listeners"])
        )
    label.setdefault("game_week", 1)
    label.setdefault("active_campaigns", [])
    label.setdefault("season_history", [])
    label.setdefault("season_listeners", {
        artist["id"]: artist["monthly_listeners"] for artist in label["signed_artists"]
    })


def _validate_label(label):
    state = SavedLabel.model_validate(label)
    if (
        state.total_profit != state.total_revenue - state.total_expenses
        or state.available_budget != state.initial_budget + state.total_profit
    ):
        raise ValueError("Inconsistent label balances")
    roster = {artist.id: artist for artist in state.signed_artists}
    history = state.campaign_history
    active = state.active_campaigns
    if len(roster) != len(state.signed_artists):
        raise ValueError("Duplicate artists in the saved roster")
    if (
        len(state.season_history) != (state.game_week - 1) // SEASON_WEEKS
        or state.season_listeners.keys() != roster.keys()
    ):
        raise ValueError("Inconsistent season state")
    if any(campaign.artist_id not in roster for campaign in history):
        raise ValueError("Completed campaign is missing its artist")

    active_artists = set()
    active_revenue = 0
    for plan, raw_plan in zip(active, label["active_campaigns"]):
        result = plan.result
        elapsed = plan.weeks_elapsed
        current_listeners = result.weekly_results[elapsed - 1].listeners if elapsed else result.initial_listeners
        if (
            result.artist_id not in roster
            or result.artist_id in active_artists
            or result.allocation.artist_id != result.artist_id
            or result.allocation.investment != result.investment
            or elapsed >= result.allocation.weeks
            or elapsed != state.game_week - plan.start_week
            or result.start_week != plan.start_week
            or result.end_week != plan.start_week + result.allocation.weeks - 1
            or len(result.weekly_results) != result.allocation.weeks
            or current_listeners != roster[result.artist_id].monthly_listeners
        ):
            raise ValueError("Inconsistent active campaign")
        active_artists.add(result.artist_id)
        active_revenue += active_campaign_revenue(raw_plan["result"], elapsed)

    campaign_ids = sorted([campaign.campaign_id for campaign in history] + [plan.result.campaign_id for plan in active])
    if (
        state.total_expenses != sum(artist.signing_cost for artist in roster.values())
        + sum(campaign.investment for campaign in history)
        + sum(plan.result.investment for plan in active)
        or state.total_revenue != active_revenue + sum(campaign.total_revenue for campaign in history)
        or any(campaign_id != index for index, campaign_id in enumerate(campaign_ids, start=1))
    ):
        raise ValueError("Inconsistent campaign ledger")


def _read_saved_label(label):
    try:
        _upgrade_label(label)
        _validate_label(label)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError) as exc:
        raise StorageError("Saved game is invalid. Restore a backup before continuing.") from exc
    return label


@lru_cache(maxsize=1)
def _ensure_postgres_table(dsn):
    with psycopg.connect(dsn, connect_timeout=5, prepare_threshold=None) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(183782133, 1)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vybe_label_saves (
                player_id text PRIMARY KEY,
                state jsonb NOT NULL
            )
        """)


class PostgresLabelStore:
    def __init__(self, dsn: str, player: str):
        self.dsn = dsn
        self.player = player

    @contextmanager
    def _connection(self):
        try:
            _ensure_postgres_table(self.dsn)
            with psycopg.connect(self.dsn, connect_timeout=5, prepare_threshold=None) as conn:
                yield conn
        except psycopg.Error as exc:
            raise StorageError("Could not access saved games. Try again or check the database connection.") from exc

    def read(self):
        with self._connection() as conn:
            row = conn.execute(
                "SELECT state FROM vybe_label_saves WHERE player_id = %s", (self.player,)
            ).fetchone()
            return _read_saved_label(row[0]) if row else create_label()

    @contextmanager
    def edit(self):
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO vybe_label_saves (player_id, state) VALUES (%s, %s) "
                "ON CONFLICT (player_id) DO NOTHING",
                (self.player, Jsonb(create_label())),
            )
            row = conn.execute(
                "SELECT state FROM vybe_label_saves WHERE player_id = %s FOR UPDATE",
                (self.player,),
            ).fetchone()
            label = _read_saved_label(row[0])
            yield label
            try:
                _validate_label(label)
                conn.execute(
                    "UPDATE vybe_label_saves SET state = %s WHERE player_id = %s",
                    (Jsonb(label), self.player),
                )
            except (ValueError, TypeError, RecursionError) as exc:
                raise StorageError("Could not save the game. Your previous save is intact.") from exc


class LabelStore:
    def __init__(self, path: Path):
        # Resolve aliases so that instances using the same save also use the same lock.
        self.path = path.resolve()
        self.lock_path = self.path.with_name(f"{self.path.name}.lock")
        self.thread_lock = RLock()

    @contextmanager
    def _locked(self):
        with self.thread_lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                # Lock a separate, stable file because committing replaces the save.
                with self.lock_path.open("a+b") as lock_file:
                    if os.name == "nt":
                        lock_file.seek(0)
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
                    else:
                        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                    # Closing the lock file releases the lock, including on exceptions.
                    yield
            except OSError as exc:
                raise StorageError("Saved game is unavailable. Try again or check storage.") from exc

    def read(self):
        with self._locked():
            return self._load()

    @contextmanager
    def edit(self):
        with self._locked():
            label = self._load()
            yield label
            self._save(label)

    def _load(self):
        try:
            with self.path.open(encoding="utf-8") as file:
                label = json.load(file, parse_constant=_reject_constant)
        except FileNotFoundError:
            return create_label()
        except (ValueError, RecursionError) as exc:
            raise StorageError("Saved game is invalid. Restore a backup before continuing.") from exc

        return _read_saved_label(label)

    def _save(self, label):
        temporary_path = None
        try:
            _validate_label(label)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=f"{self.path.name}.", suffix=".tmp", delete=False,
            ) as file:
                temporary_path = Path(file.name)
                json.dump(label, file, indent=4, ensure_ascii=False, allow_nan=False)
                file.flush()
                os.fsync(file.fileno())
            temporary_path.replace(self.path)
        except (ValueError, TypeError, RecursionError) as exc:
            raise StorageError("Could not save the game. Your previous save is intact.") from exc
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
