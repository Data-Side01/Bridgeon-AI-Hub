"""
kpi_engine.py — 1:1 Python port of static/admin_kpi/assets/engine.js.
Reads window.__DATA__ from static/admin_kpi/assets/data.js and supports full filter slicing
(Period preset, Year/Half/Quarter/Month, From/To, Team Lead, Advisor, Batch, Work Mode, Intern).
"""
from __future__ import annotations
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
DATA_JS_PATH = Path(__file__).resolve().parent.parent / "static" / "admin_kpi" / "assets" / "data.js"

PRESETS = [
    "Show All", "Last 7 Days", "Last 2 Weeks", "Last 30 Days",
    "This Week", "Last Week", "This Month", "Last Month",
]


def _nn(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, float) and math.isnan(v):
        return False
    return True


def _num(v: Any) -> float:
    return float(v) if _nn(v) else 0.0


def _divide(a: Any, b: Any) -> float | None:
    if not _nn(a) or not _nn(b) or float(b) == 0.0:
        return None
    return float(a) / float(b)


def _avg(arr: list[Any]) -> float | None:
    vals = [float(x) for x in arr if _nn(x)]
    return (sum(vals) / len(vals)) if vals else None


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def _pct_str(v: float | None, decimals: int = 1) -> str:
    return f"{v * 100:.{decimals}f}%" if _nn(v) else "—"


def _to_objs(tbl: dict) -> list[dict]:
    cols = tbl["cols"]
    return [dict(zip(cols, row)) for row in tbl["rows"]]


class KPIStore:
    def __init__(self, data_js: Path = DATA_JS_PATH) -> None:
        raw_txt = data_js.read_text(encoding="utf-8")
        json_txt = raw_txt.split("window.__DATA__=", 1)[1].rstrip(";\r\n ")
        data = json.loads(json_txt)
        self.meta = data.get("meta", {})
        self.advisors = _to_objs(data["DIM_Advisor"])
        self.team_leads = _to_objs(data["DIM_TeamLead"])
        self.interns = _to_objs(data["DIM_Intern"])
        self.dates = _to_objs(data["DIM_Date"])
        self.ie = _to_objs(data["FACT_Intern_Evaluation"])
        self.ae = _to_objs(data["FACT_Advisor_Evaluation"])
        self.kpis = _to_objs(data["KPI_Contribution"])

        self.adv_by_id = {a["Advisor_ID"]: a for a in self.advisors}
        self.tl_by_id = {t["TeamLead_ID"]: t for t in self.team_leads}
        self.intern_by_id = {i["Intern_ID"]: i for i in self.interns}
        self.date_index = {d["Date"]: d for d in self.dates}
        self.min_date = self.dates[0]["Date"]
        self.max_date = self.dates[-1]["Date"]

    def intern_active(self, intern_id: str) -> bool:
        i = self.intern_by_id.get(intern_id)
        return bool(i and i.get("Active") is True)

    @staticmethod
    def preset_range(preset: str, today_str: str | None = None) -> tuple[str, str] | None:
        if today_str:
            t = date.fromisoformat(today_str)
        else:
            t = datetime.now(IST).date()
        wd = t.weekday()  # Mon=0
        week_start = t - timedelta(days=wd)
        month_start = t.replace(day=1)
        last_month_end = month_start - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)
        mapping = {
            "Last 7 Days": (t - timedelta(days=6), t),
            "Last 2 Weeks": (t - timedelta(days=13), t),
            "Last 30 Days": (t - timedelta(days=29), t),
            "This Week": (week_start, t),
            "Last Week": (week_start - timedelta(days=7), week_start - timedelta(days=1)),
            "This Month": (month_start, t),
            "Last Month": (last_month_start, last_month_end),
        }
        rng = mapping.get(preset)
        return (rng[0].isoformat(), rng[1].isoformat()) if rng else None

    def resolve_filters(self, raw: dict[str, Any] | None = None) -> dict[str, Any]:
        raw = dict(raw or {})
        F: dict[str, Any] = {
            "preset": raw.get("preset") or "Show All",
            "from": raw.get("from") or "",
            "to": raw.get("to") or "",
            "year": str(raw.get("year") or ""),
            "half": raw.get("half") or "",
            "quarter": raw.get("quarter") or "",
            "month": raw.get("month") or "",
            "tl": list(raw.get("tl") or []),
            "adv": list(raw.get("adv") or []),
            "batch": list(raw.get("batch") or []),
            "mode": list(raw.get("mode") or []),
            "intern": list(raw.get("intern") or []),
        }
        # Friendly name resolution
        if raw.get("team_lead"):
            q = str(raw["team_lead"]).strip().lower()
            matched = [t["TeamLead_ID"] for t in self.team_leads if q in t["TeamLead_Name"].lower() or q == t["TeamLead_ID"].lower()]
            if matched:
                F["tl"] = matched
        if raw.get("advisor"):
            q = str(raw["advisor"]).strip().lower()
            matched = [a["Advisor_ID"] for a in self.advisors if q in a["Advisor_Name"].lower() or q == a["Advisor_ID"].lower()]
            if matched:
                F["adv"] = matched
        if raw.get("batch_name"):
            q = str(raw["batch_name"]).strip().lower()
            batches = sorted({i["Batch"] for i in self.interns if i.get("Batch")})
            matched = [b for b in batches if q in b.lower()]
            if matched:
                F["batch"] = matched
        if raw.get("work_mode"):
            q = str(raw["work_mode"]).strip().lower()
            modes = sorted({i["Work_Mode"] for i in self.interns if i.get("Work_Mode")})
            matched = [m for m in modes if q in m.lower()]
            if matched:
                F["mode"] = matched
        if raw.get("intern_name"):
            q = str(raw["intern_name"]).strip().lower()
            matched = [i["Intern_ID"] for i in self.interns if q in i["Intern_Name"].lower() or q == i["Intern_ID"].lower()]
            if matched:
                F["intern"] = matched
        if F["preset"] not in PRESETS:
            for p in PRESETS:
                if F["preset"].lower() == p.lower():
                    F["preset"] = p
                    break
            else:
                F["preset"] = "Show All"
        return F

    def scope(self, F: dict[str, Any], opt: dict[str, Any] | None = None) -> dict[str, Any]:
        opt = opt or {}
        preset = F.get("preset")
        rng = self.preset_range(preset, opt.get("today")) if preset and preset != "Show All" else None
        date_active = bool(
            rng or F.get("from") or F.get("to") or F.get("year") or F.get("half")
            or F.get("quarter") or F.get("month") or opt.get("date") or opt.get("bucket")
        )
        date_set: set[str] | None = None
        if date_active:
            date_set = set()
            for d in self.dates:
                ds = d["Date"]
                if rng and (ds < rng[0] or ds > rng[1]):
                    continue
                if F.get("from") and ds < F["from"]:
                    continue
                if F.get("to") and ds > F["to"]:
                    continue
                if F.get("year") and str(d["Cal Year"]) != str(F["year"]):
                    continue
                if F.get("half") and d["Cal Half"] != F["half"]:
                    continue
                if F.get("quarter") and d["Cal Quarter"] != F["quarter"]:
                    continue
                if F.get("month") and d["Cal Month"].lower() != str(F["month"]).lower():
                    continue
                if opt.get("date") and ds != opt["date"]:
                    continue
                if opt.get("bucket") and d["Month_Biweekly"] != opt["bucket"]:
                    continue
                date_set.add(ds)

        tl_sel = set(F["tl"]) if (not opt.get("clearTL") and F.get("tl")) else None
        tl_ids = tl_sel if tl_sel is not None else {t["TeamLead_ID"] for t in self.team_leads}
        adv_opt = opt.get("advisor")
        adv_sel = {adv_opt} if isinstance(adv_opt, str) else (set(adv_opt) if adv_opt else (set(F["adv"]) if F.get("adv") else None))
        adv_filtered = bool(tl_sel is not None or adv_sel is not None)
        advisor_ids = {
            a["Advisor_ID"]
            for a in self.advisors
            if (tl_sel is None or a["TeamLead_ID"] in tl_sel) and (adv_sel is None or a["Advisor_ID"] in adv_sel)
        }

        i_opt = opt.get("intern")
        i_sel = {i_opt} if isinstance(i_opt, str) else (set(i_opt) if i_opt else (set(F["intern"]) if F.get("intern") else None))
        b_sel = set(F["batch"]) if F.get("batch") else None
        m_sel = set(F["mode"]) if F.get("mode") else None
        intern_filtered = bool(i_sel is not None or b_sel is not None or m_sel is not None)
        intern_set = (
            {
                i["Intern_ID"]
                for i in self.interns
                if (i_sel is None or i["Intern_ID"] in i_sel)
                and (b_sel is None or i["Batch"] in b_sel)
                and (m_sel is None or i["Work_Mode"] in m_sel)
            }
            if intern_filtered
            else None
        )

        ie = [
            r for r in self.ie
            if (date_set is None or r["Evaluation_Date"] in date_set)
            and (not adv_filtered or r["Advisor_ID"] in advisor_ids)
            and (intern_set is None or r["Intern_ID"] in intern_set)
        ]
        ae = [
            r for r in self.ae
            if (date_set is None or r["Evaluation_Date"] in date_set)
            and (not adv_filtered or r["Advisor_ID"] in advisor_ids)
        ]
        return {
            "F": F,
            "tl_ids": tl_ids,
            "advisor_ids": advisor_ids,
            "intern_set": intern_set,
            "ie": ie,
            "ae": ae,
        }

    # ---------- Intern-side row helpers ----------
    @staticmethod
    def _attendance_row(r: dict) -> float | None:
        v = _divide(r["Present_Days"] + r["Half_Days"] * 0.3 + r["Late_Count"] * 0.5 - r["Unexcused_Leave"], r["Working_Days"])
        return max(0.0, _num(v))

    @staticmethod
    def _discipline_row(r: dict) -> float:
        if r["Total_Issues"] == 0:
            return 1.0
        res = _divide(r["Resolved_Issues"], r["Total_Issues"]) or 0.0
        rep = 1.0 - (_divide(r["Repeat_Issues"], r["Total_Issues"]) or 0.0)
        return max(0.0, res * 0.6 + rep * 0.4)

    @staticmethod
    def _band(raw: float | None) -> str | None:
        if not _nn(raw):
            return None
        s = float(raw) / 2.0
        if s < 4:
            return "Critical"
        if s < 6:
            return "Weak"
        if s < 8:
            return "Pass"
        return "Excellent"

    @classmethod
    def _risk_status(cls, rows: list[dict]) -> str | None:
        if not rows:
            return None
        cur_vals = [r["Current_Score"] for r in rows if _nn(r["Current_Score"])]
        prev_vals = [r["Previous_Score"] for r in rows if _nn(r["Previous_Score"])]
        cb = cls._band(max(cur_vals)) if cur_vals else None
        pb = cls._band(max(prev_vals)) if prev_vals else None
        imm = None if cb is None else (1 if (cb == "Critical" or (pb == "Weak" and cb == "Weak")) else 0)
        att = _avg([cls._attendance_row(r) for r in rows])
        att_f = None if att is None else (1 if att < 0.75 else 0)
        ac_f = None if cb is None else (1 if cb == "Weak" else 0)
        disc = _avg([cls._discipline_row(r) for r in rows])
        rep = sum(_num(r["Repeat_Issues"]) for r in rows)
        di_f = 1 if (disc is not None and disc < 0.75) or rep > 0 else 0
        mod = (None if (att_f is None and ac_f is None and di_f is None) else _num(att_f) + _num(ac_f) + _num(di_f))
        if imm is None and mod is None:
            return None
        if imm == 1 or (mod is not None and mod >= 2):
            return "At Risk"
        if mod == 1:
            return "Monitor"
        return "Healthy"

    def measures(self, S: dict[str, Any]) -> dict[str, Any]:
        ie = S["ie"]
        ae = S["ae"]
        by_intern: dict[str, list[dict]] = {}
        for r in ie:
            by_intern.setdefault(r["Intern_ID"], []).append(r)
        active_interns = [iid for iid in by_intern if self.intern_active(iid)]
        students_handled = len(active_interns)

        at_risk = 0
        monitored = 0
        for iid in active_interns:
            rows = by_intern[iid]
            last_dt = max(r["Evaluation_Date"] for r in rows)
            st = self._risk_status([r for r in rows if r["Evaluation_Date"] == last_dt])
            if st == "At Risk":
                at_risk += 1
            elif st == "Monitor":
                monitored += 1
        at_risk_pct = (at_risk / students_handled) if students_handled else None
        risk_score = None if at_risk_pct is None else max(0.0, 1.0 - at_risk_pct)

        total_interns = sum(
            1 for i in self.interns
            if i.get("Active") is True
            and i["Advisor_ID"] in S["advisor_ids"]
            and (S["intern_set"] is None or i["Intern_ID"] in S["intern_set"])
        )
        total_advisors = sum(
            1 for a in self.advisors
            if a.get("Active") is True
            and a["TeamLead_ID"] in S["tl_ids"]
            and a["Advisor_ID"] in S["advisor_ids"]
        )
        evaluated_ids = {
            r["Intern_ID"] for r in ie
            if (i := self.intern_by_id.get(r["Intern_ID"])) and i.get("Active") is True and i["Advisor_ID"] in S["advisor_ids"]
        }
        coverage = (len(evaluated_ids) / total_interns) if total_interns else None

        attendance = _avg([self._attendance_row(r) for r in ie])
        discipline = _avg([self._discipline_row(r) for r in ie])
        acad_raw = _avg([r["Academic_API_Score"] for r in ie])
        academic = (acad_raw / 100.0) if _nn(acad_raw) else None
        career = _avg([
            (0.4 if r["LinkedIn_Reviewed"] else 0.0)
            + (0.3 if r["GitHub_Reviewed (3 in a weak)"] else 0.0)
            + (0.3 if r["LeetCode_Completed"] else 0.0)
            for r in ie
        ])
        compliance = _avg([
            (0.5 if r["Meeting_Conducted_Last_2_Weeks"] else 0.0)
            + (0.5 if r["Completed_LMS_Updates"] else 0.0)
            for r in ie
        ])
        softskill = _avg([_divide(r["SoftSkill_Sessions_Attended"], r["Total_SoftSkill_Sessions"]) for r in ie])

        iw = [(attendance, 20), (discipline, 15), (academic, 25), (career, 15), (compliance, 10), (risk_score, 10), (softskill, 5)]
        iw_den = sum(w for v, w in iw if _nn(v))
        intern_score = None if iw_den == 0 else sum(_num(v) * w for v, w in iw) / iw_den

        rate = lambda v: v / 10.0
        k1_base = _avg([
            (lambda ds, hs: hs if ds is None else (ds if hs is None else 0.5 * ds + 0.5 * hs))(
                (lambda raw: None if raw is None else _clamp01(raw))(
                    _divide(r["Present_Days"] + 0.3 * r["Half_Days"] + 0.5 * r["Late_Count"] - r["Unexcused_Leave"], r["Working_Days"] - r["Excused_Leave"])
                ),
                (lambda hr: None if hr is None else min(1.0, hr))(_divide(r["Actual_Work_Hours"], r["Expected_Work_Hours"])),
            )
            for r in ae
        ])
        actual_work_hours = round(sum(_num(r["Actual_Work_Hours"]) for r in ae), 1) if ae else 0.0
        expected_work_hours = round(sum(_num(r["Expected_Work_Hours"]) for r in ae), 1) if ae else 0.0
        if k1_base is None:
            k1 = None
        else:
            ot = _avg([(lambda h: None if h is None else 0.5 * min(0.2, max(0.0, h - 1.0)))(_divide(r["Actual_Work_Hours"], r["Expected_Work_Hours"])) for r in ae])
            k1 = k1_base + _num(ot)

        k2 = _avg([
            _divide(
                (r["Meeting_Punctuality_Rating"] + r["Meeting_Listening_Rating"] + r["Meeting_Professionalism_Rating"] + r["Meeting_Communication_Rating"] + (r["Meeting_Presentation_Rating"] if r["Meeting_Presentation_Rating"] > 0 else 0))
                / (4 + (1 if r["Meeting_Presentation_Rating"] > 0 else 0)),
                10,
            )
            for r in ae
        ])
        k3 = _avg([
            0.2 * rate(r["Report_Timeliness_Rating"]) + 0.35 * rate(r["Report_Accuracy_Rating"]) + 0.3 * rate(r["Report_Completeness_Rating"]) + 0.15 * rate(r["Report_FollowUp_Rating"])
            for r in ae
        ])

        doc_prefixes = ["Retro", "Sprint", "DailyPlan", "Logs", "LMSComments", "ReviewFeedback", "Others"]
        k4_vals = []
        for r in ae:
            docs = [0.4 * rate(r[p + "_Timeliness_Rating"]) + 0.6 * rate(r[p + "_Quality_Rating"]) for p in doc_prefixes if r[p + "_Timeliness_Rating"] > 0]
            documents = (sum(docs) / len(docs)) if docs else None
            acc = (r["Data_Accuracy_Rating"] / 10.0) if _nn(r["Data_Accuracy_Rating"]) else None
            if documents is None:
                k4_vals.append(acc)
            elif acc is None:
                k4_vals.append(documents)
            else:
                k4_vals.append(0.7 * documents + 0.3 * acc)
        k4 = _avg(k4_vals)

        k5 = _avg([(r["Comm_Clarity_Rating"] + r["Responsiveness_Rating"] + r["Response_Timeliness_Rating"] + r["Active_Listening_Rating"]) / 40.0 for r in ae])
        k6 = _avg([0.3 * rate(r["Professional_Behaviour_Rating"]) + 0.1 * rate(r["Professional_Attire_Rating"]) + 0.25 * rate(r["Instruction_Compliance_Rating"]) + 0.35 * rate(r["Responsibility_Accountability_Rating"]) for r in ae])
        k7 = _avg([
            _divide(
                3 * (0.5 * r["Tasks_High_Started"] + r["Tasks_High_Completed"]) + 2 * (0.5 * r["Tasks_Medium_Started"] + r["Tasks_Medium_Completed"]) + (0.5 * r["Tasks_Low_Started"] + r["Tasks_Low_Completed"]),
                3 * (r["Tasks_High_NotStarted"] + r["Tasks_High_Started"] + r["Tasks_High_Completed"]) + 2 * (r["Tasks_Medium_NotStarted"] + r["Tasks_Medium_Started"] + r["Tasks_Medium_Completed"]) + (r["Tasks_Low_NotStarted"] + r["Tasks_Low_Started"] + r["Tasks_Low_Completed"]),
            )
            for r in ae
        ])
        k8_vals = []
        for r in ae:
            c = min(1.0, _divide(r["Trainings_Completed"], r["Trainings_Assigned"]) or 0.0) if r["Trainings_Assigned"] > 0 else None
            s = (r["Skills_Improved_Rating"] / 10.0) if r["Skills_Improved_Rating"] > 0 else None
            k8_vals.append(s if c is None else (c if s is None else 0.6 * c + 0.4 * s))
        k8 = _avg(k8_vals)

        k9_vals = []
        for r in ae:
            i_v, s_v, g_v = r["Takes_Initiative_Rating"], r["Initiative_Success_Rating"], r["Suggestion_Usefulness_Rating"]
            parts = (i_v / 10.0 if i_v > 0 else 0.0) + (s_v / 10.0 if (i_v > 0 and s_v > 0) else 0.0) + (g_v / 10.0 if g_v > 0 else 0.0)
            cnt = (1 if i_v > 0 else 0) + (1 if (i_v > 0 and s_v > 0) else 0) + (1 if g_v > 0 else 0)
            k9_vals.append(_divide(parts, cnt))
        k9 = _avg(k9_vals)

        escalation = _avg([1.0 - r["Escalation_Rating"] / 10.0 for r in ae if _nn(r["Escalation_Rating"])])
        outcome = None if students_handled == 0 else _clamp01(0.7)

        aw = [(k1, 7), (k2, 5), (k3, 6), (k4, 7), (k5, 6), (k6, 6), (k7, 9), (k8, 4), (k9, 3), (outcome, 12), (escalation, 10)]
        aw_den = sum(w for v, w in aw if _nn(v))
        advisor_pool = _divide(sum(_num(v) * w for v, w in aw), aw_den) if ae else None

        ip_adj = intern_score if coverage is None else (_num(intern_score) * coverage)
        den = (0.7 if _nn(ip_adj) else 0.0) + (0.3 if _nn(advisor_pool) else 0.0)
        r2 = _divide((0.7 * ip_adj if _nn(ip_adj) else 0.0) + (0.3 * _num(advisor_pool) if _nn(advisor_pool) else 0.0), den)
        cas = None if r2 is None else min(1.0, r2)

        return {
            "cas": cas,
            "internScore": intern_score,
            "advisorPool": advisor_pool,
            "coverage": coverage,
            "studentsHandled": students_handled,
            "totalInterns": total_interns,
            "totalAdvisors": total_advisors,
            "evaluatedOfAssigned": len(evaluated_ids),
            "atRiskInterns": at_risk,
            "monitorInterns": monitored,
            "atRiskPct": at_risk_pct,
            "riskScore": risk_score,
            "attendance": attendance,
            "discipline": discipline,
            "academic": academic,
            "career": career,
            "compliance": compliance,
            "softskill": softskill,
            "k1": k1, "k2": k2, "k3": k3, "k4": k4, "k5": k5,
            "k6": k6, "k7": k7, "k8": k8, "k9": k9,
            "actualWorkHours": actual_work_hours,
            "expectedWorkHours": expected_work_hours,
            "outcome": outcome if ae else None,
            "escalationControl": escalation,
            "evals": {
                "intern": len(ie),
                "advisor": len(ae),
                "onTime": sum(1 for r in ie if r.get("Evaluation Schedule Status") == "On-Time Evaluations"),
                "extended": sum(1 for r in ie if r.get("Evaluation Schedule Status") == "Extended Evaluations"),
            },
            "poolShareIntern": None if intern_score is None else 0.7 / (0.7 + (0.0 if advisor_pool is None else 0.3)),
            "poolShareAdvisor": None if advisor_pool is None else 0.3 / (0.3 + (0.0 if intern_score is None else 0.7)),
        }

    @staticmethod
    def row_score(M: dict[str, Any], name: str) -> float | None:
        return {
            "Attendance Monitoring": M["attendance"],
            "Discipline Handling": M["discipline"],
            "Academic Performance": M["academic"],
            "Career Readiness": M["career"],
            "Operational Compliance": M["compliance"],
            "Risk Management": M["riskScore"],
            "Soft Skill": M["softskill"],
            "Attendance & Hours": M["k1"],
            "Meetings": M["k2"],
            "Reporting": M["k3"],
            "Documentation": M["k4"],
            "Communication": M["k5"],
            "Discipline & Behaviour": M["k6"],
            "Task Completion": M["k7"],
            "Training & Skills": M["k8"],
            "Extra Contribution": M["k9"],
            "Student Outcome": M["outcome"],
            "Escalation Control": M["escalationControl"],
        }.get(name)

    def points(self, M: dict[str, Any]) -> list[dict[str, Any]]:
        pool_den: dict[str, float] = {}
        for k in self.kpis:
            if _nn(self.row_score(M, k["KPI_Name"])):
                pool_den[k["Pool"]] = pool_den.get(k["Pool"], 0.0) + k["Weight"]
        out = []
        for k in self.kpis:
            sc = self.row_score(M, k["KPI_Name"])
            share = M["poolShareIntern"] if k["Pool"] == "Intern" else M["poolShareAdvisor"]
            cov = (1.0 if M["coverage"] is None else M["coverage"]) if k["Pool"] == "Intern" else 1.0
            w = _divide(k["Weight"], pool_den.get(k["Pool"]))
            ok = _nn(sc) and _nn(share) and w is not None
            out.append({
                "name": k["KPI_Name"],
                "pool": k["Pool"],
                "weight": k["Weight"],
                "score": sc,
                "earned": (share * cov * w * min(1.0, sc)) if ok else None,
                "lost": (share * w * max(0.0, 1.0 - sc)) if ok else None,
            })
        return out

    # ---------- High-level Admin Agent queries ----------
    def describe_filters(self, F: dict[str, Any]) -> str:
        parts = []
        if F.get("preset") and F["preset"] != "Show All":
            parts.append(F["preset"])
        if F.get("year"):
            parts.append(f"Year {F['year']}")
        if F.get("half"):
            parts.append(F["half"])
        if F.get("quarter"):
            parts.append(F["quarter"])
        if F.get("month"):
            parts.append(F["month"])
        if F.get("from") or F.get("to"):
            parts.append(f"{F.get('from') or '…'} to {F.get('to') or '…'}")
        if F.get("tl"):
            parts.append("TL: " + ", ".join(self.tl_by_id.get(t, {}).get("TeamLead_Name", t) for t in F["tl"]))
        if F.get("adv"):
            parts.append("Advisor: " + ", ".join(self.adv_by_id.get(a, {}).get("Advisor_Name", a) for a in F["adv"]))
        if F.get("batch"):
            parts.append("Batch: " + ", ".join(F["batch"]))
        if F.get("mode"):
            parts.append("Mode: " + ", ".join(F["mode"]))
        return " · ".join(parts) if parts else "All Data (Show All)"

    def kpi_summary(self, raw_filters: dict[str, Any] | None = None) -> dict[str, Any]:
        F = self.resolve_filters(raw_filters)
        M = self.measures(self.scope(F))
        pts = self.points(M)
        lowest_kpis = sorted([p for p in pts if _nn(p["score"])], key=lambda x: x["score"])[:5]
        return {
            "scope_label": self.describe_filters(F),
            "cas_pct": _pct_str(M["cas"]),
            "intern_pool_pct": _pct_str(M["internScore"]),
            "advisor_pool_pct": _pct_str(M["advisorPool"]),
            "coverage_pct": _pct_str(M["coverage"]),
            "total_advisors": M["totalAdvisors"],
            "total_interns": M["totalInterns"],
            "students_handled": M["studentsHandled"],
            "at_risk_interns": M["atRiskInterns"],
            "at_risk_pct": _pct_str(M["atRiskPct"]),
            "monitor_interns": M["monitorInterns"],
            "attendance_pct": _pct_str(M["attendance"]),
            "academic_pct": _pct_str(M["academic"]),
            "discipline_pct": _pct_str(M["discipline"]),
            "career_pct": _pct_str(M["career"]),
            "compliance_pct": _pct_str(M["compliance"]),
            "softskill_pct": _pct_str(M["softskill"]),
            "evals": M["evals"],
            "weakest_kpis": [{"name": p["name"], "pool": p["pool"], "score_pct": _pct_str(p["score"]), "lost_pts": round((p["lost"] or 0) * 100, 2)} for p in lowest_kpis],
            "all_kpis": [{"name": p["name"], "pool": p["pool"], "weight": p["weight"], "score_pct": _pct_str(p["score"]), "earned_pts": round((p["earned"] or 0) * 100, 2), "lost_pts": round((p["lost"] or 0) * 100, 2)} for p in pts],
        }

    def advisor_rankings(self, raw_filters: dict[str, Any] | None = None, order: str = "best", limit: int = 10) -> dict[str, Any]:
        F = self.resolve_filters(raw_filters)
        base = self.scope(F)
        rows = []
        for a in self.advisors:
            if a["Advisor_ID"] not in base["advisor_ids"]:
                continue
            M = self.measures(self.scope(F, {"advisor": a["Advisor_ID"]}))
            eligible = M["evals"]["intern"] > 0 and M["evals"]["advisor"] > 0
            pts = self.points(M)
            weak = sorted([p for p in pts if _nn(p["score"])], key=lambda x: x["score"])[:2]
            rows.append({
                "advisor_id": a["Advisor_ID"],
                "name": a["Advisor_Name"],
                "active": bool(a.get("Active")),
                "team_lead": self.tl_by_id.get(a["TeamLead_ID"], {}).get("TeamLead_Name", a["TeamLead_ID"]),
                "eligible": eligible,
                "cas": M["cas"],
                "cas_pct": _pct_str(M["cas"]),
                "intern_pool_pct": _pct_str(M["internScore"]),
                "advisor_pool_pct": _pct_str(M["advisorPool"]),
                "coverage_pct": _pct_str(M["coverage"]),
                "students_handled": M["studentsHandled"],
                "total_interns": M["totalInterns"],
                "at_risk_interns": M["atRiskInterns"],
                "at_risk_pct": _pct_str(M["atRiskPct"]),
                "attendance_hours_pct": _pct_str(M["k1"]),
                "actual_work_hours": M["actualWorkHours"],
                "expected_work_hours": M["expectedWorkHours"],
                "weakest_kpis": [f"{w['name']} ({_pct_str(w['score'])})" for w in weak],
            })
        active_eligible = [r for r in rows if r["active"] and r["eligible"] and r["cas"] is not None]
        if order == "attention":
            active_eligible.sort(key=lambda r: (r["cas"], -r["at_risk_interns"]))
        else:
            active_eligible.sort(key=lambda r: (-r["cas"], -r["students_handled"]))
        ranked = active_eligible[:limit]
        return {
            "scope_label": self.describe_filters(F),
            "order": order,
            "total_evaluated_advisors": len(active_eligible),
            "advisors": ranked,
        }

    def advisor_detail(self, advisor_query: str, raw_filters: dict[str, Any] | None = None) -> dict[str, Any]:
        F = self.resolve_filters(raw_filters)
        q = (advisor_query or "").strip().lower()
        match = next((a for a in self.advisors if q in a["Advisor_Name"].lower() or q == a["Advisor_ID"].lower()), None)
        if not match:
            return {"error": f"No advisor found matching '{advisor_query}'."}
        M = self.measures(self.scope(F, {"advisor": match["Advisor_ID"]}))
        pts = self.points(M)
        weak = sorted([p for p in pts if _nn(p["score"])], key=lambda x: x["score"])[:4]
        interns = self.intern_rankings({**F, "adv": [match["Advisor_ID"]]}, order="attention", limit=5)["interns"]
        return {
            "scope_label": self.describe_filters(F),
            "name": match["Advisor_Name"],
            "advisor_id": match["Advisor_ID"],
            "team_lead": self.tl_by_id.get(match["TeamLead_ID"], {}).get("TeamLead_Name", match["TeamLead_ID"]),
            "active": bool(match.get("Active")),
            "cas_pct": _pct_str(M["cas"]),
            "intern_pool_pct": _pct_str(M["internScore"]),
            "advisor_pool_pct": _pct_str(M["advisorPool"]),
            "coverage_pct": _pct_str(M["coverage"]),
            "students_handled": M["studentsHandled"],
            "total_interns": M["totalInterns"],
            "at_risk_interns": M["atRiskInterns"],
            "at_risk_pct": _pct_str(M["atRiskPct"]),
            "attendance_hours_pct": _pct_str(M["k1"]),
            "actual_work_hours": M["actualWorkHours"],
            "expected_work_hours": M["expectedWorkHours"],
            "weakest_kpis": [{"name": w["name"], "pool": w["pool"], "score_pct": _pct_str(w["score"])} for w in weak],
            "kpis": [{"name": p["name"], "pool": p["pool"], "score_pct": _pct_str(p["score"])} for p in pts],
            "attention_interns": interns,
        }

    def intern_rankings(self, raw_filters: dict[str, Any] | None = None, order: str = "attention", limit: int = 12) -> dict[str, Any]:
        F = self.resolve_filters(raw_filters)
        base = self.scope(F)
        by_id: dict[str, list[dict]] = {}
        for r in base["ie"]:
            by_id.setdefault(r["Intern_ID"], []).append(r)

        items = []
        for iid, rows in by_id.items():
            info = self.intern_by_id.get(iid)
            if not info or info.get("Active") is not True:
                continue
            M = self.measures(self.scope(F, {"intern": iid}))
            if M["internScore"] is None:
                continue
            last_dt = max(r["Evaluation_Date"] for r in rows)
            risk_now = self._risk_status([r for r in rows if r["Evaluation_Date"] == last_dt]) or "Healthy"
            risk_evals = sum(1 for r in rows if self._risk_status([r]) == "At Risk")
            adv = self.adv_by_id.get(info["Advisor_ID"], {})
            items.append({
                "intern_id": iid,
                "name": info["Intern_Name"],
                "advisor": adv.get("Advisor_Name", info["Advisor_ID"]),
                "batch": info.get("Batch", ""),
                "work_mode": info.get("Work_Mode", ""),
                "risk_status": risk_now,
                "risk_evals": risk_evals,
                "intern_score": M["internScore"],
                "intern_score_pct": _pct_str(M["internScore"]),
                "attendance_pct": _pct_str(M["attendance"]),
                "academic_pct": _pct_str(M["academic"]),
                "discipline_pct": _pct_str(M["discipline"]),
                "career_pct": _pct_str(M["career"]),
            })

        if order == "attention":
            prio = {"At Risk": 0, "Monitor": 1, "Healthy": 2}
            items.sort(key=lambda x: (prio.get(x["risk_status"], 2), -x["risk_evals"], x["intern_score"]))
        else:
            items.sort(key=lambda x: (-x["intern_score"], x["risk_evals"]))
        return {
            "scope_label": self.describe_filters(F),
            "order": order,
            "total_evaluated_interns": len(items),
            "at_risk_count": sum(1 for x in items if x["risk_status"] == "At Risk"),
            "monitor_count": sum(1 for x in items if x["risk_status"] == "Monitor"),
            "interns": items[:limit],
        }

    def team_lead_summary(self, raw_filters: dict[str, Any] | None = None) -> dict[str, Any]:
        F = self.resolve_filters(raw_filters)
        out = []
        for t in self.team_leads:
            sub = self.advisor_rankings({**F, "tl": [t["TeamLead_ID"]]}, order="best", limit=50)
            advs = sub["advisors"]
            avg_cas = _avg([a["cas"] for a in advs]) if advs else None
            out.append({
                "team_lead_id": t["TeamLead_ID"],
                "name": t["TeamLead_Name"],
                "avg_cas_pct": _pct_str(avg_cas),
                "avg_cas": avg_cas or 0.0,
                "advisor_count": len(advs),
                "top_advisor": f"{advs[0]['name']} ({advs[0]['cas_pct']})" if advs else "—",
                "bottom_advisor": f"{advs[-1]['name']} ({advs[-1]['cas_pct']})" if advs else "—",
            })
        out.sort(key=lambda x: -x["avg_cas"])
        return {"scope_label": self.describe_filters(F), "team_leads": out}


_STORE: KPIStore | None = None


def get_kpi_store() -> KPIStore:
    global _STORE
    if _STORE is None:
        _STORE = KPIStore()
    return _STORE
