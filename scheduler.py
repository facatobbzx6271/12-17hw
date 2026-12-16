import csv
import json
from collections import deque
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional, Dict, Any


@dataclass
class Job:
    job_id: str
    category: str
    arrival_time: int
    cpu_burst: int
    priority: int
    relative_deadline: Optional[int]
    absolute_deadline: Optional[int]


@dataclass
class Segment:
    job_id: str
    category: str
    start: int
    end: int


def parse_job_num(job_id: str) -> int:
    digits = "".join(ch for ch in job_id if ch.isdigit())
    return int(digits) if digits else 0


def job_sort_key(job: Job):
    return (job.arrival_time, parse_job_num(job.job_id), job.job_id)


def load_jobs(json_path: Path) -> Dict[str, Any]:
    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    jobs = [Job(**item) for item in data["jobs"]]
    return {
        "scenario": data.get("scenario", json_path.stem),
        "time_unit": data.get("time_unit", "ms"),
        "quantum": int(data.get("quantum", 2)),
        "jobs": jobs,
    }


def compute_metrics(jobs: List[Job], segments: List[Segment], first_start: Dict[str, int], completion_time: Dict[str, int]) -> Dict[str, Any]:
    job_map = {j.job_id: j for j in jobs}
    n = len(jobs)

    wait_times = []
    turnaround_times = []
    cat_waits: Dict[str, List[int]] = {}
    cat_a_first_response = []

    deadline_jobs = []
    overdue_count = 0

    per_job_rows = []
    for j in sorted(jobs, key=job_sort_key):
        comp = completion_time[j.job_id]
        start_1st = first_start[j.job_id]
        tat = comp - j.arrival_time
        wt = tat - j.cpu_burst
        fr = start_1st - j.arrival_time

        wait_times.append(wt)
        turnaround_times.append(tat)

        cat_prefix = j.category.split(":")[0].strip()  # 例如 "A類"、"B類"、"C類"
        cat_waits.setdefault(cat_prefix, []).append(wt)

        if cat_prefix == "A類":
            cat_a_first_response.append(fr)

        abs_dl = j.absolute_deadline
        if abs_dl is None and j.relative_deadline is not None:
            abs_dl = j.arrival_time + j.relative_deadline

        is_overdue = None
        if abs_dl is not None:
            deadline_jobs.append(j.job_id)
            is_overdue = comp > abs_dl
            if is_overdue:
                overdue_count += 1

        per_job_rows.append({
            "job_id": j.job_id,
            "category": j.category,
            "arrival_time": j.arrival_time,
            "cpu_burst": j.cpu_burst,
            "first_start": start_1st,
            "first_response": fr,
            "completion_time": comp,
            "waiting_time": wt,
            "turnaround_time": tat,
            "deadline": abs_dl,
            "overdue": is_overdue,
        })

    def avg(vals):
        return round(sum(vals) / len(vals), 3) if vals else None

    dl_total = len(deadline_jobs)
    overdue_ratio = round(overdue_count / dl_total, 4) if dl_total > 0 else None

    return {
        "avg_waiting_time": avg(wait_times),
        "avg_turnaround_time": avg(turnaround_times),
        "avg_cat_a_first_response": avg(cat_a_first_response),
        "deadline_jobs_count": dl_total,
        "overdue_count": overdue_count,
        "overdue_ratio": overdue_ratio,
        "avg_waiting_by_category": {k: avg(v) for k, v in sorted(cat_waits.items())},
        "total_makespan": max((s.end for s in segments), default=0),
        "per_job": per_job_rows,
    }


def simulate_fcfs(jobs: List[Job]):
    pending = sorted(jobs, key=job_sort_key)
    ready: deque[Job] = deque()
    time = 0
    idx = 0
    n = len(pending)

    segments: List[Segment] = []
    first_start: Dict[str, int] = {}
    completion_time: Dict[str, int] = {}

    while len(completion_time) < n:
        while idx < n and pending[idx].arrival_time <= time:
            ready.append(pending[idx])
            idx += 1

        if not ready:
            time = pending[idx].arrival_time
            continue

        job = ready.popleft()
        if job.job_id not in first_start:
            first_start[job.job_id] = time

        start = time
        end = time + job.cpu_burst
        segments.append(Segment(job.job_id, job.category, start, end))
        time = end
        completion_time[job.job_id] = time

    return segments, first_start, completion_time


def simulate_sjf_non_preemptive(jobs: List[Job]):
    pending = sorted(jobs, key=job_sort_key)
    ready: List[Job] = []
    time = 0
    idx = 0
    n = len(pending)

    segments: List[Segment] = []
    first_start: Dict[str, int] = {}
    completion_time: Dict[str, int] = {}

    while len(completion_time) < n:
        while idx < n and pending[idx].arrival_time <= time:
            ready.append(pending[idx])
            idx += 1

        if not ready:
            time = pending[idx].arrival_time
            continue

        # 非搶占 SJF：依 cpu_burst 由短到長，同長則依 arrival_time 與 job_id
        ready.sort(key=lambda j: (j.cpu_burst, j.arrival_time, parse_job_num(j.job_id), j.job_id))
        job = ready.pop(0)

        if job.job_id not in first_start:
            first_start[job.job_id] = time

        start = time
        end = time + job.cpu_burst
        segments.append(Segment(job.job_id, job.category, start, end))
        time = end
        completion_time[job.job_id] = time

    return segments, first_start, completion_time


def simulate_rr(jobs: List[Job], quantum: int = 2):
    pending = sorted(jobs, key=job_sort_key)
    remaining = {j.job_id: j.cpu_burst for j in pending}
    ready: deque[Job] = deque()
    time = 0
    idx = 0
    n = len(pending)

    segments: List[Segment] = []
    first_start: Dict[str, int] = {}
    completion_time: Dict[str, int] = {}

    def enqueue_arrivals(up_to_time: int):
        nonlocal idx
        newly_arrived = []
        while idx < n and pending[idx].arrival_time <= up_to_time:
            newly_arrived.append(pending[idx])
            idx += 1
        newly_arrived.sort(key=job_sort_key)
        for j in newly_arrived:
            ready.append(j)

    while len(completion_time) < n:
        enqueue_arrivals(time)
        if not ready:
            time = pending[idx].arrival_time
            enqueue_arrivals(time)

        job = ready.popleft()
        if job.job_id not in first_start:
            first_start[job.job_id] = time

        run_for = min(quantum, remaining[job.job_id])
        start = time
        end = time + run_for
        segments.append(Segment(job.job_id, job.category, start, end))

        remaining[job.job_id] -= run_for
        time = end

        # 重要：時間片結束當下先將新到達工作放入就緒佇列，再決定未完成工作是否放回尾端
        enqueue_arrivals(time)

        if remaining[job.job_id] > 0:
            ready.append(job)
        else:
            completion_time[job.job_id] = time

    return segments, first_start, completion_time


def run_all(input_path: Path, out_dir: Path):
    bundle = load_jobs(input_path)
    jobs = bundle["jobs"]
    quantum = bundle["quantum"]

    algos = {
        "FCFS": simulate_fcfs(jobs),
        "SJF": simulate_sjf_non_preemptive(jobs),
        f"RR_q{quantum}": simulate_rr(jobs, quantum=quantum),
    }

    summary = {
        "scenario": bundle["scenario"],
        "source_file": input_path.name,
        "quantum": quantum,
        "algorithms": {},
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem

    for algo_name, (segments, first_start, comp_time) in algos.items():
        metrics = compute_metrics(jobs, segments, first_start, comp_time)
        summary["algorithms"][algo_name] = {
            "metrics": {k: v for k, v in metrics.items() if k != "per_job"},
            "segments": [asdict(s) for s in segments],
            "per_job": metrics["per_job"],
        }

        csv_path = out_dir / f"{stem}_{algo_name}_jobs.csv"
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(metrics["per_job"][0].keys()))
            writer.writeheader()
            writer.writerows(metrics["per_job"])

    json_out = out_dir / f"{stem}_report.json"
    with json_out.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"=== {bundle['scenario']} ({input_path.name}) ===")
    for algo_name, info in summary["algorithms"].items():
        m = info["metrics"]
        print(
            f"[{algo_name}] 平均等候={m['avg_waiting_time']} | "
            f"平均周轉={m['avg_turnaround_time']} | "
            f"A類首次回應={m['avg_cat_a_first_response']} | "
            f"逾期={m['overdue_count']}/{m['deadline_jobs_count']} ({m['overdue_ratio']}) | "
            f"各類等候={m['avg_waiting_by_category']}"
        )
    print()


if __name__ == "__main__":
    base = Path(__file__).parent
    data_dir = base / "data"
    res_dir = base / "results"
    for json_file in sorted(data_dir.glob("*.json")):
        run_all(json_file, res_dir)