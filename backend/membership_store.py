
"""membership_store.py
Simple JSON-backed membership store.

Functions:
- add_member(email, expiry_iso, name=None): add or update a member entry
- get_member(email): return member dict or None
- remove_member(email): remove a member
- list_members(): return list of all member dicts

Usage example:
>>> from membership_store import add_member, get_member
>>> add_member('user@example.com', '2026-12-31T23:59:59', name='Alice')
>>> get_member('user@example.com')
"""
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any

STORE_PATH = Path(__file__).parent / "members.json"

def _read_store() -> Dict[str, Any]:
    if not STORE_PATH.exists():
        return {}
    try:
        with STORE_PATH.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def _write_store(data: Dict[str, Any]) -> None:
    # atomic write
    tmp = STORE_PATH.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(STORE_PATH)

def normalize_email(email: str) -> str:
    return email.strip().lower()

def add_member(email: str, expiry_iso: str, name: Optional[str]=None, note: Optional[str]=None) -> Dict[str, Any]:
    """Add or update a member. expiry_iso should be an ISO-8601 string."""
    key = normalize_email(email)
    data = _read_store()
    entry = data.get(key, {})
    entry.update({
        "email": key,
        "expiry": expiry_iso,
        "name": name or entry.get('name'),
        "note": note or entry.get('note'),
        "updated_at": datetime.utcnow().isoformat()
    })
    data[key] = entry
    _write_store(data)
    return entry

def get_member(email: str):
    key = normalize_email(email)
    data = _read_store()
    return data.get(key)

def remove_member(email: str) -> bool:
    key = normalize_email(email)
    data = _read_store()
    if key in data:
        del data[key]
        _write_store(data)
        return True
    return False

def list_members():
    data = _read_store()
    return list(data.values())

# convenience for CLI testing
if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["list","get","add","remove"])
    p.add_argument("email", nargs='?')
    p.add_argument("expiry", nargs='?')
    p.add_argument("--name", default=None)
    args = p.parse_args()
    if args.cmd == 'list':
        print(list_members())
    elif args.cmd == 'get' and args.email:
        print(get_member(args.email))
    elif args.cmd == 'add' and args.email and args.expiry:
        print(add_member(args.email, args.expiry, name=args.name))
    elif args.cmd == 'remove' and args.email:
        print(remove_member(args.email))
    else:
        print('invalid usage')
