"""Print the sandbox accounts this key can see (name, id, equity). Never prints the key."""
import live

key, _ = live.load_key(True)
api = live.guard.Api(key, live.guard.SANDBOX_API if key.startswith("fp_test_") else live.guard.LIVE_API)
for a in api.accounts():
    print(f"{str(a.get('name') or a.get('label') or ''):30s} {a.get('id')}  equity {a.get('equity') or a.get('balance')}")
