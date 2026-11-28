from __future__ import annotations

import json
import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import joblib
import matplotlib
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .config import METADATA_PATH, METRICS_PATH, MODEL_PATHS, OUTPUT_DIR, REVIEWED_EXAMPLES_FILE
from .data import load_reviewed_examples
from .features import normalize_text
from .modeling import explain_message


matplotlib.rcParams["font.family"] = "Segoe UI"
matplotlib.rcParams["axes.unicode_minus"] = False

COLORS = {
    "navy": "#17324D",
    "teal": "#0E7490",
    "blue": "#3977A8",
    "orange": "#D97706",
    "pale": "#F3F6F9",
    "ink": "#213547",
    "muted": "#586A79",
    "line": "#D9E2E9",
    "white": "#FFFFFF",
}

PROFILE_LABELS = {
    "sms": "SMS / Account Alert",
    "email": "Email",
    "jobs": "Job Posting",
}
PROFILE_TERMS = {
    "sms": {"safe": "Legitimate message", "risk": "Suspicious message", "item": "an SMS or account alert"},
    "email": {"safe": "Legitimate email", "risk": "Suspicious email", "item": "an email"},
    "jobs": {"safe": "Likely legitimate job posting", "risk": "Potentially fraudulent job posting", "item": "a job posting"},
}

def review_key(value: object) -> str:
    text = normalize_text(value)
    text = re.sub(r"[#@+:/.-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class MessageSafetyApp:
    def __init__(self, root: tk.Tk) -> None:
        missing = [str(path) for path in MODEL_PATHS.values() if not path.exists()]
        if missing:
            raise FileNotFoundError(
                "Saved model files are missing. Train the models with: python -m src.run_experiment\n\n" + "\n".join(missing)
            )

        self.root = root
        self.models = {profile: joblib.load(path) for profile, path in MODEL_PATHS.items()}
        self.reviewed_labels: dict[str, str] = {}
        for profile in MODEL_PATHS:
            reviewed = load_reviewed_examples(profile)
            self.reviewed_labels.update(
                {f"{profile}:{review_key(row.text)}": row.label for row in reviewed.itertuples(index=False)}
            )

        self.root.title("Text Safety Classifier")
        self.root.geometry("1360x860")
        self.root.minsize(1000, 680)
        self.root.configure(bg=COLORS["pale"])
        self.root.bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        self.root.bind_all("<Button-4>", self._on_mousewheel_linux, add="+")
        self.root.bind_all("<Button-5>", self._on_mousewheel_linux, add="+")
        self._build()

    def _build(self) -> None:
        header = tk.Frame(self.root, bg=COLORS["navy"], padx=24, pady=17)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Text Safety Classifier",
            bg=COLORS["navy"],
            fg=COLORS["white"],
            font=("Segoe UI", 20, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            header,
            text="Analyze SMS messages, emails, and job postings.",
            bg=COLORS["navy"],
            fg="#D9E8F2",
            font=("Segoe UI", 11),
            anchor="w",
        ).pack(fill="x", pady=(5, 0))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=COLORS["pale"], borderwidth=0)
        style.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 10))
        style.configure(
            "Treeview",
            rowheight=30,
            font=("Segoe UI", 10),
            background=COLORS["white"],
            foreground=COLORS["ink"],
            fieldbackground=COLORS["white"],
        )
        style.map("Treeview", background=[("selected", COLORS["teal"])], foreground=[("selected", COLORS["white"])])
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background="#DCE7EF", foreground=COLORS["navy"])
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(12, 14))
        self.scroll_canvases: list[tk.Canvas] = []

        self.analysis_tab = self._add_scrollable_tab("Analyze Text")
        self.results_tab = self._add_scrollable_tab("Experiment Results")
        self._build_analysis_tab()
        self._build_results_tab()

    def _add_scrollable_tab(self, title: str) -> tk.Frame:
        wrapper = tk.Frame(self.tabs, bg=COLORS["pale"])
        canvas = tk.Canvas(wrapper, bg=COLORS["pale"], highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(wrapper, orient="vertical", command=canvas.yview)
        content = tk.Frame(canvas, bg=COLORS["pale"], padx=18, pady=16)
        window_id = canvas.create_window((0, 0), window=content, anchor="nw")

        content.bind(
            "<Configure>",
            lambda _event, target=canvas: target.configure(scrollregion=target.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda event, target=canvas, item=window_id: target.itemconfigure(item, width=event.width),
        )
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.tabs.add(wrapper, text=title)
        self.scroll_canvases.append(canvas)
        return content

    def _on_mousewheel(self, event: tk.Event) -> None:
        if isinstance(event.widget, tk.Text):
            return
        if not self.scroll_canvases:
            return
        canvas = self.scroll_canvases[self.tabs.index("current")]
        units = int(-event.delta / 120) if event.delta else 0
        if units == 0 and event.delta:
            units = -1 if event.delta > 0 else 1
        canvas.yview_scroll(units, "units")
        return "break"

    def _on_mousewheel_linux(self, event: tk.Event) -> None:
        if not self.scroll_canvases or isinstance(event.widget, tk.Text):
            return
        canvas = self.scroll_canvases[self.tabs.index("current")]
        canvas.yview_scroll(-1 if event.num == 4 else 1, "units")
        return "break"

    def _paste_message(self, _event: tk.Event | None = None) -> str:
        try:
            content = self.root.clipboard_get()
        except tk.TclError:
            self.root.bell()
            return "break"

        try:
            self.message_box.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        self.message_box.insert("insert", content)
        return "break"

    def _show_message_menu(self, event: tk.Event) -> str:
        self.message_box.focus_set()
        try:
            self.message_box.index("sel.first")
        except tk.TclError:
            self.message_box.mark_set("insert", f"@{event.x},{event.y}")
        self.message_menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def _copy_message(self) -> None:
        self.message_box.event_generate("<<Copy>>")

    def _cut_message(self) -> None:
        self.message_box.event_generate("<<Cut>>")

    def _select_all_message(self, _event: tk.Event | None = None) -> str:
        self.message_box.tag_add("sel", "1.0", "end-1c")
        return "break"

    def _resize_result_text(self, event: tk.Event) -> None:
        wrap = max(260, event.width - 40)
        self.prediction_label.configure(wraplength=wrap)
        self.result_warning_label.configure(wraplength=wrap)

    def _build_analysis_tab(self) -> None:
        tk.Label(
            self.analysis_tab,
            text="Text category",
            bg=COLORS["pale"],
            fg=COLORS["ink"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 5))

        self.profile_var = tk.StringVar(value=PROFILE_LABELS["sms"])
        self.profile_by_label = {label: key for key, label in PROFILE_LABELS.items()}
        self.profile_select = ttk.Combobox(
            self.analysis_tab,
            textvariable=self.profile_var,
            values=list(PROFILE_LABELS.values()),
            state="readonly",
            font=("Segoe UI", 11),
            justify="left",
        )
        self.profile_select.pack(fill="x", pady=(0, 12))
        self.profile_select.bind("<<ComboboxSelected>>", self._profile_changed)

        panel_row = tk.Frame(self.analysis_tab, bg=COLORS["pale"])
        panel_row.pack(fill="both", expand=True)
        panel_row.grid_columnconfigure(0, weight=1, uniform="analysis_panels")
        panel_row.grid_columnconfigure(1, weight=1, uniform="analysis_panels")
        panel_row.grid_rowconfigure(0, weight=1)

        message_panel = tk.Frame(
            panel_row,
            bg=COLORS["white"],
            padx=14,
            pady=12,
            highlightbackground=COLORS["line"],
            highlightthickness=1,
        )
        message_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(
            message_panel,
            text="Text to analyze",
            bg=COLORS["white"],
            fg=COLORS["ink"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 7))

        message_frame = tk.Frame(message_panel, bg=COLORS["white"])
        message_frame.pack(fill="both", expand=True)
        message_scrollbar = ttk.Scrollbar(message_frame, orient="vertical")
        self.message_box = tk.Text(
            message_frame,
            height=18,
            wrap="word",
            font=("Segoe UI", 11),
            padx=12,
            pady=10,
            relief="solid",
            borderwidth=1,
            undo=True,
            yscrollcommand=message_scrollbar.set,
        )
        message_scrollbar.configure(command=self.message_box.yview)
        self.message_box.bind("<Control-v>", self._paste_message)
        self.message_box.bind("<Control-V>", self._paste_message)
        self.message_box.bind("<Shift-Insert>", self._paste_message)
        self.message_box.bind("<Control-a>", self._select_all_message)
        self.message_box.bind("<Button-3>", self._show_message_menu)
        self.message_menu = tk.Menu(self.root, tearoff=0)
        self.message_menu.add_command(label="Paste", command=self._paste_message)
        self.message_menu.add_command(label="Copy", command=self._copy_message)
        self.message_menu.add_command(label="Cut", command=self._cut_message)
        self.message_menu.add_separator()
        self.message_menu.add_command(label="Select All", command=self._select_all_message)
        message_scrollbar.pack(side="right", fill="y")
        self.message_box.pack(side="left", fill="both", expand=True)

        button_row = tk.Frame(message_panel, bg=COLORS["white"])
        button_row.pack(fill="x", pady=(9, 0))
        for column in range(3):
            button_row.grid_columnconfigure(column, weight=1, uniform="action_buttons")
        self._button(button_row, "Analyze Text", self.analyze, COLORS["teal"]).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        self._button(button_row, "Open Text File", self.open_text_file, COLORS["blue"]).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        self._button(button_row, "Clear", self.clear, "#637789").grid(row=0, column=2, sticky="ew", padx=3, pady=3)
        self._button(button_row, "Mark as Legitimate", lambda: self.save_review("ham"), "#3977A8").grid(row=1, column=0, columnspan=2, sticky="ew", padx=3, pady=3)
        self._button(button_row, "Mark as Suspicious", lambda: self.save_review("spam"), "#B45309").grid(row=1, column=2, sticky="ew", padx=3, pady=3)

        self.result_card = tk.Frame(
            panel_row,
            bg=COLORS["white"],
            padx=14,
            pady=12,
            highlightbackground=COLORS["line"],
            highlightthickness=1,
        )
        self.result_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.prediction_label = tk.Label(
            self.result_card,
            text="Enter text and select Analyze Text.",
            bg=COLORS["white"],
            fg=COLORS["ink"],
            font=("Segoe UI", 14, "bold"),
            anchor="w",
            justify="left",
            wraplength=500,
        )
        self.prediction_label.pack(fill="x")
        self.probability_label = tk.Label(
            self.result_card,
            text="",
            bg=COLORS["white"],
            fg=COLORS["muted"],
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
        )
        self.probability_label.pack(fill="x", pady=(6, 2))
        self.chart_frame = tk.Frame(self.result_card, bg=COLORS["white"])
        self.chart_frame.pack(fill="x", pady=(0, 6))

        tk.Label(
            self.result_card,
            text="Influential words",
            bg=COLORS["white"],
            fg=COLORS["ink"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(6, 4))
        explanation_frame = tk.Frame(self.result_card, bg=COLORS["white"])
        explanation_frame.pack(fill="both", expand=True)
        explanation_scrollbar = ttk.Scrollbar(explanation_frame, orient="vertical")
        self.explanation_box = tk.Text(
            explanation_frame,
            height=10,
            wrap="word",
            font=("Segoe UI", 10),
            bg=COLORS["white"],
            fg=COLORS["muted"],
            padx=8,
            pady=6,
            relief="solid",
            borderwidth=1,
            yscrollcommand=explanation_scrollbar.set,
        )
        explanation_scrollbar.configure(command=self.explanation_box.yview)
        explanation_scrollbar.pack(side="right", fill="y")
        self.explanation_box.pack(side="left", fill="both", expand=True)
        self.explanation_box.configure(state="disabled")

        self.result_warning_label = tk.Label(
            self.result_card,
            text="Scores are model estimates. They do not verify the sender or prove that a message is safe or fraudulent.",
            bg=COLORS["white"],
            fg="#7A5A19",
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=500,
        )
        self.result_warning_label.pack(fill="x", pady=(10, 0))
        self.result_card.bind("<Configure>", self._resize_result_text)

    def _build_results_tab(self) -> None:
        tk.Label(
            self.results_tab,
            text="Model evaluation and feature experiments",
            bg=COLORS["pale"],
            fg=COLORS["ink"],
            font=("Segoe UI", 13, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        metrics = self._read_metrics()
        columns = ("profile", "evaluation", "model", "accuracy", "precision", "recall", "f1", "roc_auc")
        table_frame = tk.Frame(self.results_tab, bg=COLORS["pale"])
        table_frame.pack(fill="x", pady=(0, 12))
        table = ttk.Treeview(table_frame, columns=columns, show="headings", height=9)
        headings = {
            "profile": "Text Type",
            "evaluation": "Evaluation Set",
            "model": "Model",
            "accuracy": "Accuracy (%)",
            "precision": "Precision (%)",
            "recall": "Recall (%)",
            "f1": "F1 Score (%)",
            "roc_auc": "ROC AUC (%)",
        }
        widths = {"profile": 135, "evaluation": 185, "model": 300, "accuracy": 110, "precision": 115, "recall": 105, "f1": 105, "roc_auc": 115}
        for column in columns:
            table.heading(column, text=headings[column])
            table.column(column, width=widths[column], anchor="center", stretch=True)
        if not metrics.empty:
            evaluation_names = {
                "stratified_test": "Internal holdout",
                "independent_external_test": "Independent external",
                "positive_only_external_challenge": "Positive-only challenge",
                "feature_comparison_test": "Feature comparison",
                "source_holdout_test": "SMS source holdout",
            }
            for _, row in metrics.iterrows():
                evaluation = str(row.get("evaluation_set", ""))
                values = [
                    {"sms": "SMS and alerts", "email": "Email", "jobs": "Job postings"}.get(str(row.get("profile", "")), str(row.get("profile", ""))),
                    evaluation_names.get(evaluation, evaluation),
                    str(row.get("model", "")),
                    *[self._format_metric(row.get(key)) for key in ("accuracy", "precision", "recall", "f1", "roc_auc")],
                ]
                table.insert("", "end", values=values)
        table_scrollbar = ttk.Scrollbar(table_frame, orient="horizontal", command=table.xview)
        table_vertical_scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=table.yview)
        table.configure(xscrollcommand=table_scrollbar.set)
        table.configure(yscrollcommand=table_vertical_scrollbar.set)
        table.pack(side="left", fill="x", expand=True)
        table_vertical_scrollbar.pack(side="right", fill="y")
        table_scrollbar.pack(fill="x")

        self.data_scope_label = self._read_only_text(self.results_tab, height=6)
        self.data_scope_label.pack(fill="x", pady=(0, 10))
        self._set_data_scope()

        tk.Label(
            self.results_tab,
            text="K-Means cluster selection",
            bg=COLORS["pale"],
            fg=COLORS["ink"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(2, 5))
        self.cluster_summary_label = self._read_only_text(self.results_tab, height=5)
        self.cluster_summary_label.pack(fill="x", pady=(0, 10))
        self._set_cluster_summary()

        self.external_sms_label = self._read_only_text(self.results_tab, height=3)
        self.external_sms_label.pack(fill="x", pady=(0, 8))
        self.external_email_label = self._read_only_text(self.results_tab, height=3)
        self.external_email_label.pack(fill="x", pady=(0, 8))
        self._set_external_summaries()

        tk.Label(
            self.results_tab,
            text="How to read these results",
            bg=COLORS["pale"],
            fg=COLORS["ink"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(8, 5))
        note = (
            "Precision shows how reliable a Spam alert is; Recall shows how many Spam examples were detected. "
            "Accuracy can be misleading when one class is much larger than the other. The SMS external set contains only scams, "
            "and the email external results include many false alerts. Feature comparison uses the same held-out records; "
            "the SMS source holdout trains on translated messages and tests a separate Arabic corpus. Neither result represents all messages in real use."
        )
        note_box = self._read_only_text(self.results_tab, height=4)
        note_box.pack(fill="x", pady=(0, 12))
        self._set_read_only_text(note_box, note)

        matrix_titles = {
            "sms": "SMS Confusion Matrix — Logistic Regression",
            "email": "Email Confusion Matrix — Logistic Regression",
            "jobs": "Job Posting Confusion Matrix — Logistic Regression",
        }
        for profile in ("sms", "email", "jobs"):
            image_path = MODEL_PATHS[profile].parent.parent / "outputs" / "figures" / f"{profile}_confusion_matrix.png"
            if image_path.exists():
                try:
                    image = tk.PhotoImage(file=str(image_path)).subsample(2, 2)
                    setattr(self, f"{profile}_confusion_image", image)
                    tk.Label(
                        self.results_tab,
                        text=matrix_titles[profile],
                        bg=COLORS["pale"],
                        fg=COLORS["ink"],
                        font=("Segoe UI", 11, "bold"),
                        anchor="w",
                    ).pack(fill="x", pady=(8, 3))
                    tk.Label(self.results_tab, image=image, bg=COLORS["pale"]).pack(anchor="center", pady=(0, 12))
                except tk.TclError:
                    continue

        extra_figures = (
            ("SMS Feature Comparison", "sms_feature_comparison.png"),
            ("SMS Source Holdout Confusion Matrix", "sms_source_holdout_confusion_matrix.png"),
        )
        for title, filename in extra_figures:
            image_path = OUTPUT_DIR / "figures" / filename
            if image_path.exists():
                try:
                    image = tk.PhotoImage(file=str(image_path)).subsample(2, 2)
                    setattr(self, f"extra_figure_{filename.replace('.', '_')}", image)
                    tk.Label(
                        self.results_tab,
                        text=title,
                        bg=COLORS["pale"],
                        fg=COLORS["ink"],
                        font=("Segoe UI", 11, "bold"),
                        anchor="w",
                    ).pack(fill="x", pady=(8, 3))
                    tk.Label(self.results_tab, image=image, bg=COLORS["pale"]).pack(anchor="center", pady=(0, 12))
                except tk.TclError:
                    continue



    def _read_only_text(self, parent: tk.Widget, height: int) -> tk.Text:
        frame = tk.Frame(parent, bg=COLORS["white"])
        scrollbar = ttk.Scrollbar(frame, orient="vertical")
        widget = tk.Text(
            frame,
            wrap="word",
            height=height,
            font=("Segoe UI", 10),
            bg=COLORS["white"],
            fg=COLORS["ink"],
            padx=12,
            pady=9,
            relief="solid",
            borderwidth=1,
            yscrollcommand=scrollbar.set,
        )
        scrollbar.configure(command=widget.yview)
        scrollbar.pack(side="right", fill="y")
        widget.pack(side="left", fill="both", expand=True)
        frame.pack(fill="x")
        widget.configure(state="disabled")
        widget._frame = frame
        return widget

    @staticmethod
    def _set_read_only_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")
        widget.yview_moveto(0)

    @staticmethod
    def _button(parent: tk.Widget, title: str, command, color: str) -> tk.Button:
        return tk.Button(
            parent,
            text=title,
            command=command,
            bg=color,
            fg=COLORS["white"],
            activebackground=color,
            activeforeground=COLORS["white"],
            relief="flat",
            padx=14,
            pady=8,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        )

    @staticmethod
    def _read_metrics() -> pd.DataFrame:
        return pd.read_csv(METRICS_PATH) if METRICS_PATH.exists() else pd.DataFrame()

    @staticmethod
    def _format_metric(value: object) -> str:
        try:
            if pd.isna(value):
                return "—"
            return f"{float(value) * 100:.1f}%"
        except (TypeError, ValueError):
            return "—"

    def _set_data_scope(self) -> None:
        if not METADATA_PATH.exists():
            self._set_read_only_text(self.data_scope_label, "Run the experiment to display dataset sizes.")
            return
        summary = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
        names = {"sms": "SMS and alerts", "email": "Email", "jobs": "Job postings"}
        lines = []
        for profile, details in summary.get("profiles", {}).items():
            raw = details.get("raw_data", {})
            cleaned = details.get("clean_data", {})
            name = names.get(profile, profile)
            lines.append(
                f"{name}: {raw.get('rows', 0):,} records before cleaning; "
                f"{cleaned.get('rows', 0):,} after cleaning ({cleaned.get('ham', 0):,} Ham, {cleaned.get('spam', 0):,} Spam)."
            )
            for source, counts in cleaned.get("by_source", {}).items():
                lines.append(f"  {source}: {counts.get('ham', 0):,} Ham and {counts.get('spam', 0):,} Spam.")
        self._set_read_only_text(self.data_scope_label, "\n".join(lines))

    def _set_external_summaries(self) -> None:
        if not METADATA_PATH.exists():
            message = "Run the experiment to display external evaluation results."
            self._set_read_only_text(self.external_sms_label, message)
            self._set_read_only_text(self.external_email_label, message)
            return
        summary = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
        profiles = summary.get("profiles", {})
        sms = profiles.get("sms", {}).get("external_test", {})
        if sms.get("rows"):
            sms_text = (
                f"External SMS challenge: detected {sms.get('spam_detected', 0)} of {sms['rows']} reported scams "
                f"(Recall {sms.get('recall', 0):.1%}). The set contains no legitimate examples, "
                "so Accuracy cannot be calculated."
            )
        else:
            sms_text = "No external SMS challenge set was available."
        self._set_read_only_text(self.external_sms_label, sms_text)

        email = profiles.get("email", {}).get("external_test", {})
        if email.get("rows"):
            email_text = (
                f"External email test: {email['rows']:,} English messages; "
                f"Accuracy {email.get('accuracy', 0):.1%}, Precision {email.get('precision', 0):.1%}, "
                f"Recall {email.get('recall', 0):.1%}, F1 {email.get('f1', 0):.1%}, "
                f"ROC AUC {email.get('roc_auc', 0):.3f}."
            )
        else:
            email_text = "No external email test set was available."
        self._set_read_only_text(self.external_email_label, email_text)

    def _set_cluster_summary(self) -> None:
        path = OUTPUT_DIR / "cluster_diagnostics.csv"
        if not path.exists():
            self._set_read_only_text(self.cluster_summary_label, "Run the experiment to display cluster analysis.")
            return
        diagnostics = pd.read_csv(path)
        if diagnostics.empty:
            self._set_read_only_text(self.cluster_summary_label, "No usable cluster measurements were produced.")
            return
        names = {"sms": "SMS", "email": "Email", "jobs": "Job postings"}
        lines = []
        for profile in ("sms", "email", "jobs"):
            rows = diagnostics[diagnostics["profile"] == profile]
            if rows.empty:
                continue
            best = rows.sort_values(["silhouette", "cluster_count"], ascending=[False, True]).iloc[0]
            lines.append(
                f"{names[profile]}: selected {int(best['cluster_count'])} groups; "
                f"silhouette score {best['silhouette']:.3f}."
            )
            cluster_path = OUTPUT_DIR / f"{profile}_clusters.csv"
            if cluster_path.exists():
                clusters = pd.read_csv(cluster_path).sort_values("cluster")
                for _, cluster in clusters.iterrows():
                    terms = str(cluster.get("top_terms", "")).strip()
                    if terms:
                        lines.append(f"  Group {int(cluster['cluster'])}: {terms}")
        self._set_read_only_text(self.cluster_summary_label, "\n".join(lines))

    def _profile(self) -> str:
        return self.profile_by_label.get(self.profile_var.get(), "sms")

    def _profile_changed(self, _event=None) -> None:
        profile = self._profile()
        self.prediction_label.configure(
            text=f"Paste {PROFILE_TERMS[profile]['item']} and select Analyze Text.",
            fg=COLORS["ink"],
        )
        self.probability_label.configure(text="")
        self._set_read_only_text(self.explanation_box, "")
        for child in self.chart_frame.winfo_children():
            child.destroy()

    def open_text_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Open a text file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if path:
            content = Path(path).read_text(encoding="utf-8", errors="replace")
            self.message_box.delete("1.0", "end")
            self.message_box.insert("1.0", content)

    def clear(self) -> None:
        self.message_box.delete("1.0", "end")
        self._profile_changed()

    def save_review(self, label: str) -> None:
        text = self.message_box.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("Empty text", "Enter text before saving a review.")
            return
        profile = self._profile()
        REVIEWED_EXAMPLES_FILE.parent.mkdir(parents=True, exist_ok=True)
        if REVIEWED_EXAMPLES_FILE.exists():
            reviewed = pd.read_csv(REVIEWED_EXAMPLES_FILE)
        else:
            reviewed = pd.DataFrame(columns=["profile", "text", "label", "source"])
        if "profile" not in reviewed:
            reviewed["profile"] = "sms"
        else:
            reviewed["profile"] = reviewed["profile"].fillna("sms").astype(str)
        reviewed = reviewed[~((reviewed["profile"] == profile) & (reviewed["text"].map(review_key) == review_key(text)))]
        reviewed = reviewed.reset_index(drop=True)
        reviewed.loc[len(reviewed)] = {"profile": profile, "text": text, "label": label, "source": "User review"}
        reviewed.to_csv(REVIEWED_EXAMPLES_FILE, index=False, encoding="utf-8-sig")
        self.reviewed_labels[f"{profile}:{review_key(text)}"] = label
        self.analyze()
        messagebox.showinfo(
            "Review saved",
            "This example is saved for this category. Close the app and run python -m src.run_experiment to retrain the models.",
        )

    def analyze(self) -> None:
        text = self.message_box.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("Empty text", "Enter text before selecting Analyze Text.")
            return
        profile = self._profile()
        pipeline = self.models[profile]
        classifier = pipeline["classifier"]
        vectorizer = pipeline["vectorizer"]
        probabilities = classifier.predict_proba(vectorizer.transform([text]))[0]
        classes = list(classifier.classes_)
        risk_score = float(probabilities[classes.index("spam")])
        safe_score = float(probabilities[classes.index("ham")])
        reviewed_label = self.reviewed_labels.get(f"{profile}:{review_key(text)}")
        terms = PROFILE_TERMS[profile]

        if reviewed_label == "ham":
            title = f"Your saved label: {terms['safe']}"
            color = COLORS["teal"]
        elif reviewed_label == "spam":
            title = f"Your saved label: {terms['risk']}"
            color = COLORS["orange"]
        elif risk_score >= 0.5:
            title = f"Model prediction: {terms['risk']}"
            color = COLORS["orange"]
        else:
            title = f"Model prediction: {terms['safe']}"
            color = COLORS["teal"]

        self.prediction_label.configure(text=title, fg=color)
        score_title = "Model scores before your saved label:" if reviewed_label else "Model scores:"
        self.probability_label.configure(
            text=f"{score_title}\nSpam score: {risk_score * 100:.1f}%    |    Ham score: {safe_score * 100:.1f}%"
        )
        self._draw_probability_chart(safe_score, risk_score)

        explanation = explain_message(pipeline, text)
        positive = ", ".join(term for term, _ in explanation["spam"]) or "No word features increased the Spam score."
        negative = ", ".join(term for term, _ in explanation["ham"]) or "No word features decreased the Spam score."
        if reviewed_label:
            note = "The saved label is a manual review. Scores still come from the original model."
        elif profile == "sms":
            note = "Part of the SMS training set is machine-translated and may differ from messages used by Egyptian companies."
        elif profile == "email":
            note = "The bilingual email dataset is limited; the external evaluation uses English emails."
        else:
            note = "The job-posting data is in English and does not represent current Egyptian listings."
        self._set_read_only_text(
            self.explanation_box,
            f"Word features increasing the Spam score: {positive}\n"
            f"Word features decreasing the Spam score: {negative}\n"
            f"The model also uses character features, which are not listed here.\n\n{note}",
        )

    def _draw_probability_chart(self, safe_score: float, risk_score: float) -> None:
        for child in self.chart_frame.winfo_children():
            child.destroy()
        width = max(300, self.chart_frame.winfo_width() - 30)
        figure = Figure(figsize=(min(6.2, width / 100), 1.9), dpi=100)
        axis = figure.add_subplot(111)
        axis.barh(["Ham score", "Spam score"], [safe_score * 100, risk_score * 100], color=[COLORS["teal"], COLORS["orange"]])
        axis.set_xlim(0, 100)
        axis.set_xlabel("Model score (%)")
        axis.set_xticks([0, 25, 50, 75, 100])
        axis.grid(axis="x", alpha=0.2)
        figure.tight_layout(pad=0.8)
        canvas = FigureCanvasTkAgg(figure, master=self.chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="x")
        self.probability_figure = figure
        self.probability_canvas = canvas


def main() -> None:
    root = tk.Tk()
    try:
        MessageSafetyApp(root)
    except FileNotFoundError as error:
        root.destroy()
        messagebox.showerror("Models unavailable", str(error))
        return
    root.mainloop()


if __name__ == "__main__":
    main()
