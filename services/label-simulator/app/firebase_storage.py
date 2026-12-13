import json
from urllib.parse import urlsplit
from uuid import uuid4

import firebase_admin
from firebase_admin import credentials, db, exceptions
from google.auth.exceptions import GoogleAuthError

from app.simulator import create_label
from app.storage import StorageError, _read_saved_label, _reject_constant, _validate_label


def firebase_saves(database_url, key_json, environment):
    missing = [
        name
        for name, value in (
            ("NEXT_PUBLIC_FIREBASE_DATABASE_URL (or VYBE_SIMULATOR_FIREBASE_DATABASE_URL)", database_url),
            ("VYBE_SIMULATOR_FIREBASE_CREDENTIALS or VYBE_CHARTS_FIREBASE_CREDENTIALS", key_json),
        )
        if not value
    ]
    if missing:
        raise StorageError(
            "Label Simulator: set " + " and ".join(missing) + " for the label-simulator service, then redeploy."
        )
    try:
        url = urlsplit(database_url)
        if (
            url.scheme != "https"
            or not (url.hostname or "").endswith((".firebaseio.com", ".firebasedatabase.app"))
            or url.username or url.password or url.port is not None
            or url.path not in ("", "/") or url.query or url.fragment
        ):
            raise ValueError("Invalid Firebase Realtime Database URL")
        credential = credentials.Certificate(json.loads(key_json))
        app = firebase_admin.initialize_app(
            credential,
            {
                "databaseURL": database_url,
                "databaseAuthVariableOverride": {"uid": f"vybe-label-simulator-{environment}"},
                "httpTimeout": 7,
            },
            name=f"label-simulator-{uuid4().hex}",
        )
        return db.reference(f"/labelSimulator/{environment}", app=app)
    except (ValueError, TypeError, GoogleAuthError) as exc:
        raise StorageError("Label Simulator Firebase configuration is invalid.") from exc


def _decode(raw):
    if raw is None:
        return create_label()
    try:
        label = json.loads(raw, parse_constant=_reject_constant)
    except (ValueError, TypeError, RecursionError) as exc:
        raise StorageError("Saved game is invalid. Restore a backup before continuing.") from exc
    return _read_saved_label(label)


class FirebaseLabelStore:
    def __init__(self, reference):
        self.reference = reference

    def read(self):
        try:
            return _decode(self.reference.get())
        except (exceptions.PermissionDeniedError, exceptions.UnauthenticatedError) as exc:
            raise StorageError("Firebase denied access to Label Simulator saves. Publish the labelSimulator rules in the configured database and verify the service account.") from exc
        except (exceptions.FirebaseError, GoogleAuthError) as exc:
            raise StorageError("Could not read the Label Simulator save from Firebase.") from exc

    def update(self, change):
        result = None

        def apply(raw):
            nonlocal result
            label = _decode(raw)
            result = change(label)
            try:
                _validate_label(label)
                # RTDB drops empty arrays and objects stored as nodes. The game expects them.
                return json.dumps(label, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            except (ValueError, TypeError, RecursionError) as exc:
                raise StorageError("Could not save the game. Your previous save is intact.") from exc

        try:
            self.reference.transaction(apply)
        except db.TransactionAbortedError as exc:
            raise StorageError("The saved game changed too often. Refresh the game and retry.") from exc
        except (exceptions.PermissionDeniedError, exceptions.UnauthenticatedError) as exc:
            raise StorageError("Firebase denied access to Label Simulator saves. Publish the labelSimulator rules in the configured database and verify the service account.") from exc
        except (exceptions.FirebaseError, GoogleAuthError) as exc:
            raise StorageError("Could not save to Firebase. Refresh the game before retrying.") from exc
        return result
