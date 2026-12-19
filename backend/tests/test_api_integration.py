from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.seed import seed_database


def _make_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    with TestingSessionLocal() as db:
        seed_database(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine


def _login(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_full_end_to_end_api_workflow():
    client, engine = _make_client()
    try:
        # 1. Health check
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404

        # 2. Invalid credentials rejected
        assert client.post("/api/v1/auth/login", json={"email": "admin@datastraw.com", "password": "wrong"}).status_code == 401

        # 3. Protected route requires auth
        assert client.get("/api/v1/employees").status_code == 401

        # 4. Admin login + /me + /refresh
        admin_hdr = _login(client, "admin@datastraw.com", "admin")
        me = client.get("/api/v1/auth/me", headers=admin_hdr)
        assert me.status_code == 200
        assert me.json()["role"] == "admin"

        ref = client.post("/api/v1/auth/refresh", headers=admin_hdr)
        assert ref.status_code == 200
        assert "access_token" in ref.json()

        # 5. Employee role cannot access admin employees list or generate rosters
        emp_hdr = _login(client, "employee@datastraw.com", "employee")
        assert client.get("/api/v1/employees", headers=emp_hdr).status_code == 403
        assert client.post("/api/v1/rosters/generate", json={"year": 2026, "month": 12}, headers=emp_hdr).status_code == 403

        # 6. Create Employee, Brand, Process, Pod, Assignment
        pod = client.post("/api/v1/pods", json={"name": "Pod QA", "description": "QA pod"}, headers=admin_hdr)
        assert pod.status_code == 201, pod.text
        pod_id = pod.json()["id"]

        emp = client.post("/api/v1/employees", json={
            "employee_code": "EMP-QA-1",
            "full_name": "QA Tester",
            "email": "qa1@datastraw.com",
            "phone": "1234567890",
            "pod_id": pod_id,
            "joining_date": "2026-01-01",
            "designation": "Operations Executive",
            "weekly_off_preference": 6,
            "max_working_days": 26,
            "max_daily_hours": 8,
            "skills": "Customer Support",
        }, headers=admin_hdr)
        assert emp.status_code == 201, emp.text
        emp_id = emp.json()["id"]

        brand = client.post("/api/v1/brands", json={"name": "Brand QA", "description": "Test brand"}, headers=admin_hdr)
        assert brand.status_code == 201, brand.text
        brand_id = brand.json()["id"]

        rule = client.put(f"/api/v1/brands/{brand_id}/rules", json={
            "operating_mode": "365",
            "default_minimum_staffing": 1,
        }, headers=admin_hdr)
        assert rule.status_code == 200

        proc = client.post("/api/v1/processes", json={
            "name": "Customer Support",
            "brand_id": brand_id,
            "minimum_staffing": 1,
            "required_hours": 8,
            "priority": 1,
        }, headers=admin_hdr)
        assert proc.status_code == 201, proc.text
        proc_id = proc.json()["id"]

        assign = client.post("/api/v1/assignments", json={
            "employee_id": emp_id,
            "brand_id": brand_id,
            "process_id": proc_id,
            "start_date": "2026-01-01",
            "allocation_percentage": 100,
            "priority": 1,
        }, headers=admin_hdr)
        assert assign.status_code == 201, assign.text

        # 7. Submit & approve leave
        leave = client.post("/api/v1/leaves", json={
            "employee_id": emp_id,
            "leave_type": "planned",
            "start_date": "2026-12-10",
            "end_date": "2026-12-10",
            "reason": "Test leave",
        }, headers=admin_hdr)
        assert leave.status_code == 201, leave.text
        leave_id = leave.json()["id"]
        assert leave.json()["status"] == "pending"

        approved = client.post(f"/api/v1/leaves/{leave_id}/approve", headers=admin_hdr)
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"

        # 8. Generate monthly roster
        roster_resp = client.post("/api/v1/rosters/generate", json={"year": 2026, "month": 12, "brand_id": brand_id}, headers=admin_hdr)
        assert roster_resp.status_code == 200, roster_resp.text
        roster = roster_resp.json()
        roster_id = roster["id"]
        assert len(roster["entries"]) > 0
        # Dec 10 has approved leave -> should have insufficient_staffing conflict
        dec10_conflicts = [c for c in roster["conflicts"] if c["date"] == "2026-12-10" and c["conflict_type"] == "insufficient_staffing"]
        assert len(dec10_conflicts) == 1
        analytics = client.get(
            f"/api/v1/analytics/dashboard?year=2026&month=12&brand_id={brand_id}",
            headers=admin_hdr,
        )
        assert analytics.status_code == 200, analytics.text
        analytics_data = analytics.json()
        assert analytics_data["roster"]["active_employee_count"] == 1
        for day in analytics_data["roster"]["daily_status"]:
            assert sum(day[key] for key in (
                "working", "approved_leave", "weekly_off", "comp_off",
                "public_holiday", "unavailable", "unassigned",
            )) == 1

        # 9. Views do NOT hit /{roster_id} bug
        assert client.get("/api/v1/rosters/company-view?year=2026&month=12", headers=admin_hdr).status_code == 200
        assert client.get(f"/api/v1/rosters/pod-view/{pod_id}?year=2026&month=12", headers=admin_hdr).status_code == 200
        assert client.get(f"/api/v1/rosters/brand-view/{brand_id}?year=2026&month=12", headers=admin_hdr).status_code == 200
        assert client.get(f"/api/v1/rosters/process-view/{proc_id}?year=2026&month=12", headers=admin_hdr).status_code == 200
        assert client.get(f"/api/v1/rosters/employee-view/{emp_id}?year=2026&month=12", headers=admin_hdr).status_code == 200

        # 10. Conflicts endpoint respects lowercase severity filtering
        conf_list = client.get("/api/v1/conflicts?severity=critical", headers=admin_hdr)
        assert conf_list.status_code == 200
        assert conf_list.json()["total"] >= 1

        # 11. Publish blocked by unresolved critical conflicts
        pub_blocked = client.post(f"/api/v1/rosters/{roster_id}/publish", headers=admin_hdr)
        assert pub_blocked.status_code == 409

        # 12. Eligible backups & coverage matrix
        backups = client.get(
            f"/api/v1/rosters/{roster_id}/eligible-backups?date=2026-12-10&brand_id={brand_id}&process_id={proc_id}&exclude_employee_id={emp_id}",
            headers=admin_hdr,
        )
        assert backups.status_code == 200
        assert len(backups.json()) > 0

        cov = client.get(f"/api/v1/rosters/{roster_id}/coverage", headers=admin_hdr)
        assert cov.status_code == 200
        statuses = {item["coverage_status"] for item in cov.json()["items"]}
        assert "SATISFIED" in statuses
        assert "UNSATISFIED" in statuses

        # 13. Validate endpoint (body style)
        val = client.post("/api/v1/rosters/validate", json={"roster_id": roster_id}, headers=admin_hdr)
        assert val.status_code == 200
        assert val.json()["required_slots"] > 0

        # 14. Mark availability override triggers automatic revalidation
        entry_date = roster["entries"][0]["date"]
        av = client.post("/api/v1/availability", json={
            "employee_id": emp_id,
            "date": entry_date,
            "is_available": False,
            "reason": "Sick",
        }, headers=admin_hdr)
        assert av.status_code == 201
        revalidated = client.get(f"/api/v1/rosters/{roster_id}", headers=admin_hdr).json()
        assert any(c["conflict_type"] == "employee_unavailable" and c["date"] == entry_date for c in revalidated["conflicts"])

        # 15. Dashboard stats reflect live DB
        dash = client.get("/api/v1/dashboard/stats", headers=admin_hdr)
        assert dash.status_code == 200
        d = dash.json()
        assert d["total_employees"] >= 32
        assert d["assigned_employees"] >= 1
        assert d["pending_leave_requests"] >= 1
        assert d["unresolved_conflicts"] >= 1
        assert d["total_brands"] >= 26
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_analytics_dashboard_returns_scoped_database_counts():
    client, engine = _make_client()
    try:
        assert client.get("/api/v1/analytics/dashboard?year=2026&month=12").status_code == 401
        headers = _login(client, "admin@datastraw.com", "admin")
        response = client.get(
            "/api/v1/analytics/dashboard?year=2026&month=12",
            headers=headers,
        )
        assert response.status_code == 200, response.text
        analytics = response.json()

        assert analytics["summary"]["total_employees"] > 0
        assert sum(row["employee_count"] for row in analytics["employees"]["by_pod"]) == analytics["summary"]["total_employees"]
        assert sum(row["count"] for row in analytics["employees"]["statuses"]) == analytics["summary"]["total_employees"]
        assert len(analytics["leaves"]["monthly_trend"]) == 12
        assert len(analytics["conflicts"]["monthly_trend"]) == 12
        if analytics["roster"]["roster_id"] is not None:
            assert sum(row["required_slots"] for row in analytics["roster"]["coverage_trend"]) == analytics["summary"]["required_slots"]
            assert sum(row["filled_slots"] for row in analytics["roster"]["coverage_trend"]) == analytics["summary"]["filled_slots"]
            for day in analytics["roster"]["daily_status"]:
                status_total = sum(day[key] for key in (
                    "working", "approved_leave", "weekly_off", "comp_off",
                    "public_holiday", "unavailable", "unassigned",
                ))
                assert status_total == analytics["roster"]["active_employee_count"]
        else:
            assert analytics["summary"]["monthly_coverage_percentage"] is None
            assert analytics["summary"]["required_slots"] > 0

        pod_id = analytics["options"]["pods"][0]["id"]
        filtered = client.get(
            f"/api/v1/analytics/dashboard?year=2026&month=12&pod_id={pod_id}",
            headers=headers,
        )
        assert filtered.status_code == 200, filtered.text
        filtered_data = filtered.json()
        assert filtered_data["filters"]["pod_id"] == pod_id
        assert all(row["pod_id"] == pod_id for row in filtered_data["employees"]["by_pod"])
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_pod_lead_leave_access_is_limited_to_their_pod():
    client, engine = _make_client()
    try:
        admin_headers = _login(client, "admin@datastraw.com", "admin")
        pod_lead_headers = _login(client, "podlead@datastraw.com", "lead")
        employees = client.get(
            "/api/v1/employees?page_size=200",
            headers=admin_headers,
        ).json()["items"]
        pod_lead = next(employee for employee in employees if employee["email"] == "lead1@datastraw.com")
        own_pod_employee = next(
            employee for employee in employees
            if employee["pod_id"] == pod_lead["pod_id"] and employee["id"] != pod_lead["id"]
        )
        other_pod_employee = next(
            employee for employee in employees
            if employee["pod_id"] != pod_lead["pod_id"]
        )

        def create_leave(employee_id: int) -> int:
            response = client.post(
                "/api/v1/leaves",
                json={
                    "employee_id": employee_id,
                    "leave_type": "planned",
                    "start_date": "2027-03-10",
                    "end_date": "2027-03-10",
                    "reason": "Pod-scope authorization test",
                },
                headers=admin_headers,
            )
            assert response.status_code == 201, response.text
            return response.json()["id"]

        foreign_leave_id = create_leave(other_pod_employee["id"])
        own_leave_id = create_leave(own_pod_employee["id"])

        visible_leaves = client.get("/api/v1/leaves", headers=pod_lead_headers)
        assert visible_leaves.status_code == 200
        assert foreign_leave_id not in {leave["id"] for leave in visible_leaves.json()}
        assert own_leave_id in {leave["id"] for leave in visible_leaves.json()}

        foreign_approval = client.post(
            f"/api/v1/leaves/{foreign_leave_id}/approve",
            headers=pod_lead_headers,
        )
        own_approval = client.post(
            f"/api/v1/leaves/{own_leave_id}/approve",
            headers=pod_lead_headers,
        )
        assert foreign_approval.status_code == 403
        assert own_approval.status_code == 200, own_approval.text
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_roster_requires_pod_and_manager_approval_before_publishing():
    client, engine = _make_client()
    try:
        admin_headers = _login(client, "admin@datastraw.com", "admin")
        manager_headers = _login(client, "manager@datastraw.com", "manager")
        pod_lead_headers = _login(client, "podlead@datastraw.com", "lead")
        register = client.post(
            "/api/v1/auth/register",
            json={
                "email": "lead2@datastraw.com",
                "password": "lead-two",
                "role": "pod_lead",
            },
            headers=admin_headers,
        )
        assert register.status_code == 201, register.text
        other_pod_lead_headers = _login(client, "lead2@datastraw.com", "lead-two")

        brand = client.post(
            "/api/v1/brands",
            json={"name": "Approval Workflow Brand", "description": "Workflow test"},
            headers=admin_headers,
        )
        assert brand.status_code == 201, brand.text
        brand_id = brand.json()["id"]
        rule = client.put(
            f"/api/v1/brands/{brand_id}/rules",
            json={"operating_mode": "365", "default_minimum_staffing": 1},
            headers=admin_headers,
        )
        assert rule.status_code == 200, rule.text

        employee = client.post(
            "/api/v1/employees",
            json={
                "employee_code": "APPROVAL-EMP",
                "full_name": "Approval Workflow Employee",
                "email": "approval-employee@datastraw.com",
                "phone": "1234567890",
                "pod_id": 1,
                "joining_date": "2025-01-01",
                "designation": "Operations Executive",
                "weekly_off_preference": 6,
                "max_working_days": 31,
                "max_daily_hours": 8,
                "skills": "Customer Support",
            },
            headers=admin_headers,
        )
        assert employee.status_code == 201, employee.text
        employee_id = employee.json()["id"]
        process = client.post(
            "/api/v1/processes",
            json={
                "name": "Customer Support",
                "brand_id": brand_id,
                "minimum_staffing": 1,
                "required_hours": 8,
                "priority": 1,
            },
            headers=admin_headers,
        )
        assert process.status_code == 201, process.text
        assignment = client.post(
            "/api/v1/assignments",
            json={
                "employee_id": employee_id,
                "brand_id": brand_id,
                "process_id": process.json()["id"],
                "start_date": "2025-01-01",
                "allocation_percentage": 100,
                "priority": 1,
            },
            headers=admin_headers,
        )
        assert assignment.status_code == 201, assignment.text

        generated = client.post(
            "/api/v1/rosters/generate",
            json={"year": 2027, "month": 1, "brand_id": brand_id},
            headers=admin_headers,
        )
        assert generated.status_code == 200, generated.text
        roster_id = generated.json()["id"]
        assert len(generated.json()["entries"]) == 31

        early_publish = client.post(
            f"/api/v1/rosters/{roster_id}/publish",
            headers=admin_headers,
        )
        assert early_publish.status_code == 409
        submitted = client.post(
            f"/api/v1/rosters/{roster_id}/submit-approval",
            headers=admin_headers,
        )
        assert submitted.status_code == 200, submitted.text

        action = {"action": "approve", "comments": None}
        cross_pod_review = client.post(
            f"/api/v1/rosters/{roster_id}/pod-approve",
            json=action,
            headers=other_pod_lead_headers,
        )
        assert cross_pod_review.status_code == 403
        pod_review = client.post(
            f"/api/v1/rosters/{roster_id}/pod-approve",
            json=action,
            headers=pod_lead_headers,
        )
        assert pod_review.status_code == 200
        assert pod_review.json()["approval_status"] == "pending_manager_approval"

        manager_review = client.post(
            f"/api/v1/rosters/{roster_id}/manager-approve",
            json=action,
            headers=manager_headers,
        )
        assert manager_review.status_code == 200, manager_review.text
        assert manager_review.json()["approval_status"] == "approved"
        published = client.post(
            f"/api/v1/rosters/{roster_id}/publish",
            headers=admin_headers,
        )
        assert published.status_code == 200, published.text
        assert published.json()["status"] == "published"

        removed_assignment = client.delete(
            f"/api/v1/assignments/{assignment.json()['id']}",
            headers=admin_headers,
        )
        assert removed_assignment.status_code == 204
        change_requests = client.get(
            f"/api/v1/rosters/approval-requests?roster_id={roster_id}",
            headers=admin_headers,
        )
        assert change_requests.status_code == 200
        assert any(
            request["change_type"] == "affected_regeneration"
            and request["status"] == "pending"
            and '"trigger": "assignment_change"' in request["payload_json"]
            for request in change_requests.json()
        )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
