"""Facts pack for the WATER OS assistant. Every number the assistant may state lives here.
Numbers come from (a) the pipeline output tables in ../results (forecast_metrics.csv, allocation_summary_*.csv),
and (b) curated results of the model comparison / stress tests, documented in FACTS_CURATED below.
Nothing is computed or invented by the LLM."""
import csv, pathlib

RESULTS = pathlib.Path(__file__).resolve().parents[1] / "results"
CROP_AR = {"wheat": "القمح", "rice": "الأرز"}

# (id, crop, kind, text). Curated from the project's model comparison, uncertainty and stress-test reports.
FACTS_CURATED = [
    ("scope.project", None, "scope", "مشروع WATER OS بيوزع مياه الري بين الحقول والمناطق في كفر الشيخ وقت الشح، ويقارن القرارات من ناحية المحصول والعدالة والكفاءة. القمح والأرز اتعاملوا كحالتين منفصلتين. توقع الاحتياج اليومي (ETc) مدخل للقرار مش هو الهدف."),
    ("model.choice", None, "model", "نموذج التوقع المختار هو SVR (Support Vector Regression) بعد مقارنة LightGBM وRandom Forest وRidge وLinear وPolynomial وXGBoost وMLP وLSTM وEnsemble. مفيش نموذج غلب SVR."),
    ("model.wheat.next_day", "wheat", "model", "القمح، توقع اليوم التالي: متوسط الخطأ المطلق (MAE) لـ SVR = 0.305 مم/يوم مقابل 0.314 لـ LightGBM (أحسن بنسبة 3.0%)، وSVR كسب في 7 مواسم من 9."),
    ("model.rice.next_day", "rice", "model", "الأرز، توقع اليوم التالي: MAE لـ SVR = 0.396 مم/يوم مقابل 0.422 لـ LightGBM (أحسن بنسبة 6.2%)، وSVR كسب في 9 مواسم من 9."),
    ("model.relative_error", None, "model", "الخطأ النسبي لـ SVR: القمح 12.3% والأرز 5.1%. ما بنقولش نسبة دقة، بنعرض MAE والخطأ النسبي."),
    ("model.baseline", None, "model", "التحسن مقابل قاعدة الثبات (بكرة = النهاردة) حوالي 13 إلى 14%، وبيصغر لحوالي 4% في القمح وتعادل تقريبا في الأرز لما نقارن بنموذج موسمي قوي."),
    ("model.others", None, "model", "النماذج التانية: الـ Ensemble (SVR وLightGBM وRidge) قريب من SVR بأقل من 1%. XGBoost أسوأ بحوالي 4 إلى 7%. الـ MLP أسوأ. الـ LSTM أسوأ بحوالي 6 إلى 8% في اليوم التالي وبحوالي 21 إلى 27% في مجاميع 7 أيام."),
    ("model.horizon", None, "model", "التوقع من يومين لسبعة أيام: مفيش أفضلية واضحة للتعلم الآلي على متوسط الموسم."),
    ("model.uncertainty", None, "model", "نطاقات عدم اليقين لـ SVR اتجربت على 8 مواسم: التغطية في المتوسط قريبة من المستهدف (حوالي 80% و90%)، وموسم سيء ممكن ينزل لـ 71%، ونطاق 90% أثبت (من 82 لـ 95%). العرض حوالي ±0.5 مم/يوم."),
    ("alloc.method_compare", None, "alloc", "مقارنة طرق التوزيع: في الإعداد الأساسي التوزيع المتساوي وبالمساحة وبالاحتياج والبرمجة الخطية (LP) طلعوا متطابقين، والقاعدة البسيطة أسوأ بحتى 17 نقطة. في اختبار الضغط (72 حالة لكل طريقة، تقسيم التربة، إمداد ثابت، خفض 40% لمدة 20 يوم، تناوب توصيل 7 و10 أيام) التوزيع بالمساحة وبالاحتياج وLP في حدود نقطة واحدة. LP ما كسبش، والتوزيع المتساوي والقاعدة البسيطة خسروا بوضوح."),
    ("alloc.takeaway", None, "alloc", "الخلاصة: التوزيع بالاحتياج كفاية وأبسط من LP في الظروف دي."),
    ("alloc.forecast_value", None, "alloc", "قيمة التوقع في قرار التوزيع: اختبار القمح (من غير خزان) ما أظهرش فرق كبير بين التوقع المثالي ومتوسط الموسم. تصميم الاختبار نفسه (من غير خزان، الإمداد مبني على الاحتياج المحسوب، مناطق متشابهة) مش بيقيس قيمة التوقع، فده مش دليل إن التوقع ملهوش لازمة."),
    ("limit.data", None, "limit", "حدود: مفيش بيانات ري أو محصول حقيقية. الهدف ETc محسوب بمعادلة (FAO-56 Penman-Monteith ET0 × Kc) من طقس NASA POWER، مش قياس فعلي. مساحات الحقول مُحاكاة (حوالي 3.5 مرة المساحة المسجلة في CAPMAS)، وقيم المناطق والتربة تقديرات سيناريو."),
    ("limit.design", None, "limit", "حدود: لا يوجد خزان مياه في النموذج (المياه اللي مش بتتسلم النهاردة بتضيع). تجارب النماذج متعددة على نفس مواسم الاختبار، فالتحسن ممكن يكون متفائل. النتائج استكشافية."),
    ("limit.scope", None, "limit", "البيانات كافية لمقارنة النماذج، لكن مش كافية لإثبات قيمة القرار الفعلية على أرض الواقع."),
]


def _f(x):
    return float(x)


def load_facts():
    facts = []
    def add(fid, crop, kind, text):
        facts.append({"id": fid, "crop": crop, "kind": kind, "text": text})
    for fid, crop, kind, text in FACTS_CURATED:
        add(fid, crop, kind, text)
    with open(RESULTS / "forecast_metrics.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            crop = r["Crop"]; m = r["Model"]
            mname = "الثبات (بكرة = النهاردة)" if m == "Persistence" else "SVR"
            add(f"e2e.{crop}.{m}", crop, "forecast",
                f"{CROP_AR[crop]}، آخر أسابيع الاختبار في تشغيل المشروع الكامل: MAE لـ {mname} = {_f(r['MAE (mm/day)']):.2f} مم/يوم، وRMSE = {_f(r['RMSE (mm/day)']):.2f}.")
    add("e2e.note", None, "forecast", "في آخر أسابيع الاختبار في تشغيل المشروع الكامل، قاعدة الثبات غلبت SVR في القمح والأرز، رغم إن SVR تفوق عبر مواسم كتير.")
    pol = {"Fixed priority order (no optimizer)": "ترتيب أولوية ثابت (من غير optimizer)",
           "LP + 7-day average forecast": "LP مع متوسط 7 أيام",
           "LP + ML forecast (SVR)": "LP مع توقع SVR"}
    for crop in ("wheat", "rice"):
        with open(RESULTS / f"allocation_summary_{crop}.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                p = r["Policy"]
                add(f"e2e.alloc.{crop}.{p}", crop, "alloc",
                    f"{CROP_AR[crop]}، سياسة {pol[p]} (خفض إمداد 40% من اليوم 61): نسبة تلبية الاحتياج الموسمي {r['Seasonal demand satisfied']}، أضعف منطقة {r['Weakest zone']}، أقوى منطقة {r['Strongest zone']}، المحصول النسبي التقديري {r['Estimated relative yield']}.")
    add("e2e.alloc.note", None, "alloc", "الـ LP بيحمي أضعف منطقة الأول (العدالة) وبعدها يزود الإنتاج الكلي. في الأرز أضعف منطقة بتروح من 36.7% مع الأولوية الثابتة إلى 65.4% مع LP. الأرقام دي على مساحات مُحاكاة.")
    return facts


def facts_for(question, facts):
    q = question.lower()
    wheat = any(w in q for w in ["قمح", "wheat"])
    rice = any(w in q for w in ["ارز", "أرز", "رز", "rice"])
    crops = [c for c, on in (("wheat", wheat), ("rice", rice)) if on] or ["wheat", "rice"]
    return [f for f in facts if f["crop"] is None or f["crop"] in crops]
