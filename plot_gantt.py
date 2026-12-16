import json
from pathlib import Path
from typing import Dict, Any, List
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches


# 設定中文字型（依系統可用字型自動挑選，避免中文變方塊）
plt.rcParams["font.sans-serif"] = [
    "Microsoft JhengHei",
    "PingFang TC",
    "Noto Sans CJK TC",
    "WenQuanYi Zen Hei",
    "Arial Unicode MS",
    "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False


CATEGORY_COLORS = {
    "A類": "#F28B82",  # 紅粉：異常船舶緊急派遣評分
    "B類": "#FDD663",  # 黃色：無人機巡檢遙測更新
    "C類": "#8AB4F8",  # 藍色：港區設施影像 AI 分析
}
DEFAULT_COLOR = "#CBD5E1"


def get_category_color(category: str) -> str:
    prefix = category.split(":")[0].strip()
    return CATEGORY_COLORS.get(prefix, DEFAULT_COLOR)


def draw_single_gantt(ax, algo_name: str, algo_data: Dict[str, Any], time_unit: str = "ms"):
    segments: List[Dict[str, Any]] = algo_data.get("segments", [])
    metrics: Dict[str, Any] = algo_data.get("metrics", {})

    y_pos = 0
    bar_height = 0.55

    for seg in segments:
        start = seg["start"]
        end = seg["end"]
        duration = end - start
        if duration <= 0:
            continue

        color = get_category_color(seg["category"])
        ax.barh(
            y=y_pos,
            width=duration,
            left=start,
            height=bar_height,
            color=color,
            edgecolor="#1E293B",
            linewidth=1.0,
        )

        # 區塊夠寬時在中間標示 job_id，太窄則縮小字級
        fontsize = 9 if duration >= 2 else 7.5
        ax.text(
            start + duration / 2,
            y_pos,
            seg["job_id"],
            ha="center",
            va="center",
            fontsize=fontsize,
            fontweight="bold",
            color="#0F172A",
        )

    overdue_cnt = metrics.get("overdue_count", 0)
    dl_cnt = metrics.get("deadline_jobs_count", 0)
    a_resp = metrics.get("avg_cat_a_first_response")
    makespan = metrics.get("total_makespan", max((s["end"] for s in segments), default=0))

    subtitle = (
        f"{algo_name}  |  總長: {makespan}{time_unit}  |  "
        f"逾期: {overdue_cnt}/{dl_cnt}  |  A類首次回應: {a_resp}{time_unit}"
    )
    ax.set_title(subtitle, loc="left", fontsize=10, fontweight="bold", pad=6)
    ax.set_yticks([y_pos])
    ax.set_yticklabels(["CPU"])
    ax.set_ylim(-0.6, 0.6)
    ax.set_xlim(0, max(makespan, 1))
    ax.grid(axis="x", linestyle="--", alpha=0.4)


def plot_report(report_path: Path, out_dir: Path):
    with report_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    scenario = data.get("scenario", report_path.stem)
    time_unit = data.get("time_unit", "ms")
    algorithms: Dict[str, Any] = data.get("algorithms", {})
    if not algorithms:
        return

    algo_names = list(algorithms.keys())
    fig, axes = plt.subplots(
        nrows=len(algo_names),
        ncols=1,
        figsize=(12, 2.3 * len(algo_names) + 1.4),
        squeeze=False,
    )

    for idx, name in enumerate(algo_names):
        draw_single_gantt(axes[idx][0], name, algorithms[name], time_unit=time_unit)

    axes[-1][0].set_xlabel(f"時間 ({time_unit})", fontsize=10)

    legend_patches = [
        mpatches.Patch(facecolor=CATEGORY_COLORS["A類"], edgecolor="#1E293B", label="A類：異常船舶緊急派遣評分"),
        mpatches.Patch(facecolor=CATEGORY_COLORS["B類"], edgecolor="#1E293B", label="B類：無人機巡檢遙測更新"),
        mpatches.Patch(facecolor=CATEGORY_COLORS["C類"], edgecolor="#1E293B", label="C類：港區設施影像 AI 分析"),
    ]
    fig.legend(
        handles=legend_patches,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.96),
        ncol=3,
        frameon=True,
        fontsize=9,
    )

    fig.suptitle(f"{scenario} — 排程甘特圖對照", fontsize=13, fontweight="bold", y=1.01)
    fig.tight_layout(rect=[0, 0, 1, 0.92])

    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{report_path.stem.replace('_report', '')}_gantt.png"
    fig.savefig(out_file, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"已產出甘特圖：{out_file}")


if __name__ == "__main__":
    base = Path(__file__).parent
    res_dir = base / "results"
    for report_file in sorted(res_dir.glob("*_report.json")):
        plot_report(report_file, res_dir)