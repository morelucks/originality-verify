import hashlib
import json

from .models import AuditEntry, utcnow


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def entry_hash(prev_hash: str, ts, actor: str, action: str, payload: dict) -> str:
    material = prev_hash + "|" + str(ts) + "|" + actor + "|" + action + "|" + _canonical(payload)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


GENESIS = "0" * 64


def append_audit(db, actor: str, action: str, payload: dict) -> AuditEntry:
    """Append a hash-chained entry. Each entry's hash covers the previous entry's hash."""
    last = db.query(AuditEntry).order_by(AuditEntry.id.desc()).first()
    prev = last.entry_hash if last else GENESIS
    ts = utcnow()
    e = AuditEntry(
        ts=ts,
        actor=actor,
        action=action,
        payload=payload,
        prev_hash=prev,
        entry_hash=entry_hash(prev, ts, actor, action, payload),
    )
    db.add(e)
    db.commit()
    return e


def verify_chain(db) -> tuple[bool, int]:
    """Recompute the whole chain. Returns (valid, checked_entries)."""
    prev = GENESIS
    count = 0
    for e in db.query(AuditEntry).order_by(AuditEntry.id.asc()):
        if e.prev_hash != prev or e.entry_hash != entry_hash(prev, e.ts, e.actor, e.action, e.payload):
            return False, count
        prev = e.entry_hash
        count += 1
    return True, count
