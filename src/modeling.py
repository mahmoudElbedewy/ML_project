from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    silhouette_score,
)
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from sklearn.neighbors import KNeighborsClassifier

from .config import RANDOM_STATE, TEST_SIZE
from .features import build_vectorizer, normalize_text


# Remove repeated text and labels that disagree.
def remove_duplicates(frame: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    original_count = len(frame)
    result = frame.copy()
    result["normalized_text"] = result["text"].map(normalize_text)
    result = result[result["normalized_text"].str.len() > 0]
    conflicts = result.groupby("normalized_text")["label"].nunique()
    conflicting_texts = set(conflicts[conflicts > 1].index)
    result = result[~result["normalized_text"].isin(conflicting_texts)]
    result = result.drop_duplicates("normalized_text", keep="first").reset_index(drop=True)
    return result.drop(columns="normalized_text"), original_count - len(result)


# Keep paired email versions on the same side of the split.
def split_data(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    groups = frame.get("group_id")
    if groups is not None and groups.fillna("").astype(str).str.len().gt(0).all():
        splitter = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=RANDOM_STATE)
        train_indices, test_indices = next(
            splitter.split(np.zeros(len(frame)), frame["label"], groups=groups.astype(str))
        )
    else:
        indices = np.arange(len(frame))
        train_indices, test_indices = train_test_split(
            indices,
            test_size=TEST_SIZE,
            random_state=RANDOM_STATE,
            stratify=frame["label"],
        )
    return frame.iloc[train_indices].reset_index(drop=True), frame.iloc[test_indices].reset_index(drop=True)


# Calculate scores from the test labels and predictions.
def calculate_metrics(y_test: np.ndarray, y_pred: np.ndarray, y_prob: np.ndarray, classes: list[str]) -> dict[str, float]:
    spam_index = classes.index("spam")
    spam_scores = y_prob[:, spam_index]
    actual_positive = y_test == "spam"
    predicted_positive = y_pred == "spam"
    return {
        "accuracy": float(accuracy_score(y_test, y_pred)),
        "precision": float(precision_score(actual_positive, predicted_positive, zero_division=0)),
        "recall": float(recall_score(actual_positive, predicted_positive, zero_division=0)),
        "f1": float(f1_score(actual_positive, predicted_positive, zero_division=0)),
        "roc_auc": float(roc_auc_score(actual_positive, spam_scores)),
    }


# Train the main Logistic Regression model.
def _fit_logistic(X_train, y_train: np.ndarray, C: float = 2.0) -> LogisticRegression:
    model = LogisticRegression(
        max_iter=1200,
        class_weight="balanced",
        C=C,
        solver="liblinear",
        random_state=RANDOM_STATE,
    )
    model.fit(X_train, y_train)
    return model


# Train the models and compare their test results.
def train_and_evaluate(
    train: pd.DataFrame,
    test: pd.DataFrame,
    compare_knn: bool = False,
    logistic_c: float = 2.0,
    knn_neighbors: int = 5,
    feature_set: str = "combined",
) -> dict[str, object]:
    vectorizer = build_vectorizer(feature_set)
    # Learn text features from training data only.
    X_train = vectorizer.fit_transform(train["text"].tolist())
    X_test = vectorizer.transform(test["text"].tolist())
    y_train = train["label"].to_numpy()
    y_test = test["label"].to_numpy()

    model = _fit_logistic(X_train, y_train, C=logistic_c)
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)
    classes = list(model.classes_)
    rows = [{"model": f"Logistic Regression (C={logistic_c:g})", **calculate_metrics(y_test, y_pred, y_prob, classes)}]
    knn_pred = None
    knn_prob = None

    if compare_knn:
        knn = KNeighborsClassifier(
            n_neighbors=min(knn_neighbors, len(train)),
            weights="distance",
            metric="cosine",
            algorithm="brute",
            n_jobs=-1,
        )
        # Compare a weighted KNN with the main model.
        knn.fit(X_train, y_train)
        knn_pred = knn.predict(X_test)
        knn_prob = knn.predict_proba(X_test)
        rows.append({"model": f"K-Nearest Neighbors (k={min(knn_neighbors, len(train))})", **calculate_metrics(y_test, knn_pred, knn_prob, list(knn.classes_))})

    return {
        "pipeline": {"vectorizer": vectorizer, "classifier": model, "classes": model.classes_},
        "y_test": y_test,
        "logistic_predictions": y_pred,
        "logistic_probabilities": y_prob,
        "knn_predictions": knn_pred,
        "knn_probabilities": knn_prob,
        "metrics": pd.DataFrame(rows),
        "confusion_matrix": confusion_matrix(y_test, y_pred, labels=["ham", "spam"]),
        "feature_count": int(X_train.shape[1]),
    }


# Try model settings on a validation portion of the training data.
def tune_models(train: pd.DataFrame, compare_knn: bool = False) -> dict[str, object]:
    groups = train.get("group_id")
    if groups is not None and groups.fillna("").astype(str).str.len().gt(0).all():
        splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
        fit_indices, validation_indices = next(
            splitter.split(np.zeros(len(train)), train["label"], groups=groups.astype(str))
        )
        fit_rows = train.iloc[fit_indices].reset_index(drop=True)
        validation_rows = train.iloc[validation_indices].reset_index(drop=True)
    else:
        fit_rows, validation_rows = train_test_split(
            train,
            test_size=0.2,
            random_state=RANDOM_STATE,
            stratify=train["label"],
        )
    vectorizer = build_vectorizer("combined")
    X_fit = vectorizer.fit_transform(fit_rows["text"].tolist())
    X_validation = vectorizer.transform(validation_rows["text"].tolist())
    y_fit = fit_rows["label"].to_numpy()
    y_validation = validation_rows["label"].to_numpy()
    rows: list[dict[str, object]] = []

    logistic_scores = []
    for value in (0.5, 2.0, 4.0):
        model = _fit_logistic(X_fit, y_fit, C=value)
        predictions = model.predict(X_validation)
        score = float(f1_score(y_validation, predictions, pos_label="spam", zero_division=0))
        logistic_scores.append((score, value))
        rows.append({"model": "Logistic Regression", "parameter": f"C={value:g}", "validation_f1": score})

    best_logistic_f1, best_c = max(logistic_scores, key=lambda item: (item[0], -item[1]))
    best_k = 5
    best_knn_f1 = np.nan
    if compare_knn:
        knn_scores = []
        for value in (3, 5, 7):
            neighbors = min(value, len(fit_rows))
            model = KNeighborsClassifier(
                n_neighbors=neighbors,
                weights="distance",
                metric="cosine",
                algorithm="brute",
                n_jobs=-1,
            )
            model.fit(X_fit, y_fit)
            predictions = model.predict(X_validation)
            score = float(f1_score(y_validation, predictions, pos_label="spam", zero_division=0))
            knn_scores.append((score, neighbors))
            rows.append({"model": "K-Nearest Neighbors", "parameter": f"k={neighbors}", "validation_f1": score})
        best_knn_f1, best_k = max(knn_scores, key=lambda item: (item[0], -item[1]))

    return {
        "logistic_c": float(best_c),
        "logistic_validation_f1": float(best_logistic_f1),
        "knn_neighbors": int(best_k),
        "knn_validation_f1": float(best_knn_f1) if compare_knn else None,
        "results": pd.DataFrame(rows),
    }


# Compare word and character features on the same held-out rows.
def compare_feature_sets(train: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    y_train = train["label"].to_numpy()
    y_test = test["label"].to_numpy()
    rows: list[dict[str, object]] = []
    names = {"word": "Word TF-IDF", "char": "Character TF-IDF", "combined": "Word + character TF-IDF"}

    for feature_set in ("word", "char", "combined"):
        vectorizer = build_vectorizer(feature_set)
        X_train = vectorizer.fit_transform(train["text"].tolist())
        X_test = vectorizer.transform(test["text"].tolist())
        model = _fit_logistic(X_train, y_train, C=2.0)
        predictions = model.predict(X_test)
        probabilities = model.predict_proba(X_test)
        row = {
            "feature_set": feature_set,
            "feature_name": names[feature_set],
            "feature_count": int(X_train.shape[1]),
            **calculate_metrics(y_test, predictions, probabilities, list(model.classes_)),
        }
        rows.append(row)

    return pd.DataFrame(rows)


# Check several cluster counts and keep the one with the strongest silhouette score.
def evaluate_cluster_counts(texts: list[str], max_clusters: int = 5) -> pd.DataFrame:
    if len(texts) < 3:
        return pd.DataFrame(columns=["cluster_count", "inertia", "silhouette"])

    vectorizer = TfidfVectorizer(
        preprocessor=normalize_text,
        lowercase=False,
        token_pattern=r"(?u)\b\w+\b",
        ngram_range=(1, 2),
        min_df=2,
        max_features=12000,
        sublinear_tf=True,
    )
    X = vectorizer.fit_transform(texts)
    if X.shape[1] == 0:
        return pd.DataFrame(columns=["cluster_count", "inertia", "silhouette"])

    rows = []
    sample_size = min(300, len(texts))
    for cluster_count in range(2, min(max_clusters, len(texts) - 1) + 1):
        model = KMeans(n_clusters=cluster_count, random_state=RANDOM_STATE, n_init=5, max_iter=100)
        labels = model.fit_predict(X)
        if len(np.unique(labels)) < 2:
            continue
        try:
            score = silhouette_score(
                X,
                labels,
                metric="cosine",
                sample_size=sample_size,
                random_state=RANDOM_STATE,
            )
        except ValueError:
            continue
        rows.append({"cluster_count": cluster_count, "inertia": float(model.inertia_), "silhouette": float(score)})
    return pd.DataFrame(rows)


# Train the final model on all labeled examples.
def fit_final_pipeline(frame: pd.DataFrame, logistic_c: float = 2.0) -> dict[str, object]:
    vectorizer = build_vectorizer()
    X = vectorizer.fit_transform(frame["text"].tolist())
    y = frame["label"].to_numpy()
    model = _fit_logistic(X, y, C=logistic_c)
    return {"vectorizer": vectorizer, "classifier": model, "classes": model.classes_}


# Group similar spam examples to inspect common patterns.
def cluster_spam_messages(texts: list[str], cluster_count: int = 5) -> pd.DataFrame:
    if len(texts) < 2:
        return pd.DataFrame(columns=["cluster", "message_count", "top_terms"])

    vectorizer = TfidfVectorizer(
        preprocessor=normalize_text,
        lowercase=False,
        token_pattern=r"(?u)\b\w+\b",
        ngram_range=(1, 2),
        min_df=2,
        max_features=12000,
        sublinear_tf=True,
    )
    X = vectorizer.fit_transform(texts)
    if X.shape[1] == 0:
        return pd.DataFrame(columns=["cluster", "message_count", "top_terms"])

    cluster_count = min(cluster_count, len(texts))
    kmeans = KMeans(n_clusters=cluster_count, random_state=RANDOM_STATE, n_init=5, max_iter=100)
    clusters = kmeans.fit_predict(X)
    terms = vectorizer.get_feature_names_out()
    rows = []
    for cluster_id, center in enumerate(kmeans.cluster_centers_):
        top = center.argsort()[-8:][::-1]
        rows.append(
            {
                "cluster": int(cluster_id),
                "message_count": int((clusters == cluster_id).sum()),
                "top_terms": ", ".join(terms[index] for index in top if center[index] > 0),
            }
        )
    return pd.DataFrame(rows).sort_values("cluster").reset_index(drop=True)


# Show which words moved the score up or down.
def explain_message(pipeline: dict[str, object], text: str, limit: int = 5) -> dict[str, list[tuple[str, float]]]:
    vectorizer = pipeline["vectorizer"]
    classifier = pipeline["classifier"]
    X = vectorizer.transform([text])
    names = vectorizer.get_feature_names_out()
    classes = list(classifier.classes_)
    positive_index = classes.index("spam")
    coefficients = classifier.coef_[positive_index]
    active = X.tocoo()
    accumulated: dict[str, float] = defaultdict(float)

    for column, value in zip(active.col, active.data):
        name = names[column]
        if not name.startswith("word__"):
            continue
        term = name[len("word__"):].replace("_", " ").strip()
        if term:
            accumulated[term] += float(value * coefficients[column])

    ranked = sorted(accumulated.items(), key=lambda item: item[1], reverse=True)
    return {
        "spam": [(term, score) for term, score in ranked if score > 0][:limit],
        "ham": [(term, score) for term, score in reversed(ranked) if score < 0][:limit],
    }
