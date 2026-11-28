from __future__ import annotations

import json

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import auc, roc_curve

from .config import FIGURE_DIR, METADATA_PATH, METRICS_PATH, MODEL_DIR, MODEL_PATHS, OUTPUT_DIR, RANDOM_STATE
from .data import data_counts, load_external_challenge, load_profile_data, load_reviewed_examples
from .features import normalize_text
from .modeling import (
    calculate_metrics,
    compare_feature_sets,
    cluster_spam_messages,
    evaluate_cluster_counts,
    fit_final_pipeline,
    remove_duplicates,
    split_data,
    train_and_evaluate,
    tune_models,
)


PROFILE_NAMES = {"sms": "SMS and alerts", "email": "Email", "jobs": "Job postings"}


# Save evaluation plots.
def _save_figures(profile: str, details: dict[str, object], clusters: pd.DataFrame) -> None:
    actual = details["y_test"]
    matrix = details["confusion_matrix"]
    fig, ax = plt.subplots(figsize=(7.2, 6.0), facecolor="#FFFFFF")
    image = ax.imshow(matrix, cmap="Blues", interpolation="nearest")
    ax.set_xticks([0, 1], labels=["Ham", "Spam"], fontsize=13)
    ax.set_yticks([0, 1], labels=["Ham", "Spam"], fontsize=13)
    ax.set_xlabel("Predicted label", fontsize=13, labelpad=10)
    ax.set_ylabel("Actual label", fontsize=13, labelpad=10)
    ax.set_title(f"{PROFILE_NAMES[profile]} — Logistic Regression", fontsize=16, fontweight="bold", pad=16)
    ax.set_xticks(np.arange(-0.5, 2, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, 2, 1), minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=3)
    ax.tick_params(which="minor", bottom=False, left=False)
    threshold = matrix.max() * 0.55
    for (row, column), value in np.ndenumerate(matrix):
        label_color = "white" if value >= threshold else "#17324D"
        ax.text(
            column,
            row,
            f"{value:,}",
            ha="center",
            va="center",
            color=label_color,
            fontsize=19,
            fontweight="bold",
        )
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"{profile}_confusion_matrix.png", dpi=180, facecolor=fig.get_facecolor())
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    classifiers = [("Logistic Regression", details["logistic_probabilities"], details["pipeline"]["classifier"].classes_)]
    if details["knn_probabilities"] is not None:
        classifiers.append(("K-Nearest Neighbors", details["knn_probabilities"], ["ham", "spam"]))
    for name, probabilities, classes in classifiers:
        spam_index = list(classes).index("spam")
        false_positive, true_positive, _ = roc_curve(actual == "spam", probabilities[:, spam_index])
        ax.plot(false_positive, true_positive, label=f"{name} (AUC {auc(false_positive, true_positive):.3f})")
    ax.plot([0, 1], [0, 1], linestyle="--", color="#888888", label="Random reference")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title(f"ROC Curve — {PROFILE_NAMES[profile]}")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"{profile}_roc_curve.png", dpi=150)
    plt.close(fig)

    comparison = details["metrics"].set_index("model")
    fig, ax = plt.subplots(figsize=(7.2, 4.8))
    comparison["f1"].plot(kind="bar", color=["#0E7490", "#E58B42"][: len(comparison)], ax=ax)
    ax.set_ylim(0, 1)
    ax.set_ylabel("F1 score")
    ax.set_title(f"Model Comparison — {PROFILE_NAMES[profile]}")
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"{profile}_model_comparison.png", dpi=150)
    plt.close(fig)

    if not clusters.empty:
        fig, ax = plt.subplots(figsize=(7.2, 4.8))
        ax.bar(clusters["cluster"].astype(str), clusters["message_count"], color="#3977A8")
        ax.set_xlabel("Cluster number")
        ax.set_ylabel("Suspicious examples")
        ax.set_title(f"Unsupervised Text Groups — {PROFILE_NAMES[profile]}")
        ax.grid(axis="y", alpha=0.2)
        fig.tight_layout()
        fig.savefig(FIGURE_DIR / f"{profile}_clusters.png", dpi=150)
        plt.close(fig)


def _save_feature_comparison(profile: str, rows: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 4.8))
    chart = rows.set_index("feature_name")[["f1", "recall"]]
    chart.plot(kind="bar", color=["#0E7490", "#E58B42"], ax=ax)
    ax.set_ylim(0, 1)
    ax.set_ylabel("Score")
    ax.set_xlabel("")
    ax.set_title(f"Word and Character Features — {PROFILE_NAMES[profile]}")
    ax.legend(["F1", "Recall"])
    ax.grid(axis="y", alpha=0.2)
    ax.tick_params(axis="x", rotation=0)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"{profile}_feature_comparison.png", dpi=150)
    plt.close(fig)


def _save_source_confusion_matrix(matrix: np.ndarray) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 5.2), facecolor="#FFFFFF")
    image = ax.imshow(matrix, cmap="Blues", interpolation="nearest")
    ax.set_xticks([0, 1], labels=["Ham", "Spam"])
    ax.set_yticks([0, 1], labels=["Ham", "Spam"])
    ax.set_xlabel("Predicted label")
    ax.set_ylabel("Actual label")
    ax.set_title("SMS Source Holdout — Train: Translated, Test: Arabic")
    threshold = matrix.max() * 0.55
    for (row, column), value in np.ndenumerate(matrix):
        ax.text(column, row, f"{value:,}", ha="center", va="center",
                color="white" if value >= threshold else "#17324D", fontsize=16, fontweight="bold")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "sms_source_holdout_confusion_matrix.png", dpi=170)
    plt.close(fig)


def _save_cluster_diagnostics(profile: str, rows: pd.DataFrame) -> None:
    if rows.empty:
        return
    fig, left = plt.subplots(figsize=(7.2, 4.8))
    right = left.twinx()
    left.plot(rows["cluster_count"], rows["inertia"], marker="o", color="#3977A8", label="Inertia")
    right.plot(rows["cluster_count"], rows["silhouette"], marker="s", color="#E58B42", label="Silhouette")
    left.set_xlabel("Number of clusters")
    left.set_ylabel("Inertia", color="#3977A8")
    right.set_ylabel("Silhouette score", color="#B9631E")
    right.set_ylim(-1, 1)
    left.set_title(f"Choosing the Number of Text Groups — {PROFILE_NAMES[profile]}")
    left.grid(alpha=0.2)
    lines = left.get_lines() + right.get_lines()
    left.legend(lines, [line.get_label() for line in lines], loc="best")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"{profile}_cluster_selection.png", dpi=150)
    plt.close(fig)

def _without_training_duplicates(external: pd.DataFrame, training: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    if external.empty:
        return external, 0
    training_keys = set(training["text"].map(normalize_text))
    external = external.copy()
    external["_key"] = external["text"].map(normalize_text)
    overlaps = external["_key"].isin(training_keys)
    removed = int(overlaps.sum())
    result = external.loc[~overlaps].drop(columns="_key").reset_index(drop=True)
    return result, removed


def _apply_reviewed_examples(
    training: pd.DataFrame,
    reviewed: pd.DataFrame,
) -> tuple[pd.DataFrame, int, int]:
    if reviewed.empty:
        return training.copy(), 0, 0

    reviewed = reviewed.copy()
    reviewed["normalized_text"] = reviewed["text"].map(normalize_text)
    reviewed = reviewed[reviewed["normalized_text"].str.len() > 0]
    reviewed = reviewed.drop_duplicates("normalized_text", keep="last")
    reviewed_keys = set(reviewed["normalized_text"])

    training = training.copy()
    training["normalized_text"] = training["text"].map(normalize_text)
    overridden = int(training["normalized_text"].isin(reviewed_keys).sum())
    training = training[~training["normalized_text"].isin(reviewed_keys)].drop(columns="normalized_text")
    reviewed = reviewed.drop(columns="normalized_text")

    combined = pd.concat([training, reviewed], ignore_index=True)
    final_data, removed = remove_duplicates(combined)
    return final_data, overridden, removed


# Evaluate the model on separate data.
def _evaluate_external(
    profile: str,
    pipeline: dict[str, object],
    external: pd.DataFrame,
    metrics: list[dict[str, object]],
) -> dict[str, object]:
    if external.empty:
        return {"rows": 0}
    vectorizer = pipeline["vectorizer"]
    classifier = pipeline["classifier"]
    matrix = vectorizer.transform(external["text"].tolist())
    predictions = classifier.predict(matrix)
    probabilities = classifier.predict_proba(matrix)
    classes = list(classifier.classes_)
    positive_index = classes.index("spam")
    target = external["label"].to_numpy()

    if len(np.unique(target)) == 1:
        detected = int((predictions == "spam").sum())
        recall = float((predictions == "spam").mean())
        result = {"rows": int(len(external)), "spam_detected": detected, "recall": recall}
        metrics.append(
            {
                "profile": profile,
                "evaluation_set": "positive_only_external_challenge",
                "model": "Logistic Regression",
                "accuracy": np.nan,
                "precision": np.nan,
                "recall": recall,
                "f1": np.nan,
                "roc_auc": np.nan,
                "rows": len(external),
            }
        )
    else:
        result = {"rows": int(len(external)), **calculate_metrics(target, predictions, probabilities, classes)}
        metrics.append(
            {
                "profile": profile,
                "evaluation_set": "independent_external_test",
                "model": "Logistic Regression",
                **{key: result[key] for key in ("accuracy", "precision", "recall", "f1", "roc_auc")},
                "rows": len(external),
            }
        )

    pd.DataFrame(
        {
            "text": external["text"],
            "actual": target,
            "predicted": predictions,
            "spam_score": probabilities[:, positive_index],
        }
    ).to_csv(OUTPUT_DIR / f"{profile}_external_predictions.csv", index=False, encoding="utf-8-sig")
    return result


def main() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading the SMS, email, and job-posting datasets...")
    raw_profiles = load_profile_data()
    metric_rows: list[dict[str, object]] = []
    feature_rows: list[dict[str, object]] = []
    tuning_rows: list[dict[str, object]] = []
    cluster_diagnostic_rows: list[dict[str, object]] = []
    error_rows: list[dict[str, object]] = []
    summary: dict[str, object] = {"random_state": RANDOM_STATE, "profiles": {}}

        # Train one model for each text type.
    for profile, raw in raw_profiles.items():
        cleaned, removed = remove_duplicates(raw)
        if cleaned["label"].nunique() != 2 or cleaned["label"].value_counts().min() < 4:
            raise ValueError(f"بيانات {PROFILE_NAMES[profile]} لا تحتوي أمثلة كافية من الفئتين.")

        # Split the labeled data.
        train, test = split_data(cleaned)
        compare_knn = profile in {"sms", "email"}
        print(
            f"{PROFILE_NAMES[profile]}: {len(cleaned):,} unique examples, "
            f"{len(train):,} train, {len(test):,} test."
        )
        if profile in {"sms", "email"}:
            print("Selecting model settings on a validation split...")
            settings = tune_models(train, compare_knn=compare_knn)
        else:
            settings = {
                "logistic_c": 2.0,
                "logistic_validation_f1": None,
                "knn_neighbors": 5,
                "knn_validation_f1": None,
                "results": pd.DataFrame(columns=["model", "parameter", "validation_f1"]),
            }
        selected_tuning = settings["results"].copy()
        selected_tuning.insert(0, "profile", profile)
        tuning_rows.extend(selected_tuning.to_dict(orient="records"))

        print(
            f"Training the selected models on CPU (Logistic Regression C={settings['logistic_c']:g}"
            + (f", KNN k={settings['knn_neighbors']}" if compare_knn else "")
            + ")..."
        )
        details = train_and_evaluate(
            train,
            test,
            compare_knn=compare_knn,
            logistic_c=settings["logistic_c"],
            knn_neighbors=settings["knn_neighbors"],
        )

        rows = details["metrics"].copy()
        rows.insert(0, "profile", profile)
        rows.insert(1, "evaluation_set", "stratified_test")
        rows["rows"] = len(test)
        metric_rows.extend(rows.to_dict(orient="records"))

        if profile in {"sms", "email"}:
            print(f"Comparing word and character features for {PROFILE_NAMES[profile]}...")
            ablation = compare_feature_sets(train, test)
            ablation.insert(0, "profile", profile)
            ablation.insert(1, "evaluation_set", "feature_comparison_test")
            ablation["rows"] = len(test)
            for record in ablation.to_dict(orient="records"):
                metric_rows.append(
                    {
                        "profile": profile,
                        "evaluation_set": "feature_comparison_test",
                        "model": f"Logistic Regression - {record['feature_name']}",
                        **{key: record[key] for key in ("accuracy", "precision", "recall", "f1", "roc_auc", "rows")},
                        "feature_count": record["feature_count"],
                        "feature_set": record["feature_set"],
                    }
                )
            feature_rows.extend(ablation.to_dict(orient="records"))
            _save_feature_comparison(profile, ablation)
        else:
            ablation = pd.DataFrame()

        spam_training_texts = train.loc[train["label"] == "spam", "text"].tolist()
        cluster_diagnostics = evaluate_cluster_counts(spam_training_texts)
        if not cluster_diagnostics.empty:
            selected_cluster_count = int(
                cluster_diagnostics.sort_values(
                    ["silhouette", "cluster_count"], ascending=[False, True]
                ).iloc[0]["cluster_count"]
            )
            cluster_diagnostics.insert(0, "profile", profile)
            cluster_diagnostic_rows.extend(cluster_diagnostics.to_dict(orient="records"))
            _save_cluster_diagnostics(profile, cluster_diagnostics)
            selected_silhouette = float(
                cluster_diagnostics.loc[
                    cluster_diagnostics["cluster_count"] == selected_cluster_count, "silhouette"
                ].iloc[0]
            )
        else:
            selected_cluster_count = min(5, max(2, len(spam_training_texts) - 1))
            selected_silhouette = None

        classes = list(details["pipeline"]["classifier"].classes_)
        positive_index = classes.index("spam")
        predictions = pd.DataFrame(
            {
                "text": test["text"],
                "source": test["source"],
                "actual": test["label"],
                "predicted": details["logistic_predictions"],
                "spam_score": details["logistic_probabilities"][:, positive_index],
            }
        )
        predictions.to_csv(OUTPUT_DIR / f"{profile}_test_predictions.csv", index=False, encoding="utf-8-sig")

        clusters = cluster_spam_messages(spam_training_texts, cluster_count=selected_cluster_count)
        clusters.insert(0, "selected_cluster_count", selected_cluster_count)
        clusters.to_csv(OUTPUT_DIR / f"{profile}_clusters.csv", index=False, encoding="utf-8-sig")
        _save_figures(profile, details, clusters)

        errors = predictions[predictions["actual"] != predictions["predicted"]].copy()
        errors.insert(0, "profile", profile)
        errors["error_type"] = np.where(
            (errors["actual"] == "ham") & (errors["predicted"] == "spam"),
            "False positive: safe text flagged",
            "False negative: suspicious text missed",
        )
        error_rows.extend(errors.to_dict(orient="records"))

        # Apply reviewed labels before fitting the saved model.
        reviewed = load_reviewed_examples(profile)
        final_data, overridden_count, final_removed = _apply_reviewed_examples(cleaned, reviewed)
        final_pipeline = fit_final_pipeline(final_data, logistic_c=settings["logistic_c"])
        joblib.dump(final_pipeline, MODEL_PATHS[profile])

        external = load_external_challenge(profile)
        external, overlap_count = _without_training_duplicates(external, final_data)
        external_summary = _evaluate_external(profile, final_pipeline, external, metric_rows)
        external_summary["training_overlaps_removed"] = overlap_count

        summary["profiles"][profile] = {
            "display_name": PROFILE_NAMES[profile],
            "raw_data": data_counts(raw),
            "clean_data": data_counts(cleaned),
            "duplicates_removed": int(removed),
            "training_rows": int(len(train)),
            "test_rows": int(len(test)),
            "feature_count": details["feature_count"],
            "selected_settings": {
                "logistic_regression_C": settings["logistic_c"],
                "logistic_validation_f1": settings["logistic_validation_f1"],
                "knn_neighbors": settings["knn_neighbors"] if compare_knn else None,
                "knn_validation_f1": settings["knn_validation_f1"],
            },
            "feature_comparison": ablation.to_dict(orient="records"),
            "cluster_selection": {
                "selected_cluster_count": selected_cluster_count,
                "silhouette": selected_silhouette,
            },
            "internal_test_errors": int(len(errors)),
            "final_model_rows": int(len(final_data)),
            "reviewed_examples_added": int(len(reviewed)),
            "reviewed_examples_overriding_training": overridden_count,
            "final_duplicate_rows_removed": final_removed,
            "model_path": str(MODEL_PATHS[profile]),
            "external_test": external_summary,
            "metrics": details["metrics"].to_dict(orient="records"),
        }

    # Test transfer from translated SMS to a separate Arabic source.
    sms_clean, _ = remove_duplicates(raw_profiles["sms"])
    translated_sms = sms_clean[sms_clean["source"] == "Machine-translated SMS"].reset_index(drop=True)
    native_sms = sms_clean[sms_clean["source"] == "Arabic SMS corpus"].reset_index(drop=True)
    source_holdout: dict[str, object] = {"rows": 0}
    if (
        len(translated_sms) >= 10
        and native_sms["label"].nunique() == 2
        and translated_sms["label"].nunique() == 2
    ):
        source_settings = tune_models(translated_sms, compare_knn=False)
        source_result = train_and_evaluate(
            translated_sms,
            native_sms,
            compare_knn=False,
            logistic_c=source_settings["logistic_c"],
        )
        source_metrics = source_result["metrics"].iloc[0].to_dict()
        source_metrics.update(
            {
                "profile": "sms",
                "evaluation_set": "source_holdout_test",
                "model": "Logistic Regression (translated-to-Arabic source holdout)",
                "rows": len(native_sms),
            }
        )
        metric_rows.append(source_metrics)
        source_pipeline = source_result["pipeline"]
        source_classes = list(source_pipeline["classifier"].classes_)
        spam_index = source_classes.index("spam")
        source_predictions = pd.DataFrame(
            {
                "text": native_sms["text"],
                "actual": native_sms["label"],
                "predicted": source_result["logistic_predictions"],
                "spam_score": source_result["logistic_probabilities"][:, spam_index],
                "source": native_sms["source"],
            }
        )
        source_predictions.to_csv(
            OUTPUT_DIR / "sms_source_holdout_predictions.csv", index=False, encoding="utf-8-sig"
        )
        source_errors = source_predictions[source_predictions["actual"] != source_predictions["predicted"]].copy()
        source_errors.insert(0, "profile", "sms")
        source_errors["error_type"] = np.where(
            (source_errors["actual"] == "ham") & (source_errors["predicted"] == "spam"),
            "False positive: safe text flagged",
            "False negative: suspicious text missed",
        )
        error_rows.extend(source_errors.to_dict(orient="records"))
        _save_source_confusion_matrix(source_result["confusion_matrix"])
        source_holdout = {
            "train_source": "Machine-translated SMS",
            "test_source": "Arabic SMS corpus",
            "train_rows": int(len(translated_sms)),
            "test_rows": int(len(native_sms)),
            "selected_C": source_settings["logistic_c"],
            "validation_f1": source_settings["logistic_validation_f1"],
            **source_metrics,
            "interpretation": "This source-level result measures transfer from translated SMS to a separate Arabic source. It is not an estimate of current Egyptian message performance.",
        }
        print(
            "SMS source holdout (translated train to native Arabic test): "
            f"F1={source_holdout['f1']:.3f}, Recall={source_holdout['recall']:.3f}."
        )

    # Save the results and dataset details.
    pd.DataFrame(metric_rows).to_csv(METRICS_PATH, index=False, encoding="utf-8-sig")
    pd.DataFrame(feature_rows).to_csv(OUTPUT_DIR / "feature_comparison.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(tuning_rows).to_csv(OUTPUT_DIR / "model_tuning.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(cluster_diagnostic_rows).to_csv(
        OUTPUT_DIR / "cluster_diagnostics.csv", index=False, encoding="utf-8-sig"
    )
    pd.DataFrame(error_rows).to_csv(OUTPUT_DIR / "error_analysis.csv", index=False, encoding="utf-8-sig")
    summary["sms_source_holdout"] = source_holdout
    summary["limitations"] = [
        "The SMS translation collection is machine-translated from an English benchmark and is not native Egyptian SMS.",
        "The Arabic SMS source is small, so the SMS result should be treated as a classroom prototype.",
        "The bilingual email collection is small; its English external set is reported separately.",
        "The job postings are English-language examples; they do not represent the current Egyptian job market.",
        "Text-only scores cannot authenticate a sender or prove that a message is safe or fraudulent.",
    ]
    METADATA_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\nHeld-out results (higher is better):")
    print(pd.DataFrame(metric_rows).to_string(index=False, float_format=lambda value: f"{value:.4f}"))
    print("\nSaved the models, feature comparisons, tuning results, cluster analysis, and error examples.")
    print("The desktop app can now open offline.")
    print("Run: python -m src.gui_app")


if __name__ == "__main__":
    main()
