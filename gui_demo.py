import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import matplotlib.patches as mpatches

from scheduler import (
    load_jobs,
    simulate_fcfs,
    simulate_sjf_non_preemptive,
    simulate_rr,
    compute_metrics,
)

# 設定中文字型
import matplotlib.pyplot as plt
plt.rcParams["font.sans-serif"] = [
    "Microsoft JhengHei",
    "PingFang TC",
    "Noto Sans CJK TC",
    "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False

CATEGORY_COLORS = {
    "A類": "#F28B82",
    "B類": "#FDD663",
    "C類": "#8AB4F8",
}


class SchedulerGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("近海安全監測與智慧港區調度系統 — CPU 排程互動模擬器")
        self.root.geometry("1220x760")
        self.root.configure(bg="#F8FAFC")

        self.base_dir = Path(__file__).parent
        self.data_dir = self.base_dir / "data"
        self.scenarios = self._discover_scenarios()

        if not self.scenarios:
            messagebox.showerror("找不到測資", f"請確認 {self.data_dir} 內有 JSON 測資檔！")
            root.destroy()
            return

        self.selected_scenario = tk.StringVar(value=list(self.scenarios.keys())[0])
        self.selected_algo = tk.StringVar(value="RR (q=2ms)")

        self._build_ui()
        self.refresh_view()

    def _discover_scenarios(self):
        mapping = {}
        if self.data_dir.exists():
            for p in sorted(self.data_dir.glob("*.json")):
                bundle = load_jobs(p)
                label = f"{bundle['scenario']} ({p.name})"
                mapping[label] = p
        return mapping

    def _build_ui(self):
        # 頂部標題與控制列
        top_bar = tk.Frame(self.root, bg="#0F172A", padx=20, pady=12)
        top_bar.pack(fill=tk.X)

        tk.Label(
            top_bar,
            text="近海安全監測與智慧港區調度系統 — CPU 排程互動展示介面",
            font=("Microsoft JhengHei", 15, "bold"),
            fg="#FFFFFF",
            bg="#0F172A",
        ).pack(side=tk.LEFT)

        # 控制面板（切換情境與排程演算法）
        ctrl_frame = tk.Frame(self.root, bg="#E2E8F0", padx=20, pady=10)
        ctrl_frame.pack(fill=tk.X)

        tk.Label(
            ctrl_frame,
            text="1. 選擇測試情境：",
            font=("Microsoft JhengHei", 11, "bold"),
            bg="#E2E8F0",
            fg="#0F172A",
        ).pack(side=tk.LEFT)

        scenario_cb = ttk.Combobox(
            ctrl_frame,
            textvariable=self.selected_scenario,
            values=list(self.scenarios.keys()),
            state="readonly",
            width=38,
            font=("Microsoft JhengHei", 10),
        )
        scenario_cb.pack(side=tk.LEFT, padx=(4, 24))
        scenario_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_view())

        tk.Label(
            ctrl_frame,
            text="2. 切換排程演算法：",
            font=("Microsoft JhengHei", 11, "bold"),
            bg="#E2E8F0",
            fg="#0F172A",
        ).pack(side=tk.LEFT)

        for algo_label in ["FCFS", "SJF (非搶占)", "RR (q=2ms)", "三種排程同場對照"]:
            rb = tk.Radiobutton(
                ctrl_frame,
                text=algo_label,
                variable=self.selected_algo,
                value=algo_label,
                command=self.refresh_view,
                font=("Microsoft JhengHei", 10, "bold"),
                bg="#E2E8F0",
                fg="#0F172A",
                selectcolor="#BAE6FD",
                indicatoron=False,
                padx=12,
                pady=4,
            )
            rb.pack(side=tk.LEFT, padx=4)

        # 指標摘要卡片列
        self.kpi_frame = tk.Frame(self.root, bg="#F8FAFC", padx=20, pady=10)
        self.kpi_frame.pack(fill=tk.X)

        self.kpi_labels = {}
        kpi_defs = [
            ("overdue", "有期限工作逾期比例"),
            ("cat_a_resp", "A類緊急平均首次回應"),
            ("avg_wait", "整體平均等候時間"),
            ("avg_tat", "整體平均周轉時間"),
            ("cat_c_wait", "C類背景平均等候時間"),
        ]
        for key, title in kpi_defs:
            card = tk.Frame(
                self.kpi_frame,
                bg="#FFFFFF",
                highlightbackground="#CBD5E1",
                highlightthickness=1,
                padx=14,
                pady=8,
            )
            card.pack(side=tk.LEFT, expand=True, fill=tk.BOTH, padx=6)
            tk.Label(
                card, text=title, font=("Microsoft JhengHei", 9), fg="#64748B", bg="#FFFFFF"
            ).pack(anchor="w")
            val_lbl = tk.Label(
                card, text="-", font=("Microsoft JhengHei", 14, "bold"), fg="#0284C7", bg="#FFFFFF"
            )
            val_lbl.pack(anchor="w", pady=(2, 0))
            self.kpi_labels[key] = val_lbl

        # 中央主畫面：左側甘特圖 + 右側逐筆工作明細表
        main_pane = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, bg="#F8FAFC", sashwidth=6)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 14))

        left_box = tk.Frame(main_pane, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1)
        main_pane.add(left_box, width=760)

        self.fig = Figure(figsize=(7.6, 4.6), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.fig, master=left_box)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        right_box = tk.Frame(main_pane, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1)
        main_pane.add(right_box, width=420)

        tk.Label(
            right_box,
            text="逐筆任務執行與逾期狀態明細",
            font=("Microsoft JhengHei", 10, "bold"),
            bg="#F1F5F9",
            fg="#0F172A",
            pady=6,
        ).pack(fill=tk.X)

        cols = ("id", "cat", "arr", "burst", "comp", "wait", "status")
        self.tree = ttk.Treeview(right_box, columns=cols, show="headings", height=16)
        headers = {
            "id": ("ID", 45),
            "cat": ("類別", 52),
            "arr": ("到達", 48),
            "burst": ("執行", 48),
            "comp": ("完成", 48),
            "wait": ("等候", 48),
            "status": ("期限狀態", 90),
        }
        for c, (h_text, w) in headers.items():
            self.tree.heading(c, text=h_text)
            self.tree.column(c, width=w, anchor="center")
        self.tree.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    def _run_one(self, jobs, quantum, algo_name):
        if algo_name == "FCFS":
            return simulate_fcfs(jobs)
        elif algo_name == "SJF (非搶占)":
            return simulate_sjf_non_preemptive(jobs)
        else:
            return simulate_rr(jobs, quantum=quantum)

    def refresh_view(self):
        json_path = self.scenarios[self.selected_scenario.get()]
        bundle = load_jobs(json_path)
        jobs = bundle["jobs"]
        quantum = bundle["quantum"]
        algo_choice = self.selected_algo.get()

        target_algos = (
            ["FCFS", "SJF (非搶占)", "RR (q=2ms)"]
            if algo_choice == "三種排程同場對照"
            else [algo_choice]
        )

        results = {}
        for name in target_algos:
            segs, f_start, comp = self._run_one(jobs, quantum, name)
            metrics = compute_metrics(jobs, segs, f_start, comp)
            results[name] = (segs, metrics)

        # 更新上方 KPI（若選同場對照，預設顯示 RR 數據供重點檢視）
        focus_name = "RR (q=2ms)" if algo_choice == "三種排程同場對照" else algo_choice
        m = results[focus_name][1]
        od_pct = f"{m['overdue_ratio']*100:.1f}%" if m["overdue_ratio"] is not None else "N/A"
        self.kpi_labels["overdue"].config(
            text=f"{m['overdue_count']}/{m['deadline_jobs_count']} ({od_pct})",
            fg="#E11D48" if m["overdue_count"] > 0 else "#0D9488",
        )
        self.kpi_labels["cat_a_resp"].config(text=f"{m['avg_cat_a_first_response']} ms")
        self.kpi_labels["avg_wait"].config(text=f"{m['avg_waiting_time']} ms")
        self.kpi_labels["avg_tat"].config(text=f"{m['avg_turnaround_time']} ms")
        c_wait = m["avg_waiting_by_category"].get("C類", "-")
        self.kpi_labels["cat_c_wait"].config(text=f"{c_wait} ms")

        # 重繪甘特圖
        self.fig.clear()
        axes = self.fig.subplots(nrows=len(target_algos), ncols=1, squeeze=False)
        for idx, name in enumerate(target_algos):
            ax = axes[idx][0]
            segs, met = results[name]
            for seg in segs:
                w = seg.end - seg.start
                prefix = seg.category.split(":")[0].strip()
                color = CATEGORY_COLORS.get(prefix, "#CBD5E1")
                ax.barh(0, w, left=seg.start, height=0.55, color=color, edgecolor="#1E293B", linewidth=0.9)
                if w >= 1:
                    ax.text(
                        seg.start + w / 2,
                        0,
                        seg.job_id,
                        ha="center",
                        va="center",
                        fontsize=8 if w >= 2 else 6.5,
                        fontweight="bold",
                    )
            makespan = met["total_makespan"]
            ax.set_title(
                f"{name} | 總長:{makespan}ms | 逾期:{met['overdue_count']}/{met['deadline_jobs_count']} | A類首次回應:{met['avg_cat_a_first_response']}ms",
                loc="left",
                fontsize=9.5,
                fontweight="bold",
            )
            ax.set_yticks([])
            ax.set_xlim(0, max(makespan, 1))
            ax.grid(axis="x", linestyle="--", alpha=0.4)

        axes[-1][0].set_xlabel("時間軸 (ms)", fontsize=9)
        patches = [
            mpatches.Patch(color="#F28B82", label="A類：異常船舶緊急通報"),
            mpatches.Patch(color="#FDD663", label="B類：無人機遙測更新"),
            mpatches.Patch(color="#8AB4F8", label="C類：港區影像AI分析"),
        ]
        self.fig.legend(handles=patches, loc="upper center", bbox_to_anchor=(0.5, 1.01), ncol=3, fontsize=8.5, frameon=False)
        self.fig.tight_layout(rect=[0, 0, 1, 0.92])
        self.canvas.draw()

        # 更新右側逐筆明細表
        for row in self.tree.get_children():
            self.tree.delete(row)
        for j in m["per_job"]:
            prefix = j["category"].split(":")[0].strip()
            if j["overdue"] is None:
                st_txt = "無期限"
            elif j["overdue"]:
                st_txt = f"逾期 (DL:{j['deadline']})"
            else:
                st_txt = f"準時 (DL:{j['deadline']})"
            self.tree.insert(
                "",
                tk.END,
                values=(
                    j["job_id"],
                    prefix,
                    j["arrival_time"],
                    j["cpu_burst"],
                    j["completion_time"],
                    j["waiting_time"],
                    st_txt,
                ),
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = SchedulerGUI(root)
    root.mainloop()