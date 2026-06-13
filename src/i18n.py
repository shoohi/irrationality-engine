"""Internationalization (i18n): UI chrome strings in Hebrew + English, and a
right-to-left (RTL) helper for Streamlit.

Design:
- Experiment STIMULI live in config.EXPERIMENTS (so the wording sits next to the
  design). Everything else the user sees — buttons, headings, the consent and
  debrief copy, dashboard labels — lives here as STRINGS[lang][key].
- `t(key, lang, **fmt)` looks up a string and `.format(**fmt)` it, falling back
  to the default language if a key is missing in the requested one.
- Plain-language stats labels are included so the dashboard can stay
  stats-forward while still being readable to non-statisticians.
"""

import streamlit as st

from src import config


# ---------------------------------------------------------------------------
# RTL support
# ---------------------------------------------------------------------------
def apply_direction(lang):
    """Inject CSS so the page reads right-to-left when the language is RTL.

    Streamlit renders left-to-right by default. For Hebrew we flip the text
    direction of the main app container; Latin text and numbers inside still
    render correctly within an RTL block.
    """
    if lang in config.RTL_LANGS:
        st.markdown(
            """
            <style>
              .stApp, .stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2,
              .stApp h3, .stApp h4 { direction: rtl; text-align: right; }
              [data-testid="stMetricValue"], [data-testid="stMetricLabel"] {
                  direction: rtl; text-align: right; }
            </style>
            """,
            unsafe_allow_html=True,
        )


def language_selector(label_key="lang_label", default=None):
    """Render a language radio in the sidebar and return the chosen code.

    The choice is stored in st.session_state['lang'] so it persists across the
    reruns that every interaction triggers.
    """
    # Pre-seed the key BEFORE the widget exists (the supported way to set an
    # initial value). The widget then owns st.session_state['lang'] thereafter,
    # so we don't pass `index` too (that would double-specify the default).
    if "lang" not in st.session_state:
        st.session_state.lang = default or config.DEFAULT_LANG
    return st.sidebar.radio(
        t(label_key, st.session_state.lang),
        options=list(config.LANGUAGES.keys()),
        format_func=lambda c: config.LANGUAGES[c],
        key="lang",
    )


def t(key, lang=config.DEFAULT_LANG, **fmt):
    """Look up a UI string by key + language, formatting any {placeholders}."""
    table = STRINGS.get(lang, STRINGS[config.DEFAULT_LANG])
    text = table.get(key)
    if text is None:  # fall back to default language, then to the key itself
        text = STRINGS[config.DEFAULT_LANG].get(key, key)
    return text.format(**fmt) if fmt else text


# Human-readable condition names (used on chart axes, n labels, interpretations).
COND_NAMES = {
    "he": {
        "low_anchor": "עוגן נמוך", "high_anchor": "עוגן גבוה",
        "gain_frame": "מסגור רווח", "loss_frame": "מסגור הפסד",
        "no_decoy": "ללא פיתיון", "with_decoy": "עם פיתיון",
    },
    "en": {
        "low_anchor": "low anchor", "high_anchor": "high anchor",
        "gain_frame": "gain frame", "loss_frame": "loss frame",
        "no_decoy": "no decoy", "with_decoy": "with decoy",
    },
}


def cond_name(condition, lang=config.DEFAULT_LANG):
    """Localized display name for a condition code (falls back to the code)."""
    return COND_NAMES.get(lang, COND_NAMES[config.DEFAULT_LANG]).get(condition, condition)


# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------
STRINGS = {
    "he": {
        # --- chrome ---
        "lang_label": "שפה",
        "app_title": "🧠 מנוע האי-רציונליות",
        "app_subtitle": "מחקר קצר על האופן שבו אנו שופטים ובוחרים",
        # --- consent ---
        "consent_body": (
            "אתם מוזמנים להשתתף במחקר קצר (כשתי דקות). תתבקשו לענות על כמה שאלות "
            "הכוללות הערכות ובחירות.\n\n"
            "**הפרטיות שלכם**\n"
            "- איננו אוספים שום מידע אישי — לא שם, לא דוא\"ל ולא כל פרט מזהה. "
            "אתם מתועדים אך ורק כמזהה אקראי ואנונימי.\n"
            "- ההשתתפות **התנדבותית**: ניתן להפסיק בכל רגע על ידי סגירת הלשונית, "
            "ונתונים חלקיים אינם נכללים בתוצאות המדווחות.\n\n"
            "**על המחקר**\n"
            "- זהו **פרויקט גמר סטודנטיאלי במדעי הנתונים** החוקר אפקטים קלאסיים "
            "בקבלת החלטות. חלק מהשאלות מנוסחות בכוונה בדרך מסוימת; הכול יוסבר "
            "במלואו בסיום.\n"
            "- שאלות? צרו קשר: *(כתובת המייל של החוקר — ראו ETHICS.md)*."
        ),
        "consent_button": "אני מבין/ה ומסכים/ה — התחל/י",
        # --- progress / anchoring ---
        "progress": "שאלה {i} מתוך {n}",
        "anchor_heading": "הערכה קצרה",
        "anchor_radio_label": "התשובה שלך:",
        "opt_longer": "ארוך יותר",
        "opt_shorter": "קצר יותר",
        "next": "המשך",
        "estimate_heading": "ההערכה שלך",
        "estimate_input_label": "ההערכה שלך (ב{unit}):",
        "estimate_placeholder": "לדוגמה: 2400",
        "estimate_error": "אנא הזינו מספר (ספרות בלבד, לדוגמה 2400).",
        # --- choice experiments ---
        "choose_one": "בחרו אפשרות אחת:",
        "submit": "שליחה",
        "choose_error": "אנא בחרו אפשרות.",
        "framing_intro": "החלטה בתחום בריאות הציבור",
        "decoy_intro": "בחירת מנוי",
        # --- debrief ---
        "debrief_title": "✅ תודה — הנה במה דובר",
        "debrief_intro": (
            "התשובות האנונימיות שלכם נשמרו. להלן הסבר מלא על כל אחד מהאפקטים "
            "שנחקרו, כולל החוקרים המקוריים. להיות מושפעים מהאפקטים האלה זה לגמרי "
            "נורמלי — בדיוק בגלל זה הם מפורסמים."
        ),
        "debrief_anchor_title": "1. עיגון (Anchoring)",
        "debrief_anchor_body": (
            "לפני שביקשנו את ההערכה שלכם, הצגנו מספר השוואה (**עוגן**) — נמוך או "
            "גבוה, שנבחר באקראי. אנשים שרואים עוגן גבוה נוטים לתת הערכות גבוהות "
            "יותר, גם כשהעוגן שרירותי ולא רלוונטי. המשיכה הזו לעבר העוגן היא "
            "**אפקט העיגון**."
        ),
        "debrief_framing_title": "2. מסגור (בעיית המחלה האסייתית)",
        "debrief_framing_body": (
            "ראיתם שתי תוכניות להתמודדות עם מחלה. שתי הגרסאות שאולי ראיתם מתארות "
            "תוצאות **זהות מתמטית** — אחת במונחי חיים ש**ניצלים** (מסגור רווח) "
            "והשנייה במונחי חיים ש**אובדים** (מסגור הפסד), באקראי. אנשים נוטים "
            "להימנע מסיכון כשהתוצאות ממוסגרות כרווח, ולחפש סיכון כשהן ממוסגרות "
            "כהפסד — אף שהאפשרויות זהות. ההיפוך הזה הוא **אפקט המסגור**. "
            "(במחקר המקורי כ-{p_gain}% בחרו באפשרות הבטוחה במסגור הרווח לעומת "
            "כ-{p_loss}% במסגור ההפסד.)"
        ),
        "debrief_decoy_title": "3. אפקט הפיתיון (דומיננטיות א-סימטרית)",
        "debrief_decoy_body": (
            "בשאלת המנוי, קבוצה אקראית אחת ראתה אפשרות נוספת וגרועה במכוון "
            "(**פיתיון**) — למשל מנוי מודפס בלבד באותו מחיר של דיגיטלי+מודפס. איש "
            "אינו בוחר בפיתיון, אך עצם נוכחותו גורם לאפשרות שהוא דומה לה להיראות "
            "עסקה משתלמת, ומסיט את הבחירות לעבר אותה אפשרות **מטרה**. זהו "
            "**אפקט הפיתיון**. (נתח המטרה היה כ-{p_no}% ללא הפיתיון לעומת "
            "כ-{p_with}% איתו.)"
        ),
        "debrief_withheld": (
            "מנענו את חשיפת מטרת המחקר מראש משום שלומר 'אנחנו בודקים אם הניסוח "
            "משנה את תשובתך' היה מבטל את האפקט. שום עובדה לא הוצגה באופן שגוי, "
            "וניתן למנוע שימוש בנתונים שלכם על ידי פנייה אלינו (ראו ETHICS.md)."
        ),
        "session_id_caption": "המזהה האנונימי שלך: {uuid}",
        "unknown_step": "שלב לא מוכר: {step}",
        # --- dashboard ---
        "dash_title": "📊 לוח תוצאות",
        "dash_intro": (
            "האם האפקטים הקלאסיים משתחזרים במדגם שלנו? לכל ניסוי מוצגים: הנתונים, "
            "המבחן הסטטיסטי, גודל האפקט, והאם יש לנו די נתונים כדי להסיק מסקנה."
        ),
        "real_participants": "משתתפים אמיתיים",
        "simulated_participants": "משתתפים מדומים",
        "include_simulated": "כלול נתונים מדומים",
        "include_simulated_help": (
            "שורות מדומות מסומנות במסד הנתונים ומוחרגות כשהאפשרות כבויה, כך שהן "
            "לעולם אינן נכנסות בשקט לתוצאות המדווחות."
        ),
        "refresh": "🔄 רענן נתונים (נקה מטמון)",
        "sim_warning": (
            "⚠️ מוצגים נתונים **מדומים** (סינתטיים, לפיתוח ובדיקה). כבו את האפשרות "
            "כדי לראות תשובות אמיתיות בלבד."
        ),
        "caveat": (
            "**קראו את התוצאות בזהירות.** המשתתפים הם מבקרי אתר שבחרו להשתתף "
            "(*מדגם נוחות*), לא מדגם אקראי של אוכלוסייה כלשהי, ולכן ההערכות עלולות "
            "להיות מוטות ואינן ניתנות להכללה רחבה. כמו כן אנו מריצים שלושה מבחנים, "
            "מה שמגדיל את הסיכוי לפחות לתוצאה חיובית-שגויה אחת (*השוואות מרובות*)."
        ),
        "test_label": "מבחן",
        "statistic": "סטטיסטי",
        "pvalue": "ערך-p",
        "ci_caption": "רווח סמך {level}% על האפקט: [{lo}, {hi}]",
        "effect_anchoring": "הפרש ממוצעים (גבוה פחות נמוך), {unit}",
        "effect_proportion": "הפרש בשיעורים (נקודות אחוז)",
        "power_current": "n נוכחי לקבוצה",
        "power_needed": "n לקבוצה ל-80% עוצמה",
        "power_achieved": "עוצמה מושגת",
        "power_approx": "≈ (קירוב נורמלי)",
        "effect_size_label": "**גודל אפקט:** {name} = {value} ({label})",
        "benchmark_expander": "השוואה למחקר המקורי שפורסם",
        "robustness_expander": "בדיקות חוסן",
        "source": "מקור: {citation}",
        "legend_expander": "❓ איך לקרוא את העמוד הזה",
        "legend_body": (
            "- **ערך-p**: כמה מפתיעים הנתונים אילו *לא היה* אפקט. קטן (< 0.05) ⇒ "
            "כנראה יש אפקט אמיתי.\n"
            "- **גודל אפקט (d / h)**: *כמה גדול* האפקט, ביחידות מתוקננות. 0.2 קטן, "
            "0.5 בינוני, 0.8 גדול. בניגוד לערך-p, אינו תלוי בגודל המדגם.\n"
            "- **רווח סמך (CI)**: טווח סביר לגודל האפקט האמיתי. צר יותר = ודאות "
            "גבוהה יותר.\n"
            "- **עוצמה (Power)**: הסיכוי לזהות אפקט אמיתי בגודל נתון. נהוג לשאוף "
            "ל-80%. אם אין לנו די נתונים, ייתכן שלא נזהה אפקט גם אם הוא קיים."
        ),
        # verdict labels/explanations
        "v_insufficient": "⏳ אין מספיק נתונים",
        "v_insufficient_exp": "אספו עוד תשובות כדי להריץ את המבחן.",
        "v_replicated": "✅ שוחזר",
        "v_replicated_exp": "האפקט מובהק ובכיוון שניבאנו.",
        "v_reversed": "↪️ מובהק אך בכיוון הפוך",
        "v_reversed_exp": "מובהק, אך בכיוון ההפוך לזה שניבאנו.",
        "v_underpowered": "⏳ אין עדיין די עוצמה",
        "v_underpowered_exp": (
            "אין אפקט מובהק — אך עדיין אין לנו די נתונים כדי לזהות אפקט באמינות "
            "(היעדר ראיה ≠ ראיה להיעדר)."
        ),
        "v_noeffect": "➖ לא זוהה אפקט",
        "v_noeffect_exp": "אין אפקט מובהק, למרות שהייתה לנו עוצמה מספקת לזהות כזה.",
        "n_label": "n ({cond})",
        "mw_text": ("- **מאן–וויטני U** (לא-פרמטרי): U={u}, p={p} — תואם את מבחן ה-t."),
        "boot_text": ("- **רווח סמך 95% בבוטסטרפ** על הפרש הממוצעים: [{lo}, {hi}] — "
                      "להשוואה מול הרווח האנליטי [{alo}, {ahi}]."),
        "chi_text": ("- מבחן **חי-בריבוע** לאי-תלות: χ²({dof})={chi2}, p={p} — "
                     "בדיקה שקולה למבחן ה-z (z² ≈ χ²)."),
        "interp_anchoring": (
            "הערכות בעוגן הגבוה היו בממוצע {m_hi} לעומת {m_lo} בעוגן הנמוך — הפרש "
            "של {diff} {unit} ({sig}, t={t}, p={p}), עם גודל אפקט {dlabel} "
            "(Cohen's d={d}). מאן–וויטני מסכים (p={mwp})."
        ),
        "interp_proportion": (
            "{p_a}% בחרו ב{label} בתנאי {a} לעומת {p_b}% בתנאי {b} — הפרש של "
            "{diff} נקודות אחוז ({sig}, z={z}, p={p}; חי-בריבוע p={chip}), "
            "Cohen's h={h} ({hlabel})."
        ),
        "label_sure": "אפשרות הבטוחה",
        "label_target": "אפשרות המטרה",
        "sig_yes": "מובהק סטטיסטית",
        "sig_no": "לא מובהק",
    },

    "en": {
        "lang_label": "Language",
        "app_title": "🧠 The Irrationality Engine",
        "app_subtitle": "A short study on how we make judgments and choices",
        "consent_body": (
            "You are invited to take part in a brief study (about 2 minutes). You "
            "will answer a few questions involving estimates and choices.\n\n"
            "**Your privacy**\n"
            "- We collect **no personal information** — no name, email, or anything "
            "that identifies you. You are recorded only as a random anonymous id.\n"
            "- Participation is **voluntary**: you can stop at any time by closing "
            "the tab, and partial data is not used in our reported results.\n\n"
            "**About the study**\n"
            "- This is a **student data-science portfolio project** studying classic "
            "decision-making effects. Some questions are worded in particular ways "
            "on purpose; everything is fully explained at the end.\n"
            "- Questions? Contact: *(researcher contact email — see ETHICS.md)*."
        ),
        "consent_button": "I understand and consent — begin",
        "progress": "Question {i} of {n}",
        "anchor_heading": "A quick estimate",
        "anchor_radio_label": "Your answer:",
        "opt_longer": "Longer",
        "opt_shorter": "Shorter",
        "next": "Next",
        "estimate_heading": "Your estimate",
        "estimate_input_label": "Your estimate (in {unit}):",
        "estimate_placeholder": "e.g. 2400",
        "estimate_error": "Please enter a number (digits only, e.g. 2400).",
        "choose_one": "Choose one:",
        "submit": "Submit",
        "choose_error": "Please choose an option.",
        "framing_intro": "A public-health decision",
        "decoy_intro": "A subscription choice",
        "debrief_title": "✅ Thank you — here's what this was about",
        "debrief_intro": (
            "Your anonymous responses are recorded. Below is the full explanation "
            "of each effect we studied, including the original researchers. Being "
            "influenced by these effects is completely normal — that's exactly why "
            "they're famous."
        ),
        "debrief_anchor_title": "1. Anchoring",
        "debrief_anchor_body": (
            "Before asking for your estimate, we showed you a comparison number "
            "(an **anchor**) — either a low one or a high one, chosen at random. "
            "People who see a higher anchor tend to give higher estimates, even "
            "though the anchor was arbitrary and irrelevant. That pull toward the "
            "anchor is the **anchoring effect**."
        ),
        "debrief_framing_title": "2. Framing (the Asian Disease problem)",
        "debrief_framing_body": (
            "You saw two programs to fight a disease. The two versions you might "
            "have seen describe **mathematically identical** outcomes — one in "
            "terms of lives *saved* (gain frame), the other in terms of lives "
            "*lost* (loss frame), assigned at random. People tend to avoid risk "
            "when outcomes are framed as gains and seek risk when framed as losses, "
            "even though the options are the same. That reversal is the **framing "
            "effect**. (In the original, ~{p_gain}% chose the sure option in the "
            "gain frame vs. ~{p_loss}% in the loss frame.)"
        ),
        "debrief_decoy_title": "3. Decoy effect (asymmetric dominance)",
        "debrief_decoy_body": (
            "In the subscription question, one random group saw an extra, "
            "deliberately worse option (a **decoy**) — for example print-only at "
            "the same price as print+web. Nobody picks the decoy, but its presence "
            "makes the option it resembles look like a great deal, shifting choices "
            "toward that **target** option. That's the **decoy effect**. (Target "
            "share was ~{p_no}% without the decoy vs. ~{p_with}% with it.)"
        ),
        "debrief_withheld": (
            "We withheld the purpose up front because telling you 'we're testing "
            "whether wording changes your answer' would have removed the effect. No "
            "facts were misrepresented, and you can stop your data from being used "
            "by contacting us (see ETHICS.md)."
        ),
        "session_id_caption": "Your anonymous session id: {uuid}",
        "unknown_step": "Unknown step: {step}",
        "dash_title": "📊 Results Dashboard",
        "dash_intro": (
            "Do the classic effects replicate in our sample? Below, per experiment: "
            "the data, the test, the effect size, and whether we're powered to draw "
            "a conclusion."
        ),
        "real_participants": "real participants",
        "simulated_participants": "simulated participants",
        "include_simulated": "Include simulated data",
        "include_simulated_help": (
            "Simulated rows are tagged in the DB and excluded when this is off, so "
            "they never silently enter reported results."
        ),
        "refresh": "🔄 Refresh data (clear cache)",
        "sim_warning": (
            "⚠️ Showing **simulated** data (synthetic, for development/testing). "
            "Turn off the toggle to see real responses only."
        ),
        "caveat": (
            "**Read results with care.** Participants are self-selected web visitors "
            "(a *convenience sample*), not a random sample of any population, so "
            "estimates may be biased and don't generalize broadly. We also run three "
            "tests, which inflates the chance of at least one false positive "
            "(*multiple comparisons*)."
        ),
        "test_label": "Test",
        "statistic": "statistic",
        "pvalue": "p-value",
        "ci_caption": "{level}% CI on the effect: [{lo}, {hi}]",
        "effect_anchoring": "mean difference (high - low), {unit}",
        "effect_proportion": "difference in proportions (percentage points)",
        "power_current": "current n / group",
        "power_needed": "n / group for 80% power",
        "power_achieved": "achieved power",
        "power_approx": "≈ (normal approximation)",
        "effect_size_label": "**Effect size:** {name} = {value} ({label})",
        "benchmark_expander": "Compare to the published benchmark",
        "robustness_expander": "Robustness checks",
        "source": "Source: {citation}",
        "legend_expander": "❓ How to read this page",
        "legend_body": (
            "- **p-value**: how surprising the data would be if there were *no* "
            "effect. Small (< 0.05) ⇒ probably a real effect.\n"
            "- **effect size (d / h)**: *how big* the effect is, in standardized "
            "units. 0.2 small, 0.5 medium, 0.8 large. Unlike the p-value, it "
            "doesn't depend on sample size.\n"
            "- **confidence interval (CI)**: a plausible range for the true effect. "
            "Narrower = more certain.\n"
            "- **power**: the chance of detecting a real effect of a given size. "
            "Convention is 80%. Without enough data we might miss a real effect."
        ),
        "v_insufficient": "⏳ Not enough data",
        "v_insufficient_exp": "Collect more responses to run the test.",
        "v_replicated": "✅ Replicated",
        "v_replicated_exp": "Effect is significant and in the predicted direction.",
        "v_reversed": "↪️ Significant but reversed",
        "v_reversed_exp": "Significant, but opposite to the predicted direction.",
        "v_underpowered": "⏳ Not yet powered",
        "v_underpowered_exp": (
            "No significant effect — but we don't yet have enough data to reliably "
            "detect one (absence of evidence ≠ evidence of absence)."
        ),
        "v_noeffect": "➖ No effect detected",
        "v_noeffect_exp": "No significant effect despite having adequate power to find one.",
        "n_label": "n ({cond})",
        "mw_text": "- **Mann–Whitney U** (non-parametric): U={u}, p={p} — agrees with the t-test.",
        "boot_text": ("- **Bootstrap 95% CI** on the mean difference: [{lo}, {hi}] — "
                      "compare to the analytic CI [{alo}, {ahi}]."),
        "chi_text": ("- **Chi-square** test of independence: χ²({dof})={chi2}, p={p} "
                     "— equivalent cross-check of the z-test (z² ≈ χ²)."),
        "interp_anchoring": (
            "High-anchor estimates averaged {m_hi} vs {m_lo} for the low anchor — a "
            "difference of {diff} {unit} ({sig}, t={t}, p={p}), with a {dlabel} "
            "effect size (Cohen's d={d}). Mann-Whitney agrees (p={mwp})."
        ),
        "interp_proportion": (
            "{p_a}% chose the {label} under {a} vs {p_b}% under {b} — a {diff} "
            "percentage-point difference ({sig}, z={z}, p={p}; chi-square p={chip}), "
            "Cohen's h={h} ({hlabel})."
        ),
        "label_sure": "sure option",
        "label_target": "target option",
        "sig_yes": "statistically significant",
        "sig_no": "not significant",
    },
}
