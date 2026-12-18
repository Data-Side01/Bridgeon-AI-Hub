"""
bridgeon.py — Complete Dual-Role (Student + Advisor) Live Client for the new Bridgeon LMS
(https://juv08.aiccloud.online/ — Flask + Flask-Login + Flask-WTF CSRF + JSON Messaging API).

Verified against EVERY live-captured Student & Advisor HTML page and Flask source code:
  - Auth: POST /login/student | POST /login/advisor (cookie session + csrf_token form field)
  - Student Read + Write: Dashboard, Profile, Attendance, Multi-Date Leave Request/Cancel,
    10-Week x 7-Day Courses & Lesson/Week/Course Completion, Tasks Kanban & Submission,
    4-Dimension Reviews (with independent Subject Reviewers), Feedback Reflections,
    Soft Skills, Leaderboard, Fees Ledger, Notifications, Private 1-to-1 Advisor Messaging API.
  - Advisor Read + Write: Advisor Dashboard & Live Campus Presence, Assigned Student Roster &
    Account Creation, Attendance Recording, Leave Approvals (Approve/Reject + Note),
    Task Creation & Submission Review, 4-Dimension Review Publishing (6 Subject Reviewers),
    Feedback Assignment, Soft-Skills Session Scheduling & Attendance, Fee Record Creation,
    Advisor Inbox & 1-to-1 Student Messaging API, Notifications.
"""
from __future__ import annotations
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from lxml import html as lhtml

IST = timezone(timedelta(hours=5, minutes=30))
SITE_URL = os.getenv("BRIDGEON_SITE_URL", "https://juv08.aiccloud.online").rstrip("/")

REVIEWERS = [
    {"name": "Roy Menon", "field": "Mathematics & Statistics"},
    {"name": "Anjali Nair", "field": "Python & Data Science"},
    {"name": "Naveen Kumar", "field": "SQL & Analytics"},
    {"name": "Meera Thomas", "field": "Communication & Soft Skills"},
    {"name": "Joseph Mathew", "field": "Project & Capstone"},
    {"name": "Arjun Varma", "field": "Frontend & Web Development"},
]

LEAVE_TYPES = ("Casual", "Sick", "Emergency", "Personal")
ATTENDANCE_STATUSES = ("Present", "Late", "Half Day", "Excused", "Unexcused", "Absent")
SOFT_CATEGORIES = ("Communication", "Career readiness", "Teamwork", "Professional skills")
SOFT_STATUSES = ("Present", "Absent", "Late", "Excused")
TASK_REVIEW_STATUSES = ("In Progress", "Re-Review", "Completed")


def _now_ist() -> datetime:
    return datetime.now(IST)


def _clean_ws(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _txt(el: Any, sep: str = " ") -> str:
    if el is None:
        return ""
    return _clean_ws(sep.join(t.strip() for t in el.itertext() if t and t.strip()))


def _first_txt(root: Any, xp: str, sep: str = " ") -> str:
    els = root.xpath(xp)
    return _txt(els[0], sep=sep) if els else ""


def _num_from(text: str | None, default: float = 0.0) -> float:
    m = re.search(r"([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)", text or "")
    if not m:
        return default
    try:
        return float(m.group(1).replace(",", ""))
    except Exception:
        return default


def _int_from(text: str | None, default: int = 0) -> int:
    return int(round(_num_from(text, float(default))))


def _parse_doc(html_text: str) -> Any:
    return lhtml.fromstring(html_text or "<html><body></body></html>")


class BridgeonError(Exception):
    pass


class BridgeonAuthError(BridgeonError):
    pass


class BridgeonClient:
    """Thread-safe per-user live Bridgeon Flask LMS client supporting Student & Advisor workspaces."""

    def __init__(self, base_url: str | None = None, cache_ttl: float = 22.0) -> None:
        self.base_url = (base_url or SITE_URL).rstrip("/")
        self.role: str = "student"
        self.user_id: Optional[int] = None
        self.user_name: str = ""
        self.user_email: str = ""
        self._logged_in: bool = False
        self._csrf: str = ""
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, Any]] = {}
        self._cache_ttl = cache_ttl
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=22.0,
            follow_redirects=True,
            headers={"User-Agent": "BridgeonLynx/15"},
        )

    @property
    def logged_in(self) -> bool:
        return self._logged_in

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def _extract_csrf(self, html_text: str) -> str:
        m = re.search(r'name=["\']csrf_token["\'][^>]*value=["\']([^"\']+)["\']', html_text or "")
        if not m:
            m = re.search(r'value=["\']([^"\']+)["\'][^>]*name=["\']csrf_token["\']', html_text or "")
        if not m:
            m = re.search(r'name=["\']csrf-token["\'][^>]*content=["\']([^"\']+)["\']', html_text or "")
        if m:
            tok = m.group(1).strip()
            if tok:
                self._csrf = tok
                return tok
        return self._csrf

    def _extract_flashes(self, html_text: str) -> tuple[list[str], list[str]]:
        doc = _parse_doc(html_text)
        errs, oks = [], []
        for el in doc.xpath("//*[contains(@class,'flash') or contains(@class,'toast') or @role='alert']"):
            cls = (el.get("class") or "").lower()
            txt = _txt(el)
            if not txt:
                continue
            if "error" in cls or "danger" in cls or "fail" in cls:
                errs.append(txt)
            elif "success" in cls or "ok" in cls:
                oks.append(txt)
        return errs, oks

    def _check_session_response(self, r: httpx.Response) -> None:
        final_path = urlparse(str(r.url)).path or "/"
        if final_path == "/" or final_path.startswith("/login"):
            self._logged_in = False
            raise BridgeonAuthError("Bridgeon session expired. Please sign in again.")
        if r.status_code == 403:
            raise BridgeonError("Access denied for this Bridgeon workspace.")
        if r.status_code >= 500:
            raise BridgeonError(f"Bridgeon server error (HTTP {r.status_code}).")

    def _get_html(self, path: str, bypass_cache: bool = False) -> str:
        now = time.time()
        if not bypass_cache:
            with self._lock:
                hit = self._cache.get(path)
                if hit and (now - hit[0]) < self._cache_ttl:
                    return hit[1]
        r = self._http.get(path)
        self._check_session_response(r)
        text = r.text
        self._extract_csrf(text)
        with self._lock:
            self._cache[path] = (time.time(), text)
        return text

    def _ensure_csrf(self, page_path: str) -> str:
        if not self._csrf:
            self._get_html(page_path, bypass_cache=True)
        return self._csrf

    def _post_form(self, path: str, data: dict[str, Any]) -> tuple[str, list[str], list[str]]:
        csrf = self._ensure_csrf(path)
        payload = {"csrf_token": csrf}
        payload.update({k: ("" if v is None else str(v)) for k, v in data.items()})
        r = self._http.post(path, data=payload, headers={"Referer": f"{self.base_url}{path}"})
        if r.status_code == 400 and "csrf" in (r.text or "").lower():
            self._csrf = ""
            payload["csrf_token"] = self._ensure_csrf(path)
            r = self._http.post(path, data=payload, headers={"Referer": f"{self.base_url}{path}"})
        self._check_session_response(r)
        text = r.text
        self._extract_csrf(text)
        errs, oks = self._extract_flashes(text)
        self.clear_cache()
        if errs:
            raise BridgeonError(errs[0])
        return text, errs, oks

    def _get_json(self, path: str) -> dict:
        r = self._http.get(path, headers={"Accept": "application/json"})
        if r.status_code in (302, 401) or (urlparse(str(r.url)).path or "").startswith("/login"):
            self._logged_in = False
            raise BridgeonAuthError("Bridgeon session expired. Please sign in again.")
        if r.status_code == 403:
            raise BridgeonError("Not authorized for this conversation.")
        if r.status_code >= 400:
            try:
                j = r.json()
                raise BridgeonError(j.get("error") or f"HTTP {r.status_code}")
            except BridgeonError:
                raise
            except Exception:
                raise BridgeonError(f"HTTP {r.status_code}")
        return r.json()

    def _post_json(self, path: str, body: dict[str, Any], csrf_page: str) -> dict:
        csrf = self._ensure_csrf(csrf_page)
        r = self._http.post(
            path,
            json=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-CSRFToken": csrf,
                "Referer": f"{self.base_url}{csrf_page}",
            },
        )
        if r.status_code == 400 and "csrf" in (r.text or "").lower():
            self._csrf = ""
            csrf = self._ensure_csrf(csrf_page)
            r = self._http.post(
                path,
                json=body,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrf,
                    "Referer": f"{self.base_url}{csrf_page}",
                },
            )
        if r.status_code in (302, 401) or (urlparse(str(r.url)).path or "").startswith("/login"):
            self._logged_in = False
            raise BridgeonAuthError("Bridgeon session expired. Please sign in again.")
        if r.status_code == 403:
            raise BridgeonError("Not authorized to message this user.")
        j = {}
        try:
            j = r.json()
        except Exception:
            pass
        if r.status_code >= 400:
            raise BridgeonError(j.get("error") or f"HTTP {r.status_code}")
        self.clear_cache()
        return j

    # ==================== AUTHENTICATION ====================
    def login_with_cookies(
        self,
        cookies: dict[str, str],
        role: str = "student",
        user_id: Optional[int] = None,
        name: str = "",
        email: str = "",
    ) -> dict:
        role = str(role).lower().strip()
        if role not in {"student", "advisor", "admin"}:
            role = "student"
        self.role = role
        self.user_id = user_id
        self.user_name = (name or "").strip()
        self.user_email = (email or "").strip().lower()
        self.clear_cache()
        self._http.cookies.clear()
        for k, v in (cookies or {}).items():
            if k and v is not None:
                self._http.cookies.set(str(k), str(v))
        html_text = self._get_html(f"/{role}/dashboard", bypass_cache=True)
        self._logged_in = True
        if role != "admin":
            self._extract_csrf(html_text)
        if not self.user_name:
            if role == "admin":
                self.user_name = "Bridgeon Administrator"
            else:
                doc = _parse_doc(html_text)
                nm = _first_txt(doc, "//*[contains(@class,'topbar-user') or contains(@class,'user-chip') or contains(@class,'account')]//b")
                if nm:
                    self.user_name = nm
        return {"name": self.user_name or "User", "role": self.role, "email": self.user_email}

    def login(self, email: str, password: str, role: str = "student") -> dict:
        role = str(role).lower().strip()
        if role not in {"student", "advisor", "admin"}:
            role = "student"
        self.role = role
        self.user_email = email.strip().lower()
        self.clear_cache()

        login_path = f"/login/{role}"
        r0 = self._http.get(login_path)
        if r0.status_code >= 500:
            raise BridgeonError(f"Bridgeon site returned HTTP {r0.status_code}")
        csrf = self._extract_csrf(r0.text)
        if not csrf:
            raise BridgeonError("Could not read CSRF token from Bridgeon login page.")

        r1 = self._http.post(
            login_path,
            data={"csrf_token": csrf, "email": self.user_email, "password": password, "remember": "1"},
            headers={"Referer": f"{self.base_url}{login_path}"},
        )
        final_path = urlparse(str(r1.url)).path or "/"
        errs, _ = self._extract_flashes(r1.text)
        if final_path.startswith("/login") or final_path == "/":
            self._logged_in = False
            raise BridgeonAuthError(errs[0] if errs else f"Incorrect email or password for {role} portal.")

        self._logged_in = True
        if role == "admin":
            self.user_name = self.user_name or "Bridgeon Administrator"
            return {"name": self.user_name, "role": "admin", "email": self.user_email}
        self._extract_csrf(r1.text)
        doc = _parse_doc(r1.text)
        nm = _first_txt(doc, "//*[contains(@class,'topbar-user') or contains(@class,'user-chip') or contains(@class,'account')]//b")
        if nm:
            self.user_name = nm

        if role == "student":
            try:
                m_html = self._get_html("/student/messages", bypass_cache=True)
                mdoc = _parse_doc(m_html)
                sh = mdoc.xpath("//*[@data-chat-shell]")
                if sh:
                    uid = sh[0].get("data-current-user") or ""
                    if uid.isdigit():
                        self.user_id = int(uid)
                    else:
                        m_id = re.search(r"/api/conversations/(\d+)", sh[0].get("data-chat-url") or "")
                        if m_id:
                            self.user_id = int(m_id.group(1))
            except Exception:
                pass
            try:
                p = self.profile()
                if p.get("name"):
                    self.user_name = p["name"]
            except Exception:
                pass
        else:
            try:
                m_html = self._get_html("/advisor/messages", bypass_cache=True)
                mdoc = _parse_doc(m_html)
                sh = mdoc.xpath("//*[@data-chat-shell]")
                if sh and (sh[0].get("data-current-user") or "").isdigit():
                    self.user_id = int(sh[0].get("data-current-user"))
                if not self.user_name:
                    m_wb = re.search(r"Welcome back,\s*([A-Za-z][A-Za-z\s.]{1,35}?)\.", _txt(doc))
                    if m_wb:
                        self.user_name = m_wb.group(1).strip()
            except Exception:
                pass
            if not self.user_name:
                self.user_name = self.user_email.split("@")[0].replace(".", " ").title()

        return {"name": self.user_name or "User", "email": self.user_email, "role": self.role, "user_id": self.user_id}

    def logout(self) -> None:
        try:
            if self._logged_in and self._csrf:
                self._http.post("/logout", data={"csrf_token": self._csrf})
        except Exception:
            pass
        self._logged_in = False
        self._csrf = ""
        self.clear_cache()

    # ==================== STUDENT READ PARSERS ====================
    def parse_student_profile(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        def _val(name: str) -> str:
            els = doc.xpath(f"//input[@name='{name}'] | //textarea[@name='{name}']")
            if not els:
                return ""
            el = els[0]
            return _clean_ws(el.get("value") if el.tag == "input" else el.text_content())

        txt = _txt(doc, sep=" | ")
        batch, course, advisor, joining, month = "", "", "", "", ""
        m_em = re.search(r"[\w.+-]+@[\w.-]+\s*[·|]\s*([A-Za-z0-9_-]+)", txt)
        if m_em:
            batch = m_em.group(1)
        m_adv = re.search(r"Advisor\s*[·|:]\s*([A-Za-z][A-Za-z\s.]{1,40}?)(?:\s*\||\s*ACTIVE|\s*Course)", txt)
        if m_adv:
            advisor = m_adv.group(1).strip()
        m_join = re.search(r"Joining date\s*\|\s*([0-9]{1,2}\s+[A-Za-z]{3,9}\s+[0-9]{4})", txt)
        if m_join:
            joining = m_join.group(1).strip()
        m_crs = re.search(r"Course\s*\|\s*([^|]{2,50})", txt)
        if m_crs:
            course = m_crs.group(1).strip()
        m_mo = re.search(r"Month\s*(\d+/\d+)", txt)
        if m_mo:
            month = m_mo.group(1)

        return {
            "name": _val("name") or self.user_name,
            "email": self.user_email,
            "batch": batch,
            "course": course,
            "advisor": advisor,
            "branch": _val("branch"),
            "phone": _val("phone"),
            "qualification": _val("qualification"),
            "guardian_name": _val("guardian_name"),
            "guardian_phone": _val("guardian_phone"),
            "address": _val("address"),
            "github": _val("github"),
            "linkedin": _val("linkedin"),
            "leetcode": _val("leetcode"),
            "joining": joining,
            "program_month": month,
            "status": "Active",
            "role": "student",
        }

    def profile(self) -> dict:
        if self.role == "admin":
            return {
                "name": self.user_name or "Bridgeon Administrator",
                "email": self.user_email,
                "role": "admin",
                "status": "Active",
            }
        if self.role == "advisor":
            st = self.advisor_students()
            return {
                "name": self.user_name or "Advisor",
                "email": self.user_email,
                "role": "advisor",
                "assigned_count": len(st.get("students") or []),
                "students": [s["name"] for s in (st.get("students") or [])],
                "status": "Active",
            }
        return self.parse_student_profile(self._get_html("/student/profile"))

    # ==================== ADMIN LIVE LMS OPERATIONS ====================
    def admin_live_summary(self) -> dict:
        r = self._http.get("/api/admin/live_summary")
        self._check_session_response(r)
        return r.json()

    def admin_decide_leave(self, leave_id: int, decision: str, advisor_note: str = "") -> str:
        self._ensure_csrf("/admin/leave")
        r = self._post_form("/admin/leave", {
            "action": "leave_decision",
            "leave_id": str(int(leave_id)),
            "decision": "Rejected" if "rej" in decision.lower() else "Approved",
            "advisor_note": advisor_note or ("Approved by Admin." if "app" in decision.lower() else "Rejected by Admin."),
        }, referer_path="/admin/leave")
        errs, oks = self._extract_flashes(r.text)
        if errs:
            raise BridgeonError(errs[0])
        return oks[0] if oks else f"Leave request {decision}."

    def admin_assign_student(self, student_id: int, advisor_id: int | None = None, course_id: int | None = None) -> str:
        self._ensure_csrf("/admin/students")
        data = {
            "action": "assign_student",
            "student_id": str(int(student_id)),
            "advisor_id": str(int(advisor_id)) if advisor_id else "",
            "course_id": str(int(course_id)) if course_id else "",
        }
        r = self._post_form("/admin/students", data, referer_path="/admin/students")
        errs, oks = self._extract_flashes(r.text)
        if errs:
            raise BridgeonError(errs[0])
        return oks[0] if oks else "Student assignment updated."

    def admin_create_advisor(self, name: str, email: str, password: str = "") -> str:
        self._ensure_csrf("/admin/advisors")
        r = self._post_form("/admin/advisors", {
            "action": "create_advisor",
            "name": name.strip(),
            "email": email.strip().lower(),
            "password": password.strip(),
        }, referer_path="/admin/advisors")
        errs, oks = self._extract_flashes(r.text)
        if errs:
            raise BridgeonError(errs[0])
        return oks[0] if oks else f"Advisor {name} created."

    def admin_lookup(self, q: str = "", role: str = "") -> list[dict]:
        r = self._http.get("/api/admin/lookup", params={"q": q, "role": role})
        self._check_session_response(r)
        return (r.json() or {}).get("users") or []

    def admin_toggle_user(self, user_id: int) -> str:
        self._ensure_csrf("/admin/students")
        r = self._post_form("/admin/students", {
            "action": "toggle_user",
            "user_id": str(int(user_id)),
        }, referer_path="/admin/students")
        errs, oks = self._extract_flashes(r.text)
        if errs:
            raise BridgeonError(errs[0])
        return oks[0] if oks else "Account access updated."

    def admin_create_course(self, name: str, duration: str = "10 weeks", description: str = "") -> str:
        self._ensure_csrf("/admin/courses")
        r = self._post_form("/admin/courses", {
            "action": "create_course",
            "name": name.strip(),
            "duration": duration.strip() or "10 weeks",
            "description": description.strip(),
            "course_type": "Offline",
        }, referer_path="/admin/courses")
        errs, oks = self._extract_flashes(r.text)
        if errs:
            raise BridgeonError(errs[0])
        return oks[0] if oks else f"Course '{name}' created."

    def admin_mark_fee_paid(self, fee_id: int) -> str:
        self._ensure_csrf("/admin/fees")
        r = self._post_form("/admin/fees", {
            "action": "mark_fee_paid",
            "fee_id": str(int(fee_id)),
        }, referer_path="/admin/fees")
        errs, oks = self._extract_flashes(r.text)
        if errs:
            raise BridgeonError(errs[0])
        return oks[0] if oks else "Fee payment recorded."

    def admin_create_fee(self, student_id: int, label: str, amount: float, fine: float = 0.0, due_date: str = "") -> str:
        self._ensure_csrf("/admin/fees")
        r = self._post_form("/admin/fees", {
            "action": "create_fee",
            "student_id": str(int(student_id)),
            "label": label.strip(),
            "amount": str(amount),
            "fine": str(fine or 0),
            "due_date": due_date.strip(),
        }, referer_path="/admin/fees")
        errs, oks = self._extract_flashes(r.text)
        if errs:
            raise BridgeonError(errs[0])
        return oks[0] if oks else "Fee record added."

    def parse_student_dashboard(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        metrics: dict[str, Any] = {}
        for card in doc.xpath("//*[contains(@class,'metric-card')]"):
            t = _txt(card, sep=" | ")
            tl = t.lower()
            if "attendance" in tl:
                metrics["attendance_pct"] = _num_from(t)
                mp = re.search(r"(\d+)\s+present", tl)
                metrics["present_days"] = int(mp.group(1)) if mp else 0
            elif "review" in tl:
                metrics["review_avg"] = _num_from(t)
                mr = re.search(r"(\d+)\s+weekly", tl)
                metrics["review_count"] = int(mr.group(1)) if mr else 0
            elif "course progress" in tl:
                metrics["course_pct"] = _num_from(t)
                mw = re.search(r"(\d+)\s*/\s*(\d+)\s+weeks", tl)
                metrics["weeks_label"] = f"{mw.group(1)}/{mw.group(2)}" if mw else ""
            elif "pending fees" in tl or "fee" in tl:
                mf = re.search(r"₹\s*([0-9,]+)", t)
                metrics["pending_fees"] = int(mf.group(1).replace(",", "")) if mf else _int_from(t)
                md = re.search(r"(\d+)\s+open", tl)
                metrics["open_dues"] = int(md.group(1)) if md else 0

        full = _txt(doc, sep=" | ")
        m_wk = re.search(r"(Week\s+\d+\s+of\s+\d+)", full, re.I)
        m_mo = re.search(r"Month\s+(\d+/\d+)", full, re.I)
        course_name = ""
        m_cn = re.search(r"syllabus done\s*\|\s*([^|]+)", full, re.I)
        if m_cn:
            course_name = m_cn.group(1).strip()

        return {
            "name": self.user_name,
            "course": course_name,
            "week_label": m_wk.group(1) if m_wk else "",
            "month_label": m_mo.group(1) if m_mo else "",
            "attendance_pct": metrics.get("attendance_pct", 0),
            "present_days": metrics.get("present_days", 0),
            "review_avg": metrics.get("review_avg", 0),
            "review_count": metrics.get("review_count", 0),
            "course_pct": metrics.get("course_pct", 0),
            "weeks_label": metrics.get("weeks_label", ""),
            "pending_fees": metrics.get("pending_fees", 0),
            "open_dues": metrics.get("open_dues", 0),
        }

    def dashboard(self) -> dict:
        return self.parse_student_dashboard(self._get_html("/student/dashboard"))

    def parse_student_attendance(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        txt = _txt(doc, sep=" | ")
        m_rate = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:\|\s*)?(?:attendance|attendance rate)", txt, re.I)
        rate = float(m_rate.group(1)) if m_rate else 0.0

        def _cnt(lbl: str) -> int:
            m = re.search(rf"\b{lbl}\s*\|\s*(\d+)\b", txt, re.I)
            return int(m.group(1)) if m else 0

        rows = []
        for tr in doc.xpath("//table//tbody/tr")[:25]:
            tds = [_txt(td) for td in tr.xpath("./td")]
            if len(tds) >= 4:
                date_cell = re.sub(r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)", r" \1", tds[0]).strip()
                note = tds[5] if len(tds) > 5 else ""
                note_short = note.split("View punch log")[0].strip() if "View punch log" in note else note[:90]
                punches = note.split("View punch log", 1)[1].strip()[:120] if "View punch log" in note else ""
                rows.append({
                    "date": date_cell,
                    "status": tds[1],
                    "check_in": tds[2],
                    "check_out": tds[3],
                    "work_time": tds[4] if len(tds) > 4 else "",
                    "note": note_short,
                    "punches": punches,
                })
        return {
            "pct": rate,
            "present": _cnt("Present"),
            "late": _cnt("Late"),
            "half_day": _cnt("Half day"),
            "excused": _cnt("Excused"),
            "absent": _cnt("Absent"),
            "rows": rows,
        }

    def attendance(self) -> dict:
        return self.parse_student_attendance(self._get_html("/student/attendance"))

    def parse_leave_cards(self, html_text: str, is_advisor: bool = False) -> list[dict]:
        doc = _parse_doc(html_text)
        items = []
        for art in doc.xpath("//article[contains(@class,'leave-card')]"):
            dates_txt = _first_txt(art, ".//*[contains(@class,'leave-card-date')]//small") or _first_txt(art, ".//*[contains(@class,'leave-card-date')]")
            ltype = _first_txt(art, ".//*[contains(@class,'leave-card-main')]//h3").replace(" leave", "").strip() or "Casual"
            desc = _first_txt(art, ".//*[contains(@class,'leave-card-main')]//p")
            adv_note = _first_txt(art, ".//*[contains(@class,'advisor-note')]").replace("Advisor note:", "").strip()
            status = _first_txt(art, ".//*[contains(@class,'status-pill')]") or "Pending"
            lids = art.xpath(".//input[@name='leave_id']/@value")
            leave_id = int(lids[0]) if lids and lids[0].isdigit() else None
            st_name, st_email = "", ""
            if is_advisor:
                st_name = _first_txt(art, ".//*[contains(@class,'leave-card-main')]/b")
                st_email = _first_txt(art, ".//*[contains(@class,'leave-email')]")
            items.append({
                "id": leave_id,
                "student_name": st_name,
                "student_email": st_email,
                "leave_type": ltype,
                "dates": dates_txt,
                "description": desc,
                "advisor_note": adv_note,
                "status": status,
                "cancellable": (not is_advisor) and status.lower() == "pending" and leave_id is not None,
                "decidable": is_advisor and status.lower() == "pending" and leave_id is not None,
            })
        return items

    def leaves(self) -> list[dict]:
        return self.parse_leave_cards(self._get_html("/student/leave"), is_advisor=False)

    def parse_student_courses(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        courses = []
        active_course = ""
        for card in doc.xpath("//*[contains(@class,'course-path-card')]"):
            cls = (card.get("class") or "").lower()
            status = "Completed" if "completed" in cls else ("In Progress" if "in-progress" in cls else "Locked")
            nm = _first_txt(card, ".//h3 | .//h4 | .//b") or _txt(card)[:40]
            desc = _first_txt(card, ".//p")
            if status == "In Progress":
                active_course = nm
            courses.append({"name": nm, "status": status, "description": desc})

        weeks = []
        for det in doc.xpath("//details[contains(@class,'week-accordion')]"):
            cls = (det.get("class") or "").lower()
            w_status = "Completed" if "week-completed" in cls else ("Open" if "week-unlocked" in cls else "Locked")
            wnum = _int_from(_first_txt(det, ".//*[contains(@class,'week-number')]"), len(weeks) + 1)
            wtitle = _first_txt(det, ".//*[contains(@class,'week-title')]//b") or f"Week {wnum}"
            wprog = _first_txt(det, ".//*[contains(@class,'week-progress-mini')]")

            mids = det.xpath(".//form[.//input[@name='action' and @value='finish_week']]//input[@name='module_id']/@value")
            finish_mod_id = int(mids[0]) if mids and mids[0].isdigit() else None

            days = []
            for row in det.xpath(".//*[contains(@class,'daily-topic-row')]"):
                dchip = _first_txt(row, ".//*[contains(@class,'day-chip')]")
                dttl = _first_txt(row, ".//*[contains(@class,'daily-topic-copy')]//b")
                ddesc = _first_txt(row, ".//*[contains(@class,'daily-topic-copy')]//small")
                done = bool(row.xpath(".//*[contains(@class,'topic-done')]"))
                lids = row.xpath(".//input[@name='lesson_id']/@value")
                lid = int(lids[0]) if lids and lids[0].isdigit() else None
                days.append({
                    "day": dchip, "title": dttl, "description": ddesc,
                    "completed": done, "lesson_id": lid,
                })
            weeks.append({
                "number": wnum, "title": wtitle, "status": w_status,
                "progress": wprog, "finish_module_id": finish_mod_id, "days": days,
            })

        can_finish_course = bool(doc.xpath("//input[@name='action' and @value='finish_course']"))
        if not active_course and courses:
            active_course = courses[-1]["name"]
        return {
            "activeCourse": active_course,
            "courses": courses,
            "weeks": weeks,
            "canFinishCourse": can_finish_course,
        }

    def courses_and_syllabus(self) -> dict:
        return self.parse_student_courses(self._get_html("/student/courses"))

    def parse_tasks_board(self, html_text: str, is_advisor: bool = False) -> list[dict]:
        doc = _parse_doc(html_text)
        items = []
        for col in doc.xpath("//*[contains(@class,'kanban-column')]"):
            col_status = _first_txt(col, ".//*[contains(@class,'kanban-heading')]//b") or "Pending"
            for art in col.xpath(".//article[contains(@class,'task-board-card')]"):
                title = _first_txt(art, ".//h3") or "Task"
                due = _first_txt(art, ".//*[contains(@class,'task-due')]")
                desc = _first_txt(art, ".//p")
                st_name = _first_txt(art, ".//*[contains(@class,'task-student-name')]")
                tids = art.xpath(".//input[@name='task_id']/@value")
                tid = int(tids[0]) if tids and tids[0].isdigit() else None
                fb = _first_txt(art, ".//*[contains(@class,'advisor-note') or contains(@class,'task-feedback')]")
                repos = art.xpath(".//a[starts-with(@href,'http')]/@href")
                repo = repos[0] if repos else ""
                items.append({
                    "id": tid, "title": title, "due": due, "description": desc,
                    "status": col_status, "student_name": st_name, "feedback": fb, "repo": repo,
                    "submittable": (not is_advisor) and tid is not None and col_status.lower() != "completed",
                    "reviewable": is_advisor and tid is not None,
                })
        return items

    def tasks(self) -> list[dict]:
        return self.parse_tasks_board(self._get_html("/student/tasks"), is_advisor=False)

    def parse_reviews(self, html_text: str, is_advisor: bool = False) -> dict:
        doc = _parse_doc(html_text)
        txt = _txt(doc, sep=" | ")
        m_avg = re.search(r"OVERALL AVERAGE\s*\|\s*(\d+(?:\.\d+)?)", txt, re.I)
        m_next = re.search(r"NEXT REVIEW\s*\|\s*(\d+\s*\|\s*[A-Za-z]{3})\s*\|\s*([^|]+)", txt, re.I)
        next_rev = None
        if m_next:
            next_rev = {"dateFmt": m_next.group(1).replace("|", "").strip(), "title": m_next.group(2).strip()}

        items = []
        for art in doc.xpath("//article[contains(@class,'review-report-card')]"):
            kicker = _first_txt(art, ".//*[contains(@class,'section-kicker')]")
            wk_m = re.search(r"Week\s*(\d+)", kicker, re.I)
            wk = int(wk_m.group(1)) if wk_m else 0
            dt_fmt = kicker.split("·", 1)[1].strip() if "·" in kicker else kicker
            title = _first_txt(art, ".//h3") or "Review"
            tot_pct = _num_from(_first_txt(art, ".//*[contains(@class,'review-total-score')]//strong"))
            tot_raw = _first_txt(art, ".//*[contains(@class,'review-total-score')]//span")

            reviewer, reviewer_field, coordinator, student_name = "", "", "", ""
            for rl in art.xpath(".//*[contains(@class,'review-reviewer')]"):
                rt = _txt(rl)
                if rt.lower().startswith("reviewed by"):
                    body = rt[11:].strip()
                    if "·" in body:
                        reviewer, reviewer_field = [x.strip() for x in body.split("·", 1)]
                    else:
                        reviewer = body
                elif rt.lower().startswith("coordinated by"):
                    coordinator = rt[14:].strip()
                elif rt.lower().startswith("student:"):
                    student_name = rt[8:].strip()

            scores: dict[str, float] = {}
            for unit in art.xpath(".//*[contains(@class,'review-score-unit')]"):
                k = _first_txt(unit, ".//span").lower()
                v = _num_from(_first_txt(unit, ".//b"))
                if "tech" in k:
                    scores["technical"] = v
                elif "task" in k:
                    scores["task"] = v
                elif "att" in k:
                    scores["attendance"] = v
                elif "disc" in k:
                    scores["discipline"] = v

            rev_fb, adv_rem = "", ""
            for box in art.xpath(".//*[contains(@class,'review-feedback-box')]"):
                bt = _txt(box)
                pt = _first_txt(box, ".//p") or bt
                if "advisor" in bt.lower() or "remark" in bt.lower():
                    adv_rem = pt
                else:
                    rev_fb = pt

            items.append({
                "week": wk, "dateFmt": dt_fmt, "title": title, "student_name": student_name,
                "reviewer": reviewer, "reviewer_field": reviewer_field, "coordinator": coordinator,
                "pct": tot_pct, "total_str": tot_raw,
                "technical": scores.get("technical"), "task": scores.get("task"),
                "attendance": scores.get("attendance"), "discipline": scores.get("discipline"),
                "feedback": rev_fb, "remarks": adv_rem,
            })

        avg_pct = float(m_avg.group(1)) if m_avg else (round(sum(i["pct"] for i in items) / len(items), 1) if items else 0.0)
        return {"avgPct": avg_pct, "count": len(items), "nextReview": next_rev, "items": items}

    def reviews(self) -> dict:
        return self.parse_reviews(self._get_html("/student/reviews"), is_advisor=False)

    def parse_feedback(self, html_text: str) -> list[dict]:
        doc = _parse_doc(html_text)
        items = []
        for art in doc.xpath("//article[contains(@class,'feedback-card')]"):
            st = _first_txt(art, ".//*[contains(@class,'status-pill')]") or "Pending"
            title = _first_txt(art, ".//h3") or "Reflection"
            ps = [_txt(p) for p in art.xpath(".//p")]
            prompt = ps[0] if ps else ""
            resp = ps[1] if len(ps) > 1 else ""
            aids = art.xpath(".//input[@name='assignment_id']/@value")
            aid = int(aids[0]) if aids and aids[0].isdigit() else None
            m_due = re.search(r"Due\s+([0-9]{1,2}\s+[A-Za-z]{3}\s+[0-9]{4})", _txt(art))
            items.append({"id": aid, "title": title, "status": st, "prompt": prompt, "response": resp, "due": m_due.group(1) if m_due else ""})
        return items

    def feedback(self) -> list[dict]:
        return self.parse_feedback(self._get_html("/student/feedback"))

    def parse_student_softskills(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        rows = []
        for r in doc.xpath("//*[contains(@class,'soft-session-row')]"):
            dt_b = _first_txt(r, ".//*[contains(@class,'soft-session-date')]//b")
            dt_s = _first_txt(r, ".//*[contains(@class,'soft-session-date')]//small")
            title = _first_txt(r, ".//div//b")
            meta = _first_txt(r, ".//div//span")
            status = _first_txt(r, ".//*[contains(@class,'status-pill')]")
            rows.append({"dateFmt": f"{dt_b} {dt_s}".strip(), "topic": title, "meta": meta, "status": status})
        total = len(rows)
        present = sum(1 for x in rows if x["status"].lower() in ("present", "late"))
        absent = sum(1 for x in rows if x["status"].lower() == "absent")
        rate = round(present / total * 100, 1) if total else 0.0
        return {"total": total, "present": present, "absent": absent, "rate": rate, "sessions": rows[:15]}

    def softskills(self) -> dict:
        d = self.parse_student_softskills(self._get_html("/student/soft-skills"))
        try:
            ctx = self.student_live_context()
            d["upcoming"] = ctx.get("upcoming_softskills") or []
        except Exception:
            d["upcoming"] = []
        return d

    def student_live_context(self, student_id: int | None = None) -> dict:
        params = {"student_id": int(student_id)} if student_id else {}
        r = self._http.get("/api/student/live_context", params=params)
        self._check_session_response(r)
        return r.json()

    def parse_leaderboard(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        items = []
        my_rank = None
        for idx, art in enumerate(doc.xpath("//article[contains(@class,'leaderboard-line')]"), 1):
            rk = _int_from(_first_txt(art, ".//*[contains(@class,'leaderboard-rank')]"), idx)
            nm = _first_txt(art, ".//*[contains(@class,'leaderboard-person')]//b").replace("YOU", "").strip()
            is_you = "is-current-user" in (art.get("class") or "")
            if is_you:
                my_rank = rk
            sub = _first_txt(art, ".//*[contains(@class,'leaderboard-person')]//small")
            pts = _num_from(_first_txt(art, ".//*[contains(@class,'leaderboard-progress-label')]//b"))
            items.append({"rank": rk, "name": nm, "is_you": is_you, "meta": sub, "score": pts})
        return {"rank": my_rank, "items": items}

    def leaderboard(self) -> dict:
        return self.parse_leaderboard(self._get_html("/student/leaderboard"))

    def parse_fees(self, html_text: str, is_advisor: bool = False) -> dict:
        doc = _parse_doc(html_text)
        txt = _txt(doc, sep=" | ")
        m_out = re.search(r"OUTSTANDING BALANCE\s*\|\s*₹\s*([0-9,]+)", txt, re.I)
        m_paid = re.search(r"PAID SO FAR\s*\|\s*₹\s*([0-9,]+)", txt, re.I)
        items = []
        for tr in doc.xpath("//table//tbody/tr"):
            tds = [_txt(td) for td in tr.xpath("./td")]
            if is_advisor and len(tds) >= 6:
                items.append({
                    "student": tds[0], "title": tds[1], "amount": _int_from(tds[2]),
                    "fine": _int_from(tds[3]), "dueDate": tds[4], "status": tds[5],
                    "receipt": tds[6] if len(tds) > 6 else "", "isPaid": tds[5].lower() == "paid",
                })
            elif not is_advisor and len(tds) >= 5:
                items.append({
                    "title": tds[0], "amount": _int_from(tds[1]), "fine": _int_from(tds[2]),
                    "dueDate": tds[3], "status": tds[4], "receipt": tds[5] if len(tds) > 5 else "",
                    "isPaid": tds[4].lower() == "paid",
                })
        total_due = int(m_out.group(1).replace(",", "")) if m_out else sum(i["amount"] + i["fine"] for i in items if not i["isPaid"])
        total_paid = int(m_paid.group(1).replace(",", "")) if m_paid else sum(i["amount"] for i in items if i["isPaid"])
        return {"totalDue": total_due, "totalPaid": total_paid, "items": items}

    def fees(self, student_name: str = "") -> dict:
        if self.role in {"advisor", "admin"}:
            try:
                r = self._http.get("/api/fees_lookup", params={"student_name": student_name.strip()})
                self._check_session_response(r)
                return r.json()
            except Exception:
                if self.role == "advisor":
                    return self.parse_fees(self._get_html("/advisor/fees"), is_advisor=True)
                raise
        return self.parse_fees(self._get_html("/student/fees"), is_advisor=False)

    def parse_notifications(self, html_text: str) -> list[dict]:
        doc = _parse_doc(html_text)
        items, seen = [], set()
        for el in doc.xpath("//*[contains(@class,'notification-item')]"):
            title = _first_txt(el, ".//b")
            msg = _first_txt(el, ".//p")
            tm = _first_txt(el, ".//small | .//time | .//*[contains(@class,'notification-time')]")
            is_new = "notification-new" in (el.get("class") or "")
            k = (title, msg, tm)
            if k not in seen:
                seen.add(k)
                items.append({"title": title, "message": msg, "time": tm, "unread": is_new})
        return items[:12]

    def notifications(self) -> list[dict]:
        path = "/advisor/notifications" if self.role == "advisor" else "/student/notifications"
        return self.parse_notifications(self._get_html(path))

    # ==================== MESSAGING JSON API (BOTH ROLES) ====================
    def student_messages(self) -> dict:
        if not self.user_id:
            mdoc = _parse_doc(self._get_html("/student/messages", bypass_cache=True))
            sh = mdoc.xpath("//*[@data-chat-shell]")
            if sh:
                cu = sh[0].get("data-current-user") or ""
                if cu.isdigit():
                    self.user_id = int(cu)
        if not self.user_id:
            raise BridgeonError("Could not determine student conversation ID.")
        data = self._get_json(f"/api/conversations/{self.user_id}")
        data["student_id"] = self.user_id
        data["role"] = "student"
        return data

    def student_send_message(self, message: str) -> dict:
        if not self.user_id:
            self.student_messages()
        return self._post_json(f"/api/conversations/{self.user_id}", {"message": message.strip()}, "/student/messages")

    def advisor_conversations(self) -> list[dict]:
        j = self._get_json("/api/conversations")
        return j.get("conversations") or []

    def advisor_messages(self, student_id: int) -> dict:
        data = self._get_json(f"/api/conversations/{student_id}")
        data["student_id"] = int(student_id)
        data["role"] = "advisor"
        return data

    def advisor_send_message(self, student_id: int, message: str) -> dict:
        return self._post_json(f"/api/conversations/{student_id}", {"message": message.strip()}, "/advisor/messages")

    # ==================== STUDENT LIVE WRITE ACTIONS ====================
    def request_leave(self, dates: list[str], leave_type: str, description: str) -> dict:
        lt_map = {"sick": "Sick", "casual": "Casual", "emergency": "Emergency", "personal": "Personal"}
        lt = lt_map.get((leave_type or "casual").strip().lower(), "Casual")
        clean_dates = sorted({str(d)[:10] for d in dates if re.match(r"^\d{4}-\d{2}-\d{2}$", str(d)[:10])})
        if not clean_dates:
            raise BridgeonError("No valid dates were provided.")
        _, _, oks = self._post_form("/student/attendance", {
            "action": "request_leave",
            "selected_dates": ",".join(clean_dates),
            "leave_type": lt,
            "description": (description or "Requesting leave due to personal commitments.").strip(),
        })
        return {"ok": True, "dates": clean_dates, "leave_type": lt, "flash": oks[0] if oks else "Leave submitted."}

    def cancel_leave(self, leave_id: int) -> dict:
        _, _, oks = self._post_form("/student/leave", {"action": "cancel_leave", "leave_id": int(leave_id)})
        return {"ok": True, "leave_id": int(leave_id), "flash": oks[0] if oks else "Leave cancelled."}

    def submit_task(self, task_id: int, repository_url: str, submission_note: str = "") -> dict:
        _, _, oks = self._post_form("/student/tasks", {
            "action": "submit_task",
            "task_id": int(task_id),
            "repository_url": repository_url.strip(),
            "submission_note": submission_note.strip(),
        })
        return {"ok": True, "flash": oks[0] if oks else "Task submitted."}

    def mark_lesson_complete(self, lesson_id: int) -> dict:
        _, _, oks = self._post_form("/student/courses", {"action": "mark_lesson_complete", "lesson_id": int(lesson_id)})
        return {"ok": True, "flash": oks[0] if oks else "Lesson completed."}

    def finish_week(self, module_id: int) -> dict:
        _, _, oks = self._post_form("/student/courses", {"action": "finish_week", "module_id": int(module_id)})
        return {"ok": True, "flash": oks[0] if oks else "Week finished!"}

    def finish_course(self) -> dict:
        _, _, oks = self._post_form("/student/courses", {"action": "finish_course"})
        return {"ok": True, "flash": oks[0] if oks else "Course completed!"}

    def submit_feedback(self, assignment_id: int, response: str) -> dict:
        _, _, oks = self._post_form("/student/feedback", {
            "action": "submit_feedback",
            "assignment_id": int(assignment_id),
            "response": response.strip(),
        })
        return {"ok": True, "flash": oks[0] if oks else "Reflection submitted."}

    def mark_notifications_read(self) -> dict:
        path = "/advisor/notifications" if self.role == "advisor" else "/student/notifications"
        _, _, oks = self._post_form(path, {"action": "mark_notifications_read"})
        return {"ok": True, "flash": oks[0] if oks else "All notifications marked read."}

    # ==================== ADVISOR READ PARSERS ====================
    def parse_advisor_dashboard(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        metrics: dict[str, int] = {}
        for card in doc.xpath("//*[contains(@class,'metric-card')]"):
            t = _txt(card, sep=" | ")
            tl = t.lower()
            if "my students" in tl:
                metrics["students"] = _int_from(t)
            elif "pending leaves" in tl:
                metrics["pending_leaves"] = _int_from(t)
            elif "tasks to review" in tl:
                metrics["tasks_to_review"] = _int_from(t)
            elif "reports published" in tl:
                metrics["reports_published"] = _int_from(t)
        presence = []
        for row in doc.xpath("//*[contains(@class,'live-campus-panel')]//*[contains(@class,'presence') or contains(@class,'campus-row') or self::article or self::li]"):
            rt = _txt(row, sep=" · ")
            if rt and len(rt) > 4:
                presence.append(rt[:110])
        return {
            "advisor_name": self.user_name,
            "students_count": metrics.get("students", 0),
            "pending_leaves": metrics.get("pending_leaves", 0),
            "tasks_to_review": metrics.get("tasks_to_review", 0),
            "reports_published": metrics.get("reports_published", 0),
            "presence": presence[:10],
        }

    def advisor_dashboard(self) -> dict:
        d = self.parse_advisor_dashboard(self._get_html("/advisor/dashboard"))
        try:
            d["roster"] = self.advisor_students().get("students") or []
        except Exception:
            d["roster"] = []
        return d

    def parse_advisor_students(self, html_text: str, id_by_name: dict[str, int] | None = None) -> dict:
        doc = _parse_doc(html_text)
        id_by_name = id_by_name or {}
        courses = []
        for opt in doc.xpath("//select[@name='course_id']/option"):
            v = (opt.get("value") or "").strip()
            if v.isdigit():
                courses.append({"id": int(v), "name": _txt(opt)})
        students = []
        for tr in doc.xpath("//table//tbody/tr"):
            tds = tr.xpath("./td")
            if len(tds) < 5:
                continue
            name = _first_txt(tds[0], ".//b") or _txt(tds[0])
            email = _first_txt(tds[0], ".//small")
            course = _txt(tds[1])
            advisor = _txt(tds[2])
            prog = _int_from(_txt(tds[3]))
            status = _txt(tds[4])
            students.append({
                "id": id_by_name.get(name.lower()),
                "name": name, "email": email, "course": course,
                "advisor": advisor, "progress": prog, "status": status,
            })
        return {"students": students, "courses": courses}

    def advisor_students(self) -> dict:
        id_map: dict[str, int] = {}
        try:
            for c in self.advisor_conversations():
                if c.get("name") and c.get("student_id"):
                    id_map[c["name"].strip().lower()] = int(c["student_id"])
        except Exception:
            pass
        if not id_map:
            try:
                adoc = _parse_doc(self._get_html("/advisor/attendance"))
                for opt in adoc.xpath("//select[@name='student_id']/option"):
                    v = (opt.get("value") or "").strip()
                    if v.isdigit():
                        id_map[_txt(opt).lower()] = int(v)
            except Exception:
                pass
        return self.parse_advisor_students(self._get_html("/advisor/students"), id_by_name=id_map)

    def resolve_student(self, query: str) -> dict | None:
        q = (query or "").strip().lower()
        if not q:
            return None
        roster = self.advisor_students().get("students") or []
        for s in roster:
            if s["name"].lower() == q or s["email"].lower() == q:
                return s
        for s in roster:
            if q in s["name"].lower() or s["name"].lower() in q:
                return s
        for s in roster:
            first = s["name"].lower().split()[0]
            if first and (first in q or q in first):
                return s
        return None

    def advisor_leaves(self) -> list[dict]:
        return self.parse_leave_cards(self._get_html("/advisor/leave"), is_advisor=True)

    def parse_advisor_attendance(self, html_text: str) -> list[dict]:
        doc = _parse_doc(html_text)
        rows = []
        for tr in doc.xpath("//table//tbody/tr")[:24]:
            tds = [_txt(td) for td in tr.xpath("./td")]
            if len(tds) >= 5:
                rem = tds[5].split("Punch log")[0].strip() if len(tds) > 5 else ""
                rows.append({"student": tds[0], "date": tds[1], "status": tds[2], "check_in": tds[3], "check_out": tds[4], "remarks": rem[:90]})
        return rows

    def advisor_attendance(self) -> list[dict]:
        return self.parse_advisor_attendance(self._get_html("/advisor/attendance"))

    def advisor_tasks(self) -> list[dict]:
        return self.parse_tasks_board(self._get_html("/advisor/tasks"), is_advisor=True)

    def advisor_reviews(self) -> dict:
        return self.parse_reviews(self._get_html("/advisor/reviews"), is_advisor=True)

    def advisor_feedback(self) -> list[dict]:
        return self.parse_feedback(self._get_html("/advisor/feedback"))

    def parse_advisor_softskills(self, html_text: str) -> list[dict]:
        doc = _parse_doc(html_text)
        sessions = []
        for det in doc.xpath("//details[contains(@class,'session-accordion')]")[:12]:
            title = _first_txt(det, "./summary//b") or "Session"
            meta = _first_txt(det, "./summary//small")
            cat = _first_txt(det, "./summary/span[last()]")
            rows, sid = [], None
            for tr in det.xpath(".//tbody/tr"):
                tds = [_txt(td) for td in tr.xpath("./td")]
                if len(tds) >= 2:
                    rows.append({"student": tds[0], "status": tds[1], "remarks": tds[2] if len(tds) > 2 else ""})
                sids = tr.xpath(".//input[@name='session_id']/@value")
                if sids and sids[0].isdigit():
                    sid = int(sids[0])
            sessions.append({"id": sid, "title": title, "meta": meta, "category": cat, "attendance": rows})
        return sessions

    def advisor_softskills(self) -> list[dict]:
        return self.parse_advisor_softskills(self._get_html("/advisor/soft-skills"))

    def parse_advisor_courses(self, html_text: str) -> dict:
        doc = _parse_doc(html_text)
        courses = [{"id": int(o.get("value")), "name": _txt(o)} for o in doc.xpath("//select[@name='course_id']/option") if (o.get("value") or "").isdigit()]
        modules = [{"id": int(o.get("value")), "title": _txt(o)} for o in doc.xpath("//select[@name='module_id']/option") if (o.get("value") or "").isdigit()]
        return {"courses": courses, "modules": modules}

    def advisor_courses(self) -> dict:
        return self.parse_advisor_courses(self._get_html("/advisor/courses"))

    # ==================== ADVISOR LIVE WRITE ACTIONS ====================
    def advisor_decide_leave(self, leave_id: int, decision: str, advisor_note: str = "") -> dict:
        dec = "Approved" if "approv" in (decision or "").lower() else "Rejected"
        _, _, oks = self._post_form("/advisor/leave", {
            "action": "leave_decision", "leave_id": int(leave_id),
            "decision": dec, "advisor_note": advisor_note.strip(),
        })
        return {"ok": True, "decision": dec, "flash": oks[0] if oks else f"Leave {dec.lower()}."}

    def advisor_save_attendance(
        self, student_id: int, attendance_date: str, status: str,
        check_in: str = "", check_out: str = "", remarks: str = "",
    ) -> dict:
        st_map = {s.lower(): s for s in ATTENDANCE_STATUSES}
        st = st_map.get((status or "Present").strip().lower(), "Present")
        _, _, oks = self._post_form("/advisor/attendance", {
            "action": "save_attendance", "student_id": int(student_id),
            "attendance_date": str(attendance_date)[:10], "status": st,
            "check_in": check_in.strip(), "check_out": check_out.strip(), "remarks": remarks.strip(),
        })
        return {"ok": True, "status": st, "flash": oks[0] if oks else "Attendance saved."}

    def advisor_create_task(self, student_id: int, title: str, description: str = "", due_date: str = "") -> dict:
        _, _, oks = self._post_form("/advisor/tasks", {
            "action": "create_task", "student_id": int(student_id),
            "title": title.strip(), "description": description.strip(),
            "due_date": str(due_date)[:10] if due_date else "",
        })
        return {"ok": True, "flash": oks[0] if oks else "Task assigned."}

    def advisor_review_task(self, task_id: int, status: str, advisor_feedback: str = "") -> dict:
        st_map = {"in progress": "In Progress", "re-review": "Re-Review", "rereview": "Re-Review", "completed": "Completed", "complete": "Completed"}
        st = st_map.get((status or "Completed").strip().lower(), "Completed")
        _, _, oks = self._post_form("/advisor/tasks", {
            "action": "task_review", "task_id": int(task_id),
            "status": st, "advisor_feedback": advisor_feedback.strip(),
        })
        return {"ok": True, "flash": oks[0] if oks else "Task review saved."}

    def advisor_create_review(
        self, student_id: int, title: str, week: str, review_date: str, reviewer_name: str,
        technical_score: float, task_score: float, attendance_score: float, discipline_score: float,
        reviewer_feedback: str = "", remarks: str = "",
    ) -> dict:
        rname = REVIEWERS[1]["name"]
        rq = (reviewer_name or "").strip().lower()
        for r in REVIEWERS:
            if rq and (rq in r["name"].lower() or rq in r["field"].lower()):
                rname = r["name"]
                break
        _, _, oks = self._post_form("/advisor/reviews", {
            "action": "create_review", "student_id": int(student_id),
            "title": title.strip(), "week": str(week).strip(), "review_date": str(review_date)[:10],
            "reviewer_name": rname,
            "technical_score": str(min(10.0, max(0.0, float(technical_score)))),
            "task_score": str(min(10.0, max(0.0, float(task_score)))),
            "attendance_score": str(min(10.0, max(0.0, float(attendance_score)))),
            "discipline_score": str(min(10.0, max(0.0, float(discipline_score)))),
            "reviewer_feedback": reviewer_feedback.strip(), "remarks": remarks.strip(),
        })
        return {"ok": True, "reviewer": rname, "flash": oks[0] if oks else "Review report published."}

    def advisor_scheduled_reviews(self) -> list[dict]:
        r = self._http.get("/api/advisor/scheduled_reviews")
        self._check_session_response(r)
        return (r.json() or {}).get("items") or []

    def advisor_schedule_review(
        self, student_id: int, title: str, scheduled_date: str,
        week: str = "", reviewer_name: str = "", notes: str = "",
    ) -> dict:
        rname = ""
        rq = (reviewer_name or "").strip().lower()
        for r in REVIEWERS:
            if rq and (rq in r["name"].lower() or rq in r["field"].lower()):
                rname = r["name"]
                break
        _, _, oks = self._post_form("/advisor/reviews", {
            "action": "schedule_review",
            "student_id": int(student_id),
            "title": title.strip(),
            "week": week.strip(),
            "scheduled_date": str(scheduled_date)[:10],
            "reviewer_name": rname,
            "notes": notes.strip(),
        })
        return {"ok": True, "flash": oks[0] if oks else "Upcoming review assigned."}

    def advisor_update_scheduled_review(self, scheduled_id: int, status: str) -> dict:
        _, _, oks = self._post_form("/advisor/reviews", {
            "action": "update_scheduled_review",
            "scheduled_id": int(scheduled_id),
            "status": status,
        })
        return {"ok": True, "flash": oks[0] if oks else "Scheduled review updated."}

    def advisor_morning_sessions(self) -> dict:
        return self._get_json("/api/advisor/morning_sessions")

    def advisor_assign_morning_session(
        self, student_id: int, session_date: str, session_type: str, topic: str, notes: str = ""
    ) -> dict:
        _, _, oks = self._post_form("/advisor/morning", {
            "action": "assign_morning_session",
            "student_id": int(student_id),
            "session_date": str(session_date)[:10],
            "session_type": session_type.strip() or "Topic Presentation",
            "topic": topic.strip(),
            "notes": notes.strip(),
            "send_whatsapp": "1",
        })
        return {"ok": True, "flash": oks[0] if oks else "Morning session assigned & WhatsApp reminder sent."}

    def advisor_create_feedback(self, student_id: int, title: str, description: str = "", due_date: str = "") -> dict:
        _, _, oks = self._post_form("/advisor/feedback", {
            "action": "create_feedback", "student_id": int(student_id),
            "title": title.strip(), "description": description.strip(),
            "due_date": str(due_date)[:10] if due_date else "",
        })
        return {"ok": True, "flash": oks[0] if oks else "Feedback assigned."}

    def advisor_create_session(self, title: str, category: str, starts_at: str, trainer: str = "", location: str = "Bridgeon · Kakkanchery") -> dict:
        cat_map = {c.lower(): c for c in SOFT_CATEGORIES}
        cat = cat_map.get((category or "Communication").strip().lower(), "Communication")
        _, _, oks = self._post_form("/advisor/soft-skills", {
            "action": "create_session", "title": title.strip(), "category": cat,
            "starts_at": starts_at.strip(), "trainer": trainer.strip() or "Fathima Rishana",
            "location": location.strip(),
        })
        return {"ok": True, "flash": oks[0] if oks else "Soft-skill session scheduled."}

    def advisor_create_fee(self, student_id: int, label: str, amount: float, fine: float = 0.0, due_date: str = "") -> dict:
        _, _, oks = self._post_form("/advisor/fees", {
            "action": "create_fee", "student_id": int(student_id), "label": label.strip(),
            "amount": str(amount), "fine": str(fine or 0), "due_date": str(due_date)[:10] if due_date else "",
        })
        return {"ok": True, "flash": oks[0] if oks else "Fee record added."}

    def advisor_create_student(
        self, name: str, email: str, password: str, course_id: int,
        batch: str = "C72", phone: str = "", branch: str = "Kakkanchery",
        qualification: str = "", guardian_name: str = "", guardian_phone: str = "", address: str = "",
    ) -> dict:
        _, _, oks = self._post_form("/advisor/students", {
            "action": "create_student", "name": name.strip(), "email": email.strip().lower(),
            "password": password.strip(), "course_id": int(course_id), "batch": batch,
            "phone": phone, "branch": branch, "qualification": qualification,
            "guardian_name": guardian_name, "guardian_phone": guardian_phone, "address": address,
        })
        return {"ok": True, "flash": oks[0] if oks else "Student account created."}


class DemoBridgeonClient(BridgeonClient):
    """Offline Dual-Role Demo Client mirroring the exact seeded demo dataset from juv08.aiccloud.online."""

    def __init__(self, role: str = "student") -> None:
        super().__init__()
        r = str(role or "student").lower().strip()
        self.role = r if r in {"student", "advisor", "admin"} else "student"
        self._logged_in = True
        self.user_id = 1 if self.role == "admin" else (2 if self.role == "advisor" else 3)
        self.user_name = "Bridgeon Administrator" if self.role == "admin" else ("Athira Santhosh" if self.role == "advisor" else "Afham")
        self.user_email = "admin.kpi@bridgeon.local" if self.role == "admin" else ("athira.demo@gmail.com" if self.role == "advisor" else "afham.demo@gmail.com")

        self._roster = [
            {"id": 3, "name": "Afham", "email": "afham.demo@gmail.com", "course": "Data Science", "advisor": "Athira Santhosh", "progress": 70, "status": "Active"},
            {"id": 4, "name": "Irfan", "email": "irfan.demo@gmail.com", "course": "Data Science", "advisor": "Athira Santhosh", "progress": 50, "status": "Active"},
            {"id": 5, "name": "Nihal KP", "email": "nihal.kp.demo@gmail.com", "course": "Data Science AI/ML 2.0", "advisor": "Athira Santhosh", "progress": 80, "status": "Active"},
            {"id": 6, "name": "Farzan", "email": "farzan.demo@gmail.com", "course": "Foundation Course", "advisor": "Athira Santhosh", "progress": 40, "status": "Active"},
        ]
        self._threads: dict[int, list[dict]] = {
            3: [
                {"id": 13, "sender_id": 2, "sender_name": "Athira Santhosh", "message": "Hi Afham, your EDA project is moving in the right direction. Add a short section explaining data quality checks.", "created_at": "01:12 AM", "day_label": "Today", "is_read": True},
                {"id": 14, "sender_id": 3, "sender_name": "Afham", "message": "Sure ma'am, I will update the notebook before review.", "created_at": "09:15 AM", "day_label": "Today", "is_read": True},
            ],
            4: [{"id": 21, "sender_id": 2, "sender_name": "Athira Santhosh", "message": "Hi Irfan, please explain how you handled missing values in your churn notebook.", "created_at": "09:12 PM", "day_label": "Yesterday", "is_read": False}],
            5: [{"id": 22, "sender_id": 5, "sender_name": "Nihal KP", "message": "Ma'am, I completed Week 8 SQL tasks.", "created_at": "10:05 AM", "day_label": "Today", "is_read": False}],
            6: [{"id": 23, "sender_id": 6, "sender_name": "Farzan", "message": "Can I get feedback on my JavaScript quiz app?", "created_at": "11:20 AM", "day_label": "Today", "is_read": False}],
        }
        self._leaves: list[dict] = [
            {"id": 10, "student_name": "Afham", "student_email": "afham.demo@gmail.com", "leave_type": "Casual", "dates": "20 Dec 2026", "description": "Requesting casual leave due to personal commitments.", "advisor_note": "", "status": "Pending"},
            {"id": 11, "student_name": "Irfan", "student_email": "irfan.demo@gmail.com", "leave_type": "Casual", "dates": "23 Dec 2026", "description": "Requesting a day for a family commitment.", "advisor_note": "", "status": "Pending"},
            {"id": 12, "student_name": "Nihal KP", "student_email": "nihal.kp.demo@gmail.com", "leave_type": "Sick", "dates": "26 Dec 2026", "description": "Requesting a medical appointment day.", "advisor_note": "", "status": "Pending"},
            {"id": 13, "student_name": "Farzan", "student_email": "farzan.demo@gmail.com", "leave_type": "Casual", "dates": "22 Dec 2026", "description": "Need to attend an appointment outside the campus.", "advisor_note": "", "status": "Pending"},
        ]
        self._att_log = [
            {"student": "Afham", "date": "18 Dec 2026", "status": "Late", "check_in": "09:22 AM", "check_out": "05:00 PM", "work_time": "6h 8m", "remarks": "Demo attendance record"},
            {"student": "Irfan", "date": "18 Dec 2026", "status": "Late", "check_in": "09:18 AM", "check_out": "05:04 PM", "work_time": "6h 16m", "remarks": "Demo attendance record"},
            {"student": "Nihal KP", "date": "18 Dec 2026", "status": "Present", "check_in": "08:51 AM", "check_out": "04:52 PM", "work_time": "6h 31m", "remarks": ""},
            {"student": "Farzan", "date": "18 Dec 2026", "status": "Present", "check_in": "08:38 AM", "check_out": "04:52 PM", "work_time": "6h 44m", "remarks": ""},
        ]
        self._tasks = [
            {"id": 1, "title": "Capstone problem statement", "due": "02 Jan", "description": "Define target users, business problem and evaluation metric.", "status": "Pending", "student_name": "Afham", "feedback": "", "repo": "", "submittable": True, "reviewable": True},
            {"id": 2, "title": "Model deployment API", "due": "28 Dec", "description": "Create a FastAPI endpoint for a saved scikit-learn pipeline.", "status": "Pending", "student_name": "Afham", "feedback": "", "repo": "", "submittable": True, "reviewable": True},
            {"id": 3, "title": "House price regression project", "due": "15 Dec", "description": "End-to-end regression pipeline with feature engineering.", "status": "Submitted", "student_name": "Afham", "feedback": "", "repo": "https://github.com/AfhamAI/house-price", "submittable": True, "reviewable": True},
            {"id": 13, "title": "JavaScript quiz app", "due": "25 Dec", "description": "Build a small quiz with score tracking.", "status": "Submitted", "student_name": "Farzan", "feedback": "", "repo": "https://github.com/farzan/quiz-app", "submittable": False, "reviewable": True},
        ]
        self._reviews = [
            {"week": 19, "dateFmt": "10 Dec 2026", "title": "Capstone progress review", "student_name": "Afham", "reviewer": "Joseph Mathew", "reviewer_field": "Project & Capstone Reviewer", "coordinator": "Athira Santhosh", "pct": 70.2, "total_str": "28.1/40", "technical": 8.0, "task": 8.0, "attendance": 6.0, "discipline": 6.1, "feedback": "Steady progress. Focus on validating baseline metrics.", "remarks": "Keep consistent attendance."},
            {"week": 18, "dateFmt": "03 Dec 2026", "title": "EDA & Feature Engineering", "student_name": "Afham", "reviewer": "Anjali Nair", "reviewer_field": "Python & Data Science", "coordinator": "Athira Santhosh", "pct": 85.0, "total_str": "34.0/40", "technical": 8.5, "task": 9.0, "attendance": 8.5, "discipline": 8.0, "feedback": "Strong visualizations and clean pipeline.", "remarks": "Great work."},
        ]
        self._completed_lessons: set[int] = set()
        self._notifs = [
            {"title": "Leave request pending", "message": "Athira will review your upcoming leave request.", "time": "18 Dec 2026 · 01:12 AM", "unread": True},
            {"title": "Review score updated", "message": "Your Week 19 review report has been published.", "time": "17 Dec 2026 · 01:12 AM", "unread": True},
        ]

    def profile(self) -> dict:
        if self.role == "admin":
            return {"name": "Bridgeon Administrator", "email": "admin.kpi@bridgeon.local", "role": "admin", "status": "Active"}
        if self.role == "advisor":
            return {"name": "Athira Santhosh", "email": "athira.demo@gmail.com", "role": "advisor", "assigned_count": len(self._roster), "students": [s["name"] for s in self._roster], "status": "Active"}
        return {"name": "Afham", "email": "afham.demo@gmail.com", "batch": "C72", "course": "Data Science", "advisor": "Athira Santhosh", "branch": "Kakkanchery", "phone": "+91 98765 01234", "qualification": "Plus Two · 2026", "joining": "27 Apr 2026", "program_month": "7/10", "status": "Active", "role": "student"}

    def dashboard(self) -> dict:
        return {"name": "Afham", "course": "Data Science", "week_label": "Week 8 of 10", "month_label": "7/10", "attendance_pct": 96.0, "present_days": 159, "review_avg": 80.6, "review_count": 19, "course_pct": 70.0, "weeks_label": "7/10", "pending_fees": 33240, "open_dues": 5}

    def attendance(self) -> dict:
        return {"pct": 96.0, "present": 159, "late": 21, "half_day": 8, "excused": 6, "absent": 9, "rows": [r for r in self._att_log if r["student"] == "Afham"]}

    def leaves(self) -> list[dict]:
        return [dict(x, cancellable=(x["status"] == "Pending"), decidable=False) for x in self._leaves if x["student_name"] == "Afham"]

    def courses_and_syllabus(self) -> dict:
        days8 = [
            {"day": "DAY 1", "title": "K-Means clustering and elbow method", "description": "Partition unlabeled data and pick optimal K.", "completed": 801 in self._completed_lessons, "lesson_id": None if 801 in self._completed_lessons else 801},
            {"day": "DAY 2", "title": "Hierarchical clustering & dendrograms", "description": "Agglomerative clustering and linkage choices.", "completed": 802 in self._completed_lessons, "lesson_id": None if 802 in self._completed_lessons else 802},
            {"day": "DAY 3", "title": "DBSCAN & density-based anomalies", "description": "Detect clusters of arbitrary shape and noise points.", "completed": 803 in self._completed_lessons, "lesson_id": None if 803 in self._completed_lessons else 803},
            {"day": "DAY 4", "title": "PCA & dimensionality reduction", "description": "Variance retention, eigenvectors, and scree plots.", "completed": 804 in self._completed_lessons, "lesson_id": None if 804 in self._completed_lessons else 804},
            {"day": "DAY 5", "title": "Model explainability with SHAP", "description": "Global and local feature attribution.", "completed": 805 in self._completed_lessons, "lesson_id": None if 805 in self._completed_lessons else 805},
            {"day": "DAY 6", "title": "Practical lab: Customer segmentation", "description": "End-to-end clustering pipeline on retail data.", "completed": 806 in self._completed_lessons, "lesson_id": None if 806 in self._completed_lessons else 806},
            {"day": "DAY 7", "title": "Recap & checkpoint quiz", "description": "Review clustering metrics and silhouette score.", "completed": 807 in self._completed_lessons, "lesson_id": None if 807 in self._completed_lessons else 807},
        ]
        done8 = sum(1 for d in days8 if d["completed"])
        return {
            "activeCourse": "Data Science",
            "courses": [
                {"name": "Foundation Course", "status": "Completed", "description": "HTML, CSS, JS, Git basics"},
                {"name": "Data Science AI/ML 2.0", "status": "Completed", "description": "Python, SQL, Power BI, Math Foundation"},
                {"name": "Data Science", "status": "In Progress", "description": "Applied Data Science, ML, Deployment & Capstone"},
            ],
            "weeks": [
                {"number": 7, "title": "Week 07 · Supervised Learning & Ensemble Models", "status": "Completed", "progress": "7/7", "finish_module_id": None, "days": []},
                {"number": 8, "title": "Week 08 · Unsupervised learning & model insight", "status": "Open", "progress": f"{done8}/7", "finish_module_id": 8 if done8 == 7 else None, "days": days8},
                {"number": 9, "title": "Week 09 · Time series & model deployment", "status": "Locked", "progress": "0/7", "finish_module_id": None, "days": []},
            ],
            "canFinishCourse": False,
        }

    def tasks(self) -> list[dict]:
        return [t for t in self._tasks if t["student_name"] == "Afham"]

    def reviews(self) -> dict:
        return {"avgPct": 80.6, "count": 19, "nextReview": {"dateFmt": "21 Dec", "title": "Unsupervised Learning Project"}, "items": self._reviews}

    def feedback(self) -> list[dict]:
        return [
            {"id": 1, "title": "Career readiness checklist", "status": "Pending", "prompt": "Review your resume, GitHub and LinkedIn profile.", "response": "", "due": "25 Dec 2026"},
            {"id": 2, "title": "Project reflection · EDA", "status": "Completed", "prompt": "Reflect on your data cleaning choices.", "response": "Validated missing values before visualisation.", "due": "19 Dec 2026"},
        ]

    def softskills(self) -> dict:
        return {"total": 46, "present": 18, "absent": 28, "rate": 39.1, "sessions": [
            {"dateFmt": "08 Dec", "topic": "Workplace etiquette", "meta": "Career readiness · Shamna Nasreen · Kakkanchery", "status": "Absent"},
            {"dateFmt": "03 Dec", "topic": "Presentation skills", "meta": "Communication · Fathima Rishana · Kakkanchery", "status": "Present"},
        ]}

    def leaderboard(self) -> dict:
        return {"rank": 1, "items": [
            {"rank": 1, "name": "Afham", "is_you": True, "meta": "C72 · Data Science", "score": 612.6},
            {"rank": 2, "name": "Nihal KP", "is_you": False, "meta": "AIML-26B · Data Science AI/ML 2.0", "score": 397.2},
            {"rank": 3, "name": "Irfan", "is_you": False, "meta": "C72 · Data Science", "score": 345.0},
            {"rank": 4, "name": "Farzan", "is_you": False, "meta": "F12 · Foundation Course", "score": 210.5},
        ]}

    def fees(self) -> dict:
        return {"totalDue": 33240, "totalPaid": 114320, "items": [
            {"student": "Afham", "title": "Month 8 Instalment", "amount": 6648, "fine": 0, "dueDate": "03 Jan 2027", "status": "Pending", "receipt": "", "isPaid": False},
            {"student": "Afham", "title": "Course fee", "amount": 13600, "fine": 0, "dueDate": "27 Apr 2026", "status": "Paid", "receipt": "BG/26-27/0694", "isPaid": True},
        ]}

    def notifications(self) -> list[dict]:
        return list(self._notifs)

    def student_messages(self) -> dict:
        msgs = [dict(m, mine=(m["sender_id"] == 3)) for m in self._threads[3]]
        return {"student_id": 3, "student_name": "Afham", "advisor_name": "Athira Santhosh", "role": "student", "messages": msgs}

    def student_send_message(self, message: str) -> dict:
        nid = max((m["id"] for m in self._threads[3]), default=100) + 1
        self._threads[3].append({"id": nid, "sender_id": 3, "sender_name": "Afham", "message": message.strip(), "created_at": _now_ist().strftime("%I:%M %p"), "day_label": "Today", "is_read": False})
        return {"ok": True, "id": nid}

    def request_leave(self, dates: list[str], leave_type: str, description: str) -> dict:
        lt = leave_type.title() if leave_type.title() in LEAVE_TYPES else "Casual"
        nid = max((x["id"] for x in self._leaves), default=20) + 1
        self._leaves.insert(0, {"id": nid, "student_name": "Afham", "student_email": "afham.demo@gmail.com", "leave_type": lt, "dates": ", ".join(dates), "description": description, "advisor_note": "", "status": "Pending"})
        return {"ok": True, "dates": dates, "leave_type": lt, "flash": "Leave submitted."}

    def cancel_leave(self, leave_id: int) -> dict:
        self._leaves = [x for x in self._leaves if x["id"] != int(leave_id)]
        return {"ok": True, "leave_id": int(leave_id)}

    def mark_lesson_complete(self, lesson_id: int) -> dict:
        self._completed_lessons.add(int(lesson_id))
        return {"ok": True}

    def finish_week(self, module_id: int) -> dict:
        return {"ok": True}

    def mark_notifications_read(self) -> dict:
        for n in self._notifs:
            n["unread"] = False
        return {"ok": True}

    def advisor_dashboard(self) -> dict:
        pend_lv = sum(1 for x in self._leaves if x["status"] == "Pending")
        pend_tk = sum(1 for x in self._tasks if x["status"] == "Submitted")
        return {"advisor_name": "Athira Santhosh", "students_count": len(self._roster), "pending_leaves": pend_lv, "tasks_to_review": pend_tk, "reports_published": 46, "roster": self._roster, "presence": [f"{s['name']} · {s['course']} · Active" for s in self._roster]}

    def advisor_students(self) -> dict:
        return {"students": list(self._roster), "courses": [{"id": 1, "name": "Foundation Course"}, {"id": 2, "name": "Data Science AI/ML 2.0"}, {"id": 3, "name": "Data Science"}]}

    def advisor_conversations(self) -> list[dict]:
        out = []
        for s in self._roster:
            th = self._threads.get(s["id"]) or []
            last = th[-1] if th else None
            unread = sum(1 for m in th if m["sender_id"] != 2 and not m.get("is_read"))
            out.append({"student_id": s["id"], "name": s["name"], "last_message": last["message"] if last else "Start a conversation", "last_message_time": last["created_at"] if last else "", "unread": unread})
        return out

    def advisor_messages(self, student_id: int) -> dict:
        st = next((s for s in self._roster if s["id"] == int(student_id)), None)
        if not st:
            raise BridgeonError("Student not found in your roster.")
        for m in self._threads.get(st["id"], []):
            if m["sender_id"] != 2:
                m["is_read"] = True
        msgs = [dict(m, mine=(m["sender_id"] == 2)) for m in self._threads.get(st["id"], [])]
        return {"student_id": st["id"], "student_name": st["name"], "advisor_name": "Athira Santhosh", "role": "advisor", "messages": msgs}

    def advisor_send_message(self, student_id: int, message: str) -> dict:
        sid = int(student_id)
        nid = max((m["id"] for m in self._threads.get(sid, [])), default=200) + 1
        self._threads.setdefault(sid, []).append({"id": nid, "sender_id": 2, "sender_name": "Athira Santhosh", "message": message.strip(), "created_at": _now_ist().strftime("%I:%M %p"), "day_label": "Today", "is_read": False})
        return {"ok": True, "id": nid}

    def advisor_leaves(self) -> list[dict]:
        return [dict(x, cancellable=False, decidable=(x["status"] == "Pending")) for x in self._leaves]

    def advisor_decide_leave(self, leave_id: int, decision: str, advisor_note: str = "") -> dict:
        dec = "Approved" if "approv" in (decision or "").lower() else "Rejected"
        for lv in self._leaves:
            if lv["id"] == int(leave_id):
                lv["status"] = dec
                lv["advisor_note"] = advisor_note
                return {"ok": True, "decision": dec}
        raise BridgeonError("Leave request not found.")

    def advisor_attendance(self) -> list[dict]:
        return list(self._att_log)

    def advisor_save_attendance(self, student_id: int, attendance_date: str, status: str, check_in: str = "", check_out: str = "", remarks: str = "") -> dict:
        st = next((s for s in self._roster if s["id"] == int(student_id)), {"name": "Student"})
        self._att_log.insert(0, {"student": st["name"], "date": attendance_date, "status": status, "check_in": check_in or "09:00 AM", "check_out": check_out or "05:00 PM", "remarks": remarks})
        return {"ok": True, "status": status}

    def advisor_tasks(self) -> list[dict]:
        return list(self._tasks)

    def advisor_create_task(self, student_id: int, title: str, description: str = "", due_date: str = "") -> dict:
        st = next((s for s in self._roster if s["id"] == int(student_id)), {"name": "Student"})
        nid = max((t["id"] for t in self._tasks), default=50) + 1
        self._tasks.insert(0, {"id": nid, "title": title, "due": due_date or "Soon", "description": description, "status": "Pending", "student_name": st["name"], "feedback": "", "repo": "", "submittable": True, "reviewable": True})
        return {"ok": True}

    def advisor_review_task(self, task_id: int, status: str, advisor_feedback: str = "") -> dict:
        for t in self._tasks:
            if t["id"] == int(task_id):
                t["status"] = status
                t["feedback"] = advisor_feedback
        return {"ok": True}

    def advisor_reviews(self) -> dict:
        return {"avgPct": 78.4, "count": len(self._reviews), "nextReview": None, "items": list(self._reviews)}

    def advisor_create_review(self, student_id: int, title: str, week: str, review_date: str, reviewer_name: str, technical_score: float, task_score: float, attendance_score: float, discipline_score: float, reviewer_feedback: str = "", remarks: str = "") -> dict:
        st = next((s for s in self._roster if s["id"] == int(student_id)), {"name": "Student"})
        tot = technical_score + task_score + attendance_score + discipline_score
        self._reviews.insert(0, {"week": _int_from(week, 20), "dateFmt": review_date, "title": title, "student_name": st["name"], "reviewer": reviewer_name, "reviewer_field": "Subject Reviewer", "coordinator": "Athira Santhosh", "pct": round(tot / 40 * 100, 1), "total_str": f"{tot:.1f}/40", "technical": technical_score, "task": task_score, "attendance": attendance_score, "discipline": discipline_score, "feedback": reviewer_feedback, "remarks": remarks})
        return {"ok": True}

    def advisor_feedback(self) -> list[dict]:
        return self.feedback()

    def advisor_create_feedback(self, student_id: int, title: str, description: str = "", due_date: str = "") -> dict:
        return {"ok": True}

    def advisor_softskills(self) -> list[dict]:
        return [{"id": 1, "title": "Workplace etiquette", "meta": "08 Dec 2026 · 10:00 AM · Shamna Nasreen", "category": "Career readiness", "attendance": [{"student": "Afham", "status": "Absent", "remarks": ""}, {"student": "Nihal KP", "status": "Present", "remarks": "Active"}]}]

    def advisor_create_session(self, title: str, category: str, starts_at: str, trainer: str = "", location: str = "") -> dict:
        return {"ok": True}

    def advisor_create_fee(self, student_id: int, label: str, amount: float, fine: float = 0.0, due_date: str = "") -> dict:
        return {"ok": True}

    def advisor_courses(self) -> dict:
        return {"courses": [{"id": 1, "name": "Foundation Course"}, {"id": 2, "name": "Data Science AI/ML 2.0"}, {"id": 3, "name": "Data Science"}], "modules": []}

    def advisor_create_student(self, *a, **kw) -> dict:
        return {"ok": True}
