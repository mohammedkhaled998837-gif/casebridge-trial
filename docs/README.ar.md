# Casebridge — النسخة العربية

Casebridge أداة إدارة من سطر الأوامر لعيادة مساعدة قانونية: طلبات وفرز،
ملفات ومواعيد نهائية، مقابلات وجلسات، متطوعون وتمويل وحوكمة وتشغيل
المباني والمعدات، والسجلات اللي العيادة تحتاجها كل يوم — مع استيراد
وتصدير CSV وJSON، وسجل منظم، وتقارير صحة ومقاييس، وسجل تدقيق.
النسخة الإنجليزية الكاملة في `README.md` في جذر المشروع، وكتالوج
المجالات الكامل في `docs/domains.md`.

**تشغيل وتنظيم فقط.** Casebridge يسجل وينسق شغل العيادة. لا يقدم مشورة
قانونية، ولا يقيم جدارة أي قضية، ولا يقرر استحقاق أي شخص للتمثيل.
نطاقات الفرز وقوائم المستندات تنبيهات إدارية لازم العيادة تظبطها على
معاييرها المنشورة والتزاماتها المهنية.

## التثبيت

```bash
python -m pip install .
casebridge --version
```

يحتاج بايثون 3.10 أو أحدث، واعتمادية تشغيل واحدة (`structlog`) للسجل
المنظم بصيغة JSON، والتخزين SQLite.

## يوم عمل كامل خطوة بخطوة

هذا مثال ليوم تشغيل عادي في عيادة مساعدة قانونية، من أول اليوم لآخره،
باستخدام الملفات الجاهزة في `examples/workday/`. الملفات فيها أخطاء طبيعية
زي اللي بتحصل في جداول الشغل اليومية: صف مكرر، وخلية ناقصة، وتاريخ مكتوب
بصيغة مختلفة. الهدف إنك تشوف البرنامج بيبلّغ عن كل خطأ برقم السطر، ويدخّل
الصفوف السليمة مرة واحدة بس، من غير ما يعمل نسخ مكررة.

Casebridge أداة تنظيم وتسجيل لشغل العيادة فقط؛ لا يقدم مشورة قانونية ولا
يقرر استحقاق أي شخص للتمثيل.

### ١. بداية اليوم: تجهيز قاعدة البيانات والفريق

شغّل كل الأوامر دي من مجلد المشروع نفسه (اللي فيه `examples/`)، وانسخ
ملف الاختيارات الأول: `cp examples/workday/clinic-choices.json .`

```bash
casebridge --db clinic.db --actor "Ana Ruiz" init
casebridge --db clinic.db --actor "Ana Ruiz" csv-import staff examples/workday/staff.csv
```

النتيجة المتوقعة: إنشاء قاعدة البيانات، ثم `imported=2` لعضوي الفريق.
سعة كل عضو مكتوبة في الملف نفسه (Ana ‏20 وOmar ‏15) لأنها اختيار العيادة؛
البرنامج لا يخترع سعة افتراضية، والخلية الفارغة تُرفض باسمها.

قبل الفرز، انسخ `examples/workday/clinic-choices.json` باسم
`clinic-choices.json` وعدّل كل رقم فيه ليطابق سياسة عيادتك المنشورة:
حد الدخل الأساسي، وزيادة كل فرد، ونسبة الحد الفاصل، والسعة، وحدود
الإيصالات واعتماد المشرف والخلية الصغيرة ونافذة الانتباه. أرقام المثال
أرقام عيادة تجريبية للتجربة فقط، ليست قاعدة لأي بلد ولا يملأ البرنامج
أي رقم ناقص.

### ٢. إدخال الأشخاص من ملف فيه تكرار وخلية ناقصة

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import persons examples/workday/persons.csv
```

النتيجة المتوقعة: `imported=2` و`failed=2` وكود خروج `1`. كود الخروج هنا
معناه «جزء دخل وجزء اترفض»، مش إن اليوم كله فشل:

- صف Sam Lee المكرر يترفض برسالة `duplicate row` بدل إنشاء شخص ثانٍ.
- صف Mona Ali يترفض لأن خلية `household_size` فارغة، والرسالة تسمي الخلية
  الناقصة بالاسم.

لو الملف جاي من إكسيل ويندوز عربي واترفض لأنه مش UTF-8، أعد الاستيراد
باختيار الترميز بنفسك: أضف `--encoding windows-1256` لآخر الأمر. البرنامج
لا يخمّن الترميز ولا يمسح حروفًا عربية في صمت. ولو استوردت نفس الملف
بالضبط مرة تانية، يترفض برقم الملف `file_id` بدل تكرار الناس، ولو كل
الصفوف غلط يقول صراحة إن الملف لم يُطبَّق.

انسخ الملف باسم `persons-fixed.csv`، واملأ عدد أفراد أسرة Mona Ali من
بياناتها الحقيقية عندك (في المثال الجاهز القيمة `2`)، ثم أعد الاستيراد:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import persons persons-fixed.csv
```

النتيجة المتوقعة: `imported=1` و`failed=3`. الشخص الجديد فقط هو Mona Ali؛
الأشخاص المسجلون أصلًا يظهرون كتكرار ولا يُنشأ لهم سجل ثانٍ، حتى لو لم
يكن عندهم وسيلة اتصال مسجلة.

### ٣. طلبات اليوم: تاريخ بصيغة مختلفة وصف مكرر

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import intakes examples/workday/intakes.csv
```

النتيجة المتوقعة: `imported=1` و`failed=2` وكود خروج `1`:

- تاريخ `05/01/2026` يترفض لأن ترتيب اليوم والشهر في الصيغة دي يختلف من
  بلد لبلد، والبرنامج لا يخمّن. الرسالة تعرض الصيغة المطلوبة بمثال:
  `2026-01-05`.
- طلب المنافع المكرر يدخل مرة واحدة، والصف الثاني يظهر كتكرار.

بعد ما تتأكد بنفسك من التاريخ المقصود، انسخ الملف باسم
`intakes-fixed.csv` واكتب التاريخ بصيغة `YYYY-MM-DD` (في المثال:
`2026-01-05`)، ثم أعد الاستيراد:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import intakes intakes-fixed.csv
casebridge --db clinic.db intake-list
```

النتيجة المتوقعة: `imported=1` و`failed=2`؛ الطلب الجديد فقط هو طلب
السكن، وقائمة الطلبات فيها طلبان لا أكثر.

### ٤. الفرز وقبول طلب وفتح ملف

```bash
casebridge --db clinic.db --actor "Ana Ruiz" intake-screen 2 --screener-id 1 --choices-file clinic-choices.json
casebridge --db clinic.db --actor "Ana Ruiz" intake-accept 2 --title "Lee housing matter" --opened-on 2026-01-06 --lead-staff-id 1
```

الفلوس في الشاشة والأوامر والاستيراد: الرقم العادي وحدات كاملة،
`75` يعني `75.00` ويتخزن 7500 وحدة صغرى في عملة بخانتين. المضاعف من
وحدة عملتك الصغرى ISO 4217: مع `--currency JPY` الرقم `75` يتخزن 75
(الين بلا وحدة صغرى)، ومع `--currency KWD` الرقم `75.500` يتخزن 75500
فلس. نفس `--currency` يحكم `csv-import` و`csv-export` فيرجع التصدير
يستورد بالظبط. في الشاشة العملة من `clinic_currency` في ملف الاختيارات.

حساب يدوي قبل التشغيل: أسرة Sam Lee عددها 3، وحد المثال
180000 + 65000 × (3 − 1) = 310000، ودخله 210000، فالنطاق المتوقع
`within` و`limit_cents=310000`.

النتيجة المتوقعة: الفرز يعرض نطاق الدخل وحالة تعارض المصالح، والقبول يفتح
ملفًا مفتوحًا `status=open` مع قائمة مستندات مطلوبة لهذا النوع من الطلبات.
الفرز خطوة إدارية تنظمها العيادة بمعاييرها المنشورة؛ ليس قرارًا قانونيًا.

### ٥. شغل الملف: موعد نهائي ومستند وموعد مقابلة

```bash
casebridge --db clinic.db --actor "Ana Ruiz" deadline-add --matter-id 1 --title "Reply to eviction notice" --kind filing --due-on 2026-01-20 --owner-id 1
casebridge --db clinic.db --actor "Ana Ruiz" document-receive 1 --received-on 2026-01-06
casebridge --db clinic.db --actor "Ana Ruiz" document-verify 1 --verified-by 1
casebridge --db clinic.db --actor "Ana Ruiz" appointment-book --person-id 1 --staff-id 1 --matter-id 1 --starts-at 2026-01-07T10:00:00+02:00 --ends-at 2026-01-07T11:00:00+02:00 --purpose "Housing advice session" --max-appointment-hours 4
```

نفس الملف يحتاج رسوم تقديم للمحكمة تُدفع اليوم. الرقم الصريح `75` يعني
75.00 وحدة كاملة ويُخزن 7500 وحدة صغرى؛ عضو الفريق الثاني يعتمده
(أبدًا ليس الطالب نفسه) ثم يُدفع:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" disbursement-request --matter-id 1 --description "Court filing fee" --amount-cents 75 --requested-by-staff-id 1 --category court_fee --incurred-on 2026-01-06
casebridge --db clinic.db --actor "Omar Adel" disbursement-decide 1 --decision approved --decided-by-staff-id 2 --on 2026-01-06 --choices-file clinic-choices.json
casebridge --db clinic.db --actor "Ana Ruiz" disbursement-pay 1 --on 2026-01-06
casebridge --db clinic.db --actor "Ana Ruiz" report-disbursements --as-of 2026-01-06
```

النتيجة المتوقعة: `amount_cents=7500` ثم `status=paid`، والتقرير يعرض
`disbursements=1` و`committed_cents=7500` و`paid_cents=7500`
و`outstanding_cents=7500` (دُفع ولم يُسترد منه شيء بعد).

وقت المقابلة لازم يشمل فرق توقيت العيادة عن UTC. المثال يستخدم `+02:00`؛
استخدم فرق توقيت عيادتك أنت. لو نسيته، رسالة الخطأ تعرض مثالًا كاملًا
للصيغة بدل رفض غامض.

### ٦. آخر اليوم: تقارير وتصدير ونسخة احتياطية واستعادة

```bash
casebridge --db clinic.db report-summary --today 2026-01-06
casebridge --db clinic.db --country "United Kingdom" report-attention --as-of 2026-01-06 --choices-file clinic-choices.json
casebridge --db clinic.db --actor "Ana Ruiz" csv-export persons persons-out.csv
casebridge --db clinic.db --actor "Ana Ruiz" export backup.json
casebridge --db restored.db --actor "Ana Ruiz" init
casebridge --db restored.db --actor "Ana Ruiz" import backup.json
casebridge --db restored.db matter-list
casebridge --db clinic.db --country "United Kingdom" health
```

النتيجة المتوقعة: ملخص اليوم يعرض الملف المفتوح، وتقرير الانتباه يعرض ما
يحتاج متابعة، وتصدير الأشخاص فيه `rows=3` من غير تكرار، والنسخة
الاحتياطية تُستعاد في قاعدة جديدة ويظهر فيها نفس الملف، وفحص الصحة
`status=ok`. المخرجات النصية تعرض الأعداد غير الصفرية فقط حتى لا تضيع
الأرقام المهمة وسط مئات الأصفار؛ أضف `--json` قبل الأمر لو احتجت كل
الأعداد بما فيها الأصفار.

### مجاميع اليوم محسوبة يدويًا ومقارنة بالبرنامج

قبل التشغيل احسب بنفسك: فريق 2، أشخاص 3 (Sam وYoussef ثم Mona بعد
الإصلاح)، طلبات 2، طرف مقابل 1، ملفات 1، مواعيد نهائية 1، مقابلات 1،
مستندات 4 (واحد تم التحقق منه و3 ما زالت مطلوبة)، مصروفات 1. مجموع
الكيانات = 2+3+2+1+1+1+1+4+1 = 16. النسخة الاحتياطية تحمل أيضًا علامة
`applied_import_files` واحدة لكل ملف استُورد في اليوم (الفريق، الأشخاص،
الأشخاص بعد الإصلاح، الطلبات، الطلبات بعد الإصلاح = 5)، فمجموع النسخة
= 16 + 5 = 21. قارنها بأعداد `export` وبمخرجات `import`
(`total_rows=21` تظهر في الاستيراد) وبـ`report-summary` و`health`؛ أي اختلاف يعني وقف
اليوم والتحقيق، لا قبول الرقم كما هو.

### صيغ الملفات والتواريخ ومصادرها

- ملفات CSV تتبع صيغة RFC 4180 الشائعة لملفات القيم المفصولة بفواصل:
  https://ftp.nic.ad.jp/rfc/inline-errata/rfc4180.html
- التواريخ والأوقات تتبع ISO 8601: التاريخ `YYYY-MM-DD`، والوقت مع فرق
  التوقيت مثل `2026-01-07T10:00:00+02:00`:
  https://help.iso.org/en/articles/376284-iso-8601-international-standard-for-date-and-time-format
- لا توجد قاعدة بلد أو سعر أو مهلة قانونية مخترعة في هذا المثال؛ أي قاعدة
  خاصة ببلد أو جهة لازم تيجي من مصدرها الرسمي وتتظبط كإعداد مسمى عند
  العيادة، أو يختارها المستخدم بنفسه.

### الشاشة المحلية

نفس يوم العيادة من المتصفح على جهازك فقط:

```bash
casebridge --db clinic.db screen --choices-file clinic-choices.json
```

افتح `http://127.0.0.1:8765` — إعداد الفريق، استيراد بمعاينة قبل
التطبيق، فرز وقبول، مواعيد ومستندات ومقابلات، دفع، ونسخة احتياطية
واستعادة. الشاشة تستخدم نفس كود الأوامر، وترفض أي إرسال من مصدر
خارجي، وكل نموذج فيه رمز حماية.

## صيغ الملفات ومصادرها

- ملفات CSV تتبع [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180).
- استيراد وتصدير JSON والسجل المنظم يتبعان
  [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259).
- الطوابع الزمنية بفرق التوقيت تتبع
  [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339)، والتواريخ ISO 8601.
- وسوم اللغة مثل `ar-EG` تتبع BCP 47 —
  [RFC 5646](https://www.rfc-editor.org/rfc/rfc5646).
- الملفات النصية UTF-8 ([RFC 3629](https://www.rfc-editor.org/rfc/rfc3629))
  ما لم يختر المستخدم ترميزًا آخر صراحة مثل windows-1256 لملف إكسيل
  عربي؛ البرنامج لا يخمّن الترميز أبدًا.

## الترخيص

Casebridge مرخص MIT؛ شوف `LICENSE` وقسم التأليف في `README.md`.
