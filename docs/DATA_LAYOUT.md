# دليل ملفات البيانات

تحتوي نسخة التسليم على البيانات في `Source Code/data/raw/`، كما توجد نسخة مرتبة حسب المجال في `Dataset/`. مستودع GitHub يحتوي على الكود والنماذج والنتائج، ولا يضم البيانات الخام. تشغيل الواجهة لا يحتاج تنزيل البيانات؛ إعادة التدريب تحتاج الملفات الموضحة أدناه.

## المسارات التي يستخدمها البرنامج

المسارات التالية نسبية لمجلد الشيفرة: `Source Code` في نسخة التسليم أو جذر المستودع عند إعادة التدريب من GitHub.

```text
data/raw/
├── email/
│   ├── bilingual/
│   │   ├── legit-bilingual.csv
│   │   └── phishing-bilingual.csv
│   └── external_test/
│       └── Phishing_validation_emails.csv
├── jobs/
│   └── job_postings_train.csv
└── sms/
    ├── arabic/
    │   └── Arabic_Spam.csv
    ├── external_test/
    │   └── final_dataset_output.csv
    └── multilingual/
        └── data-augmented.csv
```

ملفا `Phishing_validation_emails.csv` و`final_dataset_output.csv` اختياريان. عند غيابهما يستمر التدريب والاختبار الداخلي، لكن لا تُنتج نتائج المجموعة الخارجية المقابلة. ملف `job_postings_test.csv` غير مطلوب لأن نسخة الاختبار لا تحتوي على التصنيفات اللازمة للتقييم.

## البيانات والأعداد الحالية

| المجال | الملف أو الملفات | قبل التنظيف | بعد التنظيف | ملاحظات |
|---|---|---:|---:|---|
| SMS | `Arabic_Spam.csv` و`data-augmented.csv` | 5,983 | 5,291 | 463 من مجموعة عربية و4,828 نصًا عربيًا مترجمًا آليًا من مجموعة متعددة اللغات. |
| البريد | `legit-bilingual.csv` و`phishing-bilingual.csv` | 600 | 596 | 296 سليمًا و300 تصيد بعد التنظيف. النسخ اللغوية المرتبطة تبقى في جانب واحد من التقسيم. |
| الوظائف | `job_postings_train.csv` | 12,000 | 11,970 | 11,381 إعلانًا سليمًا و589 احتياليًا بعد التنظيف؛ تُدمج الحقول النصية قبل التدريب. |

تُحذف النصوص الفارغة والتكرارات والتسميات المتعارضة. أُجري التقسيم بالمجموعات للنسخ المرتبطة من البريد. SMS والوظائف تُقسمان عشوائيًا مع الحفاظ على نسب الفئات، إذ لا توجد مجموعات مشتركة بين سجلاتهما.

## مجموعات التقييم الخارجية

- `sms/external_test/final_dataset_output.csv`: 55 رسالة عربية مصنفة كلها احتيالية. يُعرض Recall فقط، ولا يمكن حساب مقاييس تتطلب أمثلة سليمة.
- `email/external_test/Phishing_validation_emails.csv`: 2,000 رسالة إنجليزية، 1,000 سليمة و1,000 تصيد. لا تدخل هذه البيانات في التدريب.
- لا تتوفر في هذا المشروع مجموعة خارجية معنونة لإعلانات الوظائف.

## أمثلة راجعها المستخدم

يحفظ البرنامج المراجعات محليًا في `data/reviewed_examples.csv` بعد استخدام أزرار التصحيح في الواجهة. الملف اختياري، وأعمدته هي `text`, `label`, `source`, `profile`؛ تكون `profile` واحدة من `sms` أو `email` أو `jobs`. إذا لم يوجد العمود، يفترض البرنامج أن الأمثلة تخص SMS. التسميات المقبولة هي `ham` و`spam`.

تدخل المراجعات في تدريب النموذج المحفوظ للاستخدام. إذا طابق نص مراجَع نصًا في البيانات بعد التطبيع، تحل التسمية التي راجعها المستخدم محل التسمية الأصلية. وتُزال النصوص المتطابقة مع بيانات التدريب النهائي من مجموعة التقييم الخارجي. لا يُرفع ملف المراجعات إلى GitHub.

## مصادر التنزيل

نزّل البيانات من صفحاتها الأصلية، ثم فك ضغط الملفات عند الحاجة وانقل ملفات CSV إلى المسارات أعلاه:

- [Arabic SMS Spam Data](https://github.com/KhalidAlsantali/Arabic-SMS-Spam-Data)
- [Multilingual SMS Spam Collection](https://huggingface.co/datasets/dbarbedillo/SMS_Spam_Multilingual_Collection_Dataset/tree/main)
- [English/Arabic phishing email corpus](https://www.kaggle.com/datasets/saidasalloum/englisharabic-phishing-email-corpus)
- [Phishing validation emails](https://zenodo.org/records/13474746)
- [Fake job posting dataset](https://www.kaggle.com/competitions/fake-job-posting/data)

معظم رسائل SMS العربية في التدريب مترجمة آليًا، وبيانات الوظائف والبريد باللغة الإنجليزية. لذلك لا تمثل النتائج سوق الرسائل أو الوظائف في مصر.
