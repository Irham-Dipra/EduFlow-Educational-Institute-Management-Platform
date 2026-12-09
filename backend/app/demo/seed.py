"""
Made-up sample data for the public demo. No real students, payments or results:
every name, phone number and amount here is generated. Dates are relative to today,
so the demo always shows the last few months.
"""
import random
import uuid
from datetime import date, timedelta

FIRST = ["Arif", "Nabila", "Tanvir", "Sadia", "Rafi", "Mim", "Shahriar", "Tasnim", "Fahim", "Nusrat",
         "Rakib", "Sumaiya", "Imran", "Farzana", "Sakib", "Jannat", "Mahir", "Raisa", "Tahmid", "Ayesha",
         "Siam", "Lamia", "Rifat", "Anika", "Zarif", "Maliha", "Nafis", "Orin", "Tamim", "Prova",
         "Hasib", "Fariha", "Junaid", "Samia", "Adnan", "Tahsin", "Riyad", "Ishrat", "Mubin", "Nowshin"]
LAST = ["Hossain", "Rahman", "Ahmed", "Islam", "Chowdhury", "Karim", "Haque", "Sarker", "Uddin", "Akter",
        "Kabir", "Hasan", "Mahmud", "Alam", "Sultana", "Biswas", "Das", "Roy", "Talukder", "Mia"]
FATHER = ["Abdul", "Mohammad", "Nurul", "Shafiqul", "Kamrul", "Aminul", "Mizanur", "Habibur", "Rafiqul",
          "Jahangir", "Anwar", "Mostafa"]
SCHOOLS = ["Notre Dame College", "Dhaka College", "Ideal School and College", "Viqarunnisa Noon School",
           "Holy Cross College", "Dhaka Residential Model College", "Motijheel Govt. Boys' High School",
           "Shaheed Bir Uttam Lt. Anwar Girls' College", "Adamjee Cantonment College", "BAF Shaheen College"]


def months_back(today, n):
    """First day of the month n months before today's month."""
    y, m = today.year, today.month - n
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1)


def month_iter(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def seed(db):
    rnd = random.Random(2026)
    today = date.today()
    start = months_back(today, 5)  # six months of history including this one

    batches = db.insert_rows("batch", [{"batch_name": n} for n in ["HSC 2027", "HSC 2026", "SSC 2027"]])
    b = {x["batch_name"]: x["batch_id"] for x in batches}

    plan = [  # (name, batch, monthly fee, class)
        ("HSC 2027 Physics", "HSC 2027", 2500, 11), ("HSC 2027 Chemistry", "HSC 2027", 2500, 11),
        ("HSC 2027 Higher Math", "HSC 2027", 2200, 11), ("HSC 2026 Physics", "HSC 2026", 2800, 12),
        ("HSC 2026 Chemistry", "HSC 2026", 2800, 12), ("HSC 2026 Biology", "HSC 2026", 2600, 12),
        ("SSC 2027 Science Package", "SSC 2027", 2000, 10), ("SSC 2027 General Math", "SSC 2027", 1500, 10),
    ]
    programs = db.insert_rows("program", [{
        "program_name": name, "batch_id": b[batch], "monthly_fee": fee,
        "start_date": start.isoformat(), "end_date": date(start.year + 1, 12, 31).isoformat(),
        "is_active": True, "routine": None,
    } for name, batch, fee, _ in plan])
    prog_class = {p["program_id"]: plan[i][3] for i, p in enumerate(programs)}
    by_batch = {}
    for p in programs:
        by_batch.setdefault(p["batch_id"], []).append(p)

    # students
    used, students = set(), []
    batch_of_class = {11: b["HSC 2027"], 12: b["HSC 2026"], 10: b["SSC 2027"]}
    for i in range(124):
        cls = [10, 11, 11, 12, 12][i % 5]
        while True:
            name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
            if name not in used:
                used.add(name)
                break
        students.append({
            "name": name, "class": cls, "batch_id": batch_of_class[cls],
            "fathers_name": f"{rnd.choice(FATHER)} {name.split()[1]}",
            "school": rnd.choice(SCHOOLS), "contact": "01" + str(rnd.choice([3, 5, 7, 8, 9])) + f"{rnd.randrange(10**8):08d}",
            "is_active": True,
            "student_code": f"SP-{(today.year % 100):02d}{i + 1:04d}",
        })
    students = db.insert_rows("student", students)

    # enrollments: each student takes 1–3 programs of their batch; a few join late
    enrollments, roll = [], {p["program_id"]: 0 for p in programs}
    for s in students:
        offered = by_batch[s["batch_id"]]
        k = min(len(offered), rnd.choice([1, 2, 2, 3]))
        for p in rnd.sample(offered, k):
            joined = start + timedelta(days=rnd.choice([0, 0, 0, 3, 7, 35, 70]))
            roll[p["program_id"]] += 1
            custom = p["monthly_fee"] - rnd.choice([0, 0, 0, 0, 500, 1000])  # some get a discount
            enrollments.append({
                "student_id": s["student_id"], "program_id": p["program_id"], "roll_no": roll[p["program_id"]],
                "enrollment_date": joined.isoformat(), "status": "Active", "current_agreed_fee": custom,
            })
    enrollments = db.insert_rows("enrollment", enrollments)
    db.insert_rows("enrollment_fee_history", [{
        "history_id": str(uuid.UUID(int=rnd.getrandbits(128))), "enrollment_id": e["enrollment_id"],
        "fee_amount": e["current_agreed_fee"],
        "effective_month": int(e["enrollment_date"][5:7]), "effective_year": int(e["enrollment_date"][:4]),
    } for e in enrollments])

    # payments: most months paid around the 5th–15th; recent months have more dues
    payments = []
    for s in students:
        mine = [e for e in enrollments if e["student_id"] == s["student_id"]]
        pays_late = rnd.random() < 0.18
        for y, m in month_iter(start, today):
            group = str(uuid.UUID(int=rnd.getrandbits(128)))
            this_month = (y, m) == (today.year, today.month)
            if this_month:
                if today.day < 2 or rnd.random() > 0.6:
                    continue
                paid_day = date(y, m, rnd.randint(1, today.day))
            else:
                paid_day = date(y, m, rnd.randint(3, 15))
            last_month = months_back(today, 1)
            if pays_late and (y, m) >= (last_month.year, last_month.month):
                continue
            for e in mine:
                if (y, m) < (int(e["enrollment_date"][:4]), int(e["enrollment_date"][5:7])):
                    continue
                payments.append({
                    "enrollment_id": e["enrollment_id"], "paid_amount": e["current_agreed_fee"], "status": "Paid",
                    "payment_date": paid_day.isoformat(), "month": m, "year": y, "transaction_group_id": group,
                    "payment_method": rnd.choice(["Cash", "Cash", "Cash", "bKash", "Nagad"]), "remarks": None,
                })
    db.insert_rows("payment", payments)

    # exams and results
    subjects = {"Physics": "Physics", "Chemistry": "Chemistry", "Higher Math": "Higher Math",
                "Biology": "Biology", "Science Package": "Science", "General Math": "Mathematics"}
    exams = []
    for p in programs:
        subj = next(v for k, v in subjects.items() if k in p["program_name"])
        for j in range(4):
            d = today - timedelta(days=12 + 21 * j + p["program_id"])
            exams.append((p, {
                "exam_name": f"{subj} Weekly Test {4 - j}" if j else f"{subj} Monthly Exam",
                "exam_date": d.isoformat(), "exam_type": "Weekly" if j else "Monthly", "subject": subj,
                "total_marks": 100 if not j else 50, "question_link": None, "solution_link": None,
            }))
    for p, ex in exams:
        e = db.insert_rows("exam", [ex])[0]
        db.insert_rows("program_exam", [{"program_id": p["program_id"], "exam_id": e["exam_id"]}])
        total = e["total_marks"]
        for en in enrollments:
            if en["program_id"] != p["program_id"] or rnd.random() < 0.08:
                continue
            skill = 0.45 + 0.5 * ((en["student_id"] * 37) % 100) / 100
            score = max(0.15, min(1.0, rnd.gauss(skill, 0.1)))
            mcq = round(total * 0.3 * min(1, score + rnd.uniform(-0.05, 0.08)))
            written = round(total * 0.7 * score)
            db.insert_rows("student_individual_result", [{
                "student_id": en["student_id"], "exam_id": e["exam_id"],
                "written_marks": written, "mcq_marks": mcq,
            }])

    # rooms and the weekly routine
    rooms = db.insert_rows("room", [{"room_name": n, "capacity": c} for n, c in
                                    [("Room 101", 40), ("Room 102", 35), ("Lab Room", 25)]])
    slots = [("Saturday", "16:00:00", "17:30:00"), ("Sunday", "16:00:00", "17:30:00"),
             ("Monday", "18:00:00", "19:30:00"), ("Tuesday", "16:00:00", "17:30:00"),
             ("Wednesday", "18:00:00", "19:30:00"), ("Thursday", "16:00:00", "17:30:00")]
    windows = []
    for i, (day, st, en) in enumerate(slots):
        for r in rooms[:2]:
            windows.append({"room_id": r["room_id"], "day_of_week": day, "start_time": st, "end_time": en,
                            "window_name": f"{day[:3]} {st[:5]}"})
    windows = db.insert_rows("schedule_window", windows)
    links = []
    for i, p in enumerate(programs):
        for w in (windows[(2 * i) % len(windows)], windows[(2 * i + 5) % len(windows)]):
            links.append({"program_id": p["program_id"], "window_id": w["window_id"]})
    db.insert_rows("program_schedule", links)

    # attendance for the last 6 weeks, on each program's class days
    days_of = {}
    win = {w["window_id"]: w for w in windows}
    for l in links:
        days_of.setdefault(l["program_id"], set()).add(win[l["window_id"]]["day_of_week"])
    att = []
    for k in range(42, 0, -1):
        d = today - timedelta(days=k)
        dname = d.strftime("%A")
        for en in enrollments:
            if dname not in days_of.get(en["program_id"], ()) or en["enrollment_date"] > d.isoformat():
                continue
            r = rnd.random()
            att.append({"enrollment_id": en["enrollment_id"], "date": d.isoformat(),
                        "status": "Present" if r < 0.86 else "Late" if r < 0.91 else "Absent"})
    db.insert_rows("attendance", att)
