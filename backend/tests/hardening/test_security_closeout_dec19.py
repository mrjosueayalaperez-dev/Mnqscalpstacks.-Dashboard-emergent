"""Dec 19, 2026 security close-out.

Pins:
1. GET /api/operator/journal and /api/operator/state are admin-gated
   (X-API-Key matching RETOOL_API_KEY, or an admin session). They were
   unauthenticated reads. Frontend callers: OperatorCockpit (adminOnly
   route) and ExecutionPanel (operator-only) now send credentials;
   TraderIntelligence (Enforcer) and ConnectOversight already sent
   credentials and render UNAVAILABLE on failure, so students and the
   public landing are unaffected. Student training never calls these.
2. No plaintext credential material in the docs/reports that carried
   it (memory/PRD.md, test_reports/iteration_*.json, deployer docs).
   Pattern-based only -- this test never embeds the compromised value.
   The credential must be treated as compromised and rotated by the
   founder; removing it from HEAD does not purge git history.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GOOD = {"X-API-Key": "k" * 32}

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
# password/passwd/pwd assigned a literal value (redaction marker exempt)
PW_ASSIGN_RE = re.compile(
    r"(?i)(?:password|passwd|pwd)\s*[:=]\s*[\"']?(?!\[REDACTED)[^\s\"',;\]]+")
# "someone@example / <long token>" credential-pair shape
PAIR_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+\s*/\s*\S{8,}")


# ---- operator reads are admin-gated ----

def test_operator_journal_unauthenticated_blocked(client, monkeypatch):
    monkeypatch.delenv("RETOOL_API_KEY", raising=False)
    assert client.get("/api/operator/journal").status_code in (401, 403)


def test_operator_state_unauthenticated_blocked(client, monkeypatch):
    monkeypatch.delenv("RETOOL_API_KEY", raising=False)
    assert client.get("/api/operator/state").status_code in (401, 403)


def test_operator_reads_wrong_key_blocked(client, monkeypatch):
    monkeypatch.setenv("RETOOL_API_KEY", "k" * 32)
    bad = {"X-API-Key": "wrong"}
    assert client.get("/api/operator/journal", headers=bad).status_code in (401, 403)
    assert client.get("/api/operator/state", headers=bad).status_code in (401, 403)


def test_operator_reads_admin_key_allowed(client, monkeypatch):
    # _require_admin reads RETOOL_API_KEY from the environment.
    monkeypatch.setenv("RETOOL_API_KEY", "k" * 32)
    r = client.get("/api/operator/journal", headers=GOOD)
    assert r.status_code == 200, r.text
    assert "entries" in r.json()
    r = client.get("/api/operator/state", headers=GOOD)
    assert r.status_code == 200, r.text
    assert "connection" in r.json()


def test_operator_reads_student_session_forbidden(client, srv, monkeypatch):
    monkeypatch.delenv("RETOOL_API_KEY", raising=False)

    async def _student(request, db):
        return {"user_id": "s1", "email": "student@example.invalid",
                "role": "student"}

    monkeypatch.setattr(srv.auth_module, "get_current_user", _student)
    assert client.get("/api/operator/journal").status_code == 403
    assert client.get("/api/operator/state").status_code == 403


def test_operator_reads_admin_session_allowed(client, srv, monkeypatch):
    monkeypatch.delenv("RETOOL_API_KEY", raising=False)

    async def _admin(request, db):
        return {"user_id": "a1", "email": "admin@example.invalid",
                "role": "admin"}

    monkeypatch.setattr(srv.auth_module, "get_current_user", _admin)
    assert client.get("/api/operator/journal").status_code == 200
    assert client.get("/api/operator/state").status_code == 200


def test_frontend_operator_callers_send_credentials():
    callers = [
        "frontend/src/components/operator/OperatorCockpit.js",
        "frontend/src/components/dashboard/ExecutionPanel.js",
        "frontend/src/components/dashboard/TraderIntelligence.js",
        "frontend/src/components/dashboard/ConnectOversight.js",
    ]
    for rel in callers:
        src = (ROOT / rel).read_text()
        assert "/operator/state" in src, rel
        assert "withCredentials" in src, rel
    cockpit = (ROOT / callers[0]).read_text()
    assert "/operator/journal" in cockpit and "withCredentials" in cockpit


# ---- no plaintext credentials in docs/reports ----

def _doc_report_files():
    files = [ROOT / "memory" / "PRD.md"]
    files += sorted((ROOT / "test_reports").glob("iteration_*.json"))
    files += sorted((ROOT / "deployer-agent-docs").glob("*.MD"))
    files += sorted((ROOT / "deployer-agent-docs").glob("*.md"))
    return [f for f in files if f.exists()]


def test_no_credential_strings_in_docs_and_reports():
    files = _doc_report_files()
    assert files, "expected PRD/test reports to exist"
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        assert not EMAIL_RE.search(text), f"email address left in {f.name}"
        assert not PW_ASSIGN_RE.search(text), f"password value left in {f.name}"
        assert not PAIR_RE.search(text), f"credential pair left in {f.name}"
