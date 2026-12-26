"""Live deployment smoke test verifying /health, /api/check, headers, and /docs 404."""

from __future__ import annotations

import argparse
import sys
import time

import httpx


def run_smoke_test(base_url: str, *, timeout_seconds: float = 95.0) -> int:
    url = base_url.rstrip("/")
    deadline = time.monotonic() + timeout_seconds
    health_resp: httpx.Response | None = None

    print(f"Waiting for {url}/health (up to {timeout_seconds:.0f}s for free-tier wake-up)...")
    with httpx.Client(timeout=20.0) as client:
        while time.monotonic() < deadline:
            try:
                resp = client.get(f"{url}/health")
                if resp.status_code == 200:
                    health_resp = resp
                    break
            except httpx.HTTPError:
                pass
            time.sleep(3.0)

        if health_resp is None:
            print("FAIL: /health did not return 200 before timeout.", file=sys.stderr)
            return 1

        health_data = health_resp.json()
        if health_data.get("status") != "ok":
            print(f"FAIL: unexpected /health payload: {health_data}", file=sys.stderr)
            return 1
        print(f"PASS: /health ok (commit={health_data.get('commit')})")

        for header in (
            "content-security-policy",
            "strict-transport-security",
            "x-content-type-options",
            "referrer-policy",
        ):
            if header not in health_resp.headers:
                print(f"FAIL: missing required security header {header}", file=sys.stderr)
                return 1
        print("PASS: required security headers present")

        docs_resp = client.get(f"{url}/docs")
        if docs_resp.status_code != 404:
            print(
                f"FAIL: expected /docs to return 404, got {docs_resp.status_code}", file=sys.stderr
            )
            return 1
        print("PASS: /docs disabled (404)")

        libs_resp = client.get(f"{url}/api/libraries")
        if libs_resp.status_code != 200:
            print(f"FAIL: /api/libraries returned {libs_resp.status_code}", file=sys.stderr)
            return 1
        libs = libs_resp.json().get("libraries", {})
        pyd_ver = libs.get("pydantic", {}).get("latest")
        if not pyd_ver:
            print("FAIL: pydantic latest version missing from /api/libraries", file=sys.stderr)
            return 1
        print(f"PASS: /api/libraries returned {sorted(libs.keys())}")

        check_resp = client.post(
            f"{url}/api/check",
            json={
                "code": (
                    "from pydantic import BaseModel\n"
                    "class User(BaseModel):\n    name: str\n"
                    "User(name='a').dict()\n"
                ),
                "library": "pydantic",
                "version": pyd_ver,
            },
            timeout=30.0,
        )
        if check_resp.status_code != 200:
            print(f"FAIL: /api/check returned {check_resp.status_code}", file=sys.stderr)
            return 1
        findings = check_resp.json().get("findings", [])
        symbols = [f.get("symbol") for f in findings]
        if "pydantic.BaseModel.dict" not in symbols:
            print(
                f"FAIL: expected pydantic.BaseModel.dict in findings, got {symbols}",
                file=sys.stderr,
            )
            return 1
        print(
            f"PASS: /api/check detected pydantic.BaseModel.dict (degraded={check_resp.json().get('degraded')})"
        )

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test a deployed Deprecation Doctor URL.")
    parser.add_argument("live_url")
    parser.add_argument("--timeout", type=float, default=95.0)
    args = parser.parse_args()
    return run_smoke_test(args.live_url, timeout_seconds=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
