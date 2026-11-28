# Text Safety and Job Posting Classifier

## Abstract

This project builds a local desktop application that classifies SMS messages, emails, and job advertisements as legitimate or suspicious. It uses Logistic Regression with word and character TF-IDF features, compares K-Nearest Neighbors (KNN) on SMS and email, and uses K-Means to explore groups of suspicious texts. Additional experiments compare feature representations, select model settings on a validation split, evaluate SMS transfer between two data sources, and examine classification errors.

On internal held-out data, Logistic Regression achieved F1 scores of 93.6% for SMS, 96.8% for email, and 82.8% for job postings. A source-level SMS holdout produced a lower F1 of 58.2% and Recall of 43.9% when training on machine-translated messages and testing on a separate Arabic corpus. The results demonstrate a complete academic text-classification workflow and show that performance depends on the source and writing style of the data.

## 1. Problem and objectives

Suspicious messages and fraudulent job advertisements can be difficult to distinguish from legitimate text. This project investigates whether text patterns can support this distinction and provides a desktop interface for reviewing model predictions.

The objectives are to:

1. Prepare labeled SMS, email, and job-posting text for machine learning.
2. Compare word-based and character-based TF-IDF representations.
3. Train Logistic Regression models and compare SMS and email results with KNN.
4. Use K-Means to explore common patterns among suspicious examples.
5. Evaluate performance on held-out data, a separate SMS source, and external challenge sets.
6. Display predictions, model scores, and influential text features in a local application.

The application analyzes only text entered by the user. It does not verify sender identity or inspect email headers, links, or attachments.

## 2. Data

### 2.1 Training data

| Domain | Records before cleaning | Records after cleaning | Clean class distribution | Notes |
|---|---:|---:|---|---|
| SMS | 5,983 | 5,291 | 4,535 Ham; 756 Spam | Includes 463 examples from an Arabic SMS corpus and 4,828 Arabic rows machine-translated from a multilingual collection. |
| Email | 600 | 596 | 296 Ham; 300 Spam | Bilingual email examples are grouped so translations of the same message stay in the same split. |
| Job postings | 12,000 | 11,970 | 11,381 legitimate; 589 fraudulent | English-language job ads; text fields are combined into one record. |

Records with empty text, normalized duplicates, and conflicting labels are removed before evaluation. A fixed random seed of 42 is used.

### 2.2 Separate evaluation data

- SMS source holdout: train on 4,828 machine-translated Arabic SMS examples and evaluate on 463 examples from a separate Arabic SMS corpus. The source is separate from the training partition, but it is small and is not a representative sample of current Egyptian messages.
- SMS challenge set: 55 Arabic scam reports, all labeled Spam. This set supports a Recall measurement only.
- Email external set: 2,000 English emails, including 1,000 legitimate and 1,000 phishing examples.
- The job-posting dataset has no labeled external test set in this project.

### 2.3 Data splits

The internal evaluation uses a 75%/25% split. Related bilingual email versions and SMS records sharing a group identifier remain together. Model settings are selected using a validation split within the training portion. The held-out test portion is used for final internal metrics and is not used to select settings.

## 3. Methodology

### 3.1 Text preparation and features

Text normalization converts text to lowercase, standardizes Arabic letter forms and digits, removes diacritics, and replaces URLs and email addresses with markers. TF-IDF converts text into numeric features:

- Word features: word unigrams and bigrams.
- Character features: character sequences of length 3 to 5, which can capture spelling variations.
- Combined features: word and character features used together.

A feature comparison was run for SMS and email using the same training and test split and Logistic Regression with C=2.0. This isolates the effect of the feature representation.

### 3.2 Classification

Logistic Regression is the main classifier and uses balanced class weights. For SMS and email, C was selected from 0.5, 2, and 4 using validation F1. KNN uses cosine distance and distance-weighted voting; the number of neighbors was selected from 3, 5, and 7 using validation F1. The job-posting model uses Logistic Regression with C=2.0 and is reported as an additional classification task.

### 3.3 Clustering

K-Means is applied to Spam examples in the training portion to explore recurring text patterns. Candidate cluster counts from 2 to 5 are compared using inertia and the silhouette score. The cluster count with the highest silhouette score is selected, and frequent terms are reported for interpretation. Clustering is exploratory and does not make the final Spam/Ham prediction.

### 3.4 Evaluation measures

Spam is the positive class. Accuracy reports the proportion of correct predictions; Precision measures how often a Spam prediction is correct; Recall measures how many Spam examples are detected; F1 combines Precision and Recall; ROC AUC measures ranking across thresholds. A confusion matrix records correct and incorrect predictions by class. R-squared is not appropriate because the target is categorical.

### 3.5 Project scope

The implementation reaches an intermediate machine-learning scope because it combines several connected methods in one working text-classification project. Each content domain has its own binary classifier; SMS, email, and job postings are not mixed into one training set.

The implemented work includes:

- Text normalization, duplicate removal, and removal of conflicting duplicate labels.
- Word-level and character-level TF-IDF feature extraction, with a controlled comparison of word, character, and combined features for SMS and email.
- Supervised classification with Logistic Regression and K-Nearest Neighbors, including validation-based selection of Logistic Regression C and KNN neighbor count for SMS and email. Job postings use the Logistic Regression baseline.
- Unsupervised K-Means grouping, with candidate cluster counts compared using inertia and silhouette score.
- Separate internal test evaluation, an Arabic SMS source holdout, external SMS and email checks, confusion matrices, ROC curves, and review of misclassified examples.
- A desktop interface that loads the saved models, accepts a new text sample, and displays its predicted class and model scores.

For a five-member team, the work divides into data preparation, feature experiments, supervised modelling, clustering and transfer evaluation, and metrics/interface integration. The feature and tuning experiments are broader for SMS and email; the job-posting profile remains an additional baseline comparison. The Arabic source-holdout results are reported separately because they show that performance drops when the message source changes.
## 4. Internal held-out results

| Domain | Model | Test records | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---|---:|---:|---:|---:|---:|---:|
| SMS | Logistic Regression (C=2) | 1,323 | 98.2% | 94.6% | 92.6% | 93.6% | 0.986 |
| SMS | KNN (k=3) | 1,323 | 96.7% | 94.5% | 82.0% | 87.8% | 0.956 |
| Email | Logistic Regression (C=0.5) | 150 | 96.7% | 93.8% | 100.0% | 96.8% | 0.993 |
| Email | KNN (k=3) | 150 | 92.0% | 88.1% | 97.4% | 92.5% | 0.955 |
| Job postings | Logistic Regression (C=2) | 2,993 | 98.3% | 82.0% | 83.7% | 82.8% | 0.976 |

### 4.1 Feature comparison

| Domain | Representation | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---|---:|---:|---:|---:|---:|
| SMS | Word TF-IDF | 97.6% | 92.0% | 91.0% | 91.5% | 0.983 |
| SMS | Character TF-IDF | 98.1% | 95.1% | 91.5% | 93.3% | 0.985 |
| SMS | Word + character TF-IDF | 98.2% | 94.6% | 92.6% | 93.6% | 0.986 |
| Email | Word TF-IDF | 94.7% | 91.5% | 98.7% | 94.9% | 0.988 |
| Email | Character TF-IDF | 96.7% | 96.1% | 97.4% | 96.7% | 0.996 |
| Email | Word + character TF-IDF | 96.7% | 94.9% | 98.7% | 96.8% | 0.994 |

The combined representation gave the best SMS F1 in this comparison, while character features alone were close. For email, the combined representation achieved the highest F1 by a small margin. These comparisons apply to the current datasets and split only.
The feature results are also shown in the accompanying plots.

![SMS word and character feature comparison](../outputs/figures/sms_feature_comparison.png)

![Email word and character feature comparison](../outputs/figures/email_feature_comparison.png)

### 4.2 Confusion counts

| Evaluation | TN | FP | FN | TP |
|---|---:|---:|---:|---:|
| Internal SMS — Logistic Regression | 1,124 | 10 | 14 | 175 |
| Internal email — Logistic Regression | 69 | 5 | 0 | 76 |
| Internal job postings — Logistic Regression | 2,819 | 27 | 24 | 123 |
| SMS source holdout — Logistic Regression | 295 | 11 | 88 | 69 |

For job postings, 2,846 of 2,993 test ads are legitimate. A classifier that labels every ad legitimate would reach 95.1% Accuracy while detecting no fraudulent ads, so the 83.7% Recall and 82.8% F1 are more informative than Accuracy alone.

## 5. Source and external evaluation

| Evaluation set | Records | Results | Interpretation |
|---|---:|---|---|
| SMS source holdout: translated training to separate Arabic corpus | 463 | Accuracy 78.6%; Precision 86.3%; Recall 43.9%; F1 58.2%; ROC AUC 0.900 | The model missed 88 of 157 Spam messages. This indicates weak transfer between the two sources. |
| External Arabic SMS challenge | 55, all Spam | 31 detected; Recall 56.4% | No legitimate examples are included, so two-class metrics cannot be calculated. |
| External English email set | 2,000 | Accuracy 65.8%; Precision 59.4%; Recall 100%; F1 74.5%; ROC AUC 0.906 | All phishing examples were detected, but 684 of 1,000 legitimate emails were incorrectly flagged. |

The external email result demonstrates that high Recall alone does not guarantee useful predictions. The SMS source holdout shows that internal test scores do not guarantee transfer to a different source.
![SMS source-holdout confusion matrix](../outputs/figures/sms_source_holdout_confusion_matrix.png)

## 6. Clustering and error analysis

The selected K-Means cluster counts were 5 for SMS, 2 for email, and 5 for job postings. Their silhouette scores were 0.032, 0.071, and 0.092, respectively. These low scores indicate that the suspicious-text groups overlap substantially; cluster labels should be treated as exploratory patterns rather than distinct fraud types.

The saved error analysis contains false positives and false negatives from the internal tests and the SMS source holdout. Reviewing these examples helps identify cases where wording, source differences, or limited training examples affect predictions.
The cluster-selection charts show the candidate counts and their inertia and silhouette measurements.

![SMS K-Means cluster selection](../outputs/figures/sms_cluster_selection.png)

## 7. Desktop application

The Tkinter application supports SMS, email, and job-posting text. It displays the predicted class, model scores, and influential word features. Its results page includes internal metrics, feature comparisons, cluster selection summaries, and confusion matrices. After installation, the application and saved models work locally without an internet connection.

The displayed scores are model outputs, not calibrated real-world fraud probabilities. Text alone cannot authenticate a sender or prove that a message is safe.

## 8. Limitations

1. Most Arabic SMS training examples are machine-translated and are not native Egyptian SMS.
2. The separate Arabic SMS source is small, and source-level Recall is limited.
3. The external SMS challenge contains only Spam examples.
4. The bilingual email dataset is small, and the external email test has a high false-positive rate.
5. Job-posting data is English and does not represent current Egyptian job advertisements.
6. The application does not examine sender identity, URLs, attachments, or email headers.

The application is an academic prototype for text processing, supervised classification, unsupervised grouping, and evaluation. The available data do not support claims of reliable fraud prevention in the Egyptian market.

## 9. Reproducibility

The project uses Python 3.12, pandas, NumPy, scikit-learn, Matplotlib, joblib, and Tkinter. Dataset filenames and sources are listed in Dataset Layout. Installation and run instructions are in the project README.

From the Source Code folder:

    python -m src.run_experiment
    python -m src.gui_app

The experiment writes the selected models, metrics, feature comparisons, tuning details, cluster diagnostics, prediction examples, and error analysis under models/ and outputs/.

## References

- [Arabic SMS Spam Data](https://github.com/KhalidAlsantali/Arabic-SMS-Spam-Data)
- [Multilingual SMS Spam Collection](https://huggingface.co/datasets/dbarbedillo/SMS_Spam_Multilingual_Collection_Dataset/tree/main)
- [English/Arabic phishing email corpus](https://www.kaggle.com/datasets/saidasalloum/englisharabic-phishing-email-corpus)
- [Phishing validation emails](https://zenodo.org/records/13474746)
- [Fake job posting dataset](https://www.kaggle.com/competitions/fake-job-posting/data)
