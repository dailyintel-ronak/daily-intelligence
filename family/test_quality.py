"""Stdlib tests for family/quality.py. Run: python3 family/test_quality.py  (from the repo root).
Regression cases model the two real duplicate pairs and the merged-attribution defect:
- Dec 2 2026: two GDP stories from different outlets in one edition.
- Dec 4 2026: the Nobel Peace Committee chair story from The Hindu and from BBC News in one edition.
- Dec 4 2026: a Nagpur FIR story that ended with an unrelated delimitation line imported from other news.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quality

def check(name, cond):
    print(('PASS ' if cond else 'FAIL ') + name)
    if not cond:
        raise SystemExit(1)

# --- event-level dedupe -------------------------------------------------
gdp_a = ("India's GDP grew 8.2 per cent in the July to September quarter, beating forecasts. "
         "The National Statistics Office released the second quarter estimates on Friday.")
gdp_b = ("GDP growth came in at 8.2 per cent for the September quarter, official data showed. "
         "The National Statistics Office said manufacturing led the expansion.")
check('dup: two GDP stories flagged as the same event', quality.same_event(gdp_a, gdp_b))

nobel_a = ("Norway's ruling Labour party decided not to renew the mandate of Nobel Peace Committee "
           "president Jorgen Watne Frydnes, the first such case in the history of the Nobels.")
nobel_b = ("The head of the Nobel Peace Prize committee, Jorgen Watne Frydnes, will leave his role at "
           "the end of the year after the Labour party did not renew his term.")
check('dup: two Nobel committee stories flagged as the same event', quality.same_event(nobel_a, nobel_b))

delim = ("Parliament passed the Constitution Amendment Bill on delimitation and women's quotas after a "
         "marathon sitting. The Lok Sabha cleared it with 363 votes on Tuesday.")
nagpur = ("Nagpur Police registered an FIR against Congress leaders for a ruckus at the hospital where "
          "injured MP Prashant Padole was treated.")
check('distinct: delimitation vs Nagpur FIR not merged', not quality.same_event(delim, nagpur))

mumbai_a = "Mumbai Police banned firecrackers on public roads and laser lights for 60 days from December 6."
mumbai_b = "Mumbai Police filed a case after a wall collapse in Goregaon killed one person on Wednesday."
check('distinct: same city and police, different events', not quality.same_event(mumbai_a, mumbai_b))

# modeled on the real Dec 3 Buffett pair (shared name bigram + age, different wording)
buff_a = ("Let us talk about Warren Buffett. One outlet says the billionaire investor and philanthropist "
          "died on Tuesday at the age of 96, according to a statement from Berkshire Hathaway. He led "
          "Berkshire Hathaway for six decades and was known as the Oracle of Omaha.")
buff_b = ("Warren Buffett is in the news today. Another outlet says the chairman and CEO of Berkshire "
          "Hathaway died at the age of 96. His approach to investing focused on buying good companies at "
          "low prices and holding them for years.")
check('dup: two wordings of a death announcement flagged', quality.same_event(buff_a, buff_b))

# modeled on the real Dec 1 GDP pair (shared number, almost no shared names)
gdp_c = ("Let us talk about India's economic growth numbers. One outlet reports that according to "
         "government estimates, real GDP grew by 7.9 per cent in the second quarter of the financial year. "
         "The Prime Minister praised the hard work of citizens.")
gdp_d = ("Today we look at India's economic growth figures. A government release says real GDP grew by "
         "7.9% in the second quarter, and that industrial production rose by 13.2% in October, supported "
         "by strong domestic demand and higher public investment.")
check('dup: same data release from two outlets flagged', quality.same_event(gdp_c, gdp_d))

# a story that mentions another event in one trailing line is not a duplicate of that event
fir = ("Nagpur Police registered an FIR against Congress leaders for a ruckus at the hospital where "
       "injured MP Prashant Padole was treated. Police said he was in a critical condition. "
       "The Lok Sabha later passed the new delimitation bill.")
check('distinct: main event vs one-line mention', not quality.same_event(delim, fir))

# two different corrections from the same journal are not one event
corr_a = ("A journal says there is a correction to an article about a cell identity switch. An error in "
          "the treatment time course label means 28 d vismo should have read 14 d vismo.")
corr_b = ("The same journal says it has issued a publisher correction for a study on lung macrophages and "
          "viral disease tolerance. The notice fixes several text errors, figure labels and references.")
check('distinct: two different journal corrections', not quality.same_event(corr_a, corr_b))

# two unrelated stories that both involve a head of government are not one event
pm_a = ("As reported by one outlet, the Prime Minister was praised by a visiting leader at a summit, "
        "while both countries work on a trade deal.")
pm_b = ("The Press Information Bureau says the Prime Minister expressed sorrow to bereaved families "
        "after a mishap in Satna, and announced relief payments for the injured.")
check('distinct: two stories mentioning the same leader', not quality.same_event(pm_a, pm_b))

# --- off-source entity lint ----------------------------------------------
base_nagpur = ("Source: Scroll.in, https://scroll.in/article/1\n"
               "Headline: FIR against Congress leaders for ruckus at hospital\n\n"
               "Nagpur Police registered an FIR against Congress leaders for creating a ruckus at the "
               "hospital where injured MP Prashant Padole was treated. Police said they did not stop "
               "the MP from travelling and that he was in a critical condition.")
merged_story = ("Scroll.in reports that the Nagpur Police registered an FIR against Congress leaders for "
                "creating a ruckus at the hospital where injured MP Prashant Padole was treated. "
                "The Lok Sabha later passed the new delimitation bill.")
fe = quality.foreign_entities(merged_story, base_nagpur)
check('lint: merged story flags imported entities', 'Delimitation' in fe or 'Sabha' in fe)

clean_story = ("Scroll.in reports that the Nagpur Police registered an FIR against Congress leaders after "
               "a ruckus at the hospital where injured MP Prashant Padole was treated. Police said they "
               "did not stop the MP from travelling.")
check('lint: clean on-source story passes', quality.foreign_entities(clean_story, base_nagpur) == [])

# --- intro duration truth -------------------------------------------------
en = "Good morning! This is your Daily Intelligence for Friday, the 04 of December. 7 stories, in about 3 minutes."
fixed = quality.fix_intro_minutes(en, 'en', 4)
check('duration: english minutes corrected', 'about 4 minutes' in fixed and '3 minutes' not in fixed)
hi = "नमस्ते! ये है आपका डेली इंटेलिजेंस, 2026-12-04। 7 ख़बरें, लगभग 3 मिनट में।"
fixed_hi = quality.fix_intro_minutes(hi, 'hi', 4)
check('duration: hindi minutes corrected', 'लगभग 4 मिनट' in fixed_hi)
gu = "નમસ્તે! આ છે તમારું ડેલી ઇન્ટેલિજન્સ, 2026-12-04. 7 સમાચાર, લગભગ 3 મિનિટમાં."
fixed_gu = quality.fix_intro_minutes(gu, 'gu', 4)
check('duration: gujarati minutes corrected', 'લગભગ 4 મિનિટ' in fixed_gu)
check('duration: matching number left alone', quality.fix_intro_minutes(en.replace('about 3', 'about 4'), 'en', 4).endswith('about 4 minutes.'))
no_phrase = "Good morning! This is your Daily Intelligence. 7 stories."
check('duration: no phrase means no change', quality.fix_intro_minutes(no_phrase, 'en', 4) == no_phrase)


# correction/notice filter: real titles from the live Nature feed (Dec 5 2026)
check('skip: Author Correction label', quality.is_correction_notice('Author Correction: Delayed electron-hole recombination in a pseudo-direct semiconductor'))
check('skip: Author Correction (COVID)', quality.is_correction_notice('Author Correction: Virus reactivation in acute and long COVID-19'))
check('skip: Editorial Expression of Concern', quality.is_correction_notice('Editorial Expression of Concern: The prolyl isomerase Pin1 reveals a mechanism to control p53 functions'))
check('skip: Correction to:', quality.is_correction_notice('Correction to: Nature volume 645, page 112 (2026)'))
check('skip: Retraction Note:', quality.is_correction_notice('Retraction Note: Structured light from a metasurface'))
check('skip: Erratum:', quality.is_correction_notice('Erratum: Habitat loss in the Western Ghats'))
check('skip: body identifies itself as a correction', quality.is_correction_notice('Structural basis of ion transport', 'In this Author Correction, the authors fix an error in Figure 3 of the original paper.'))
check('keep: news ABOUT corrections (no colon after label)', not quality.is_correction_notice('Corrections to the scientific record need to be meaningful and timely, but not rushed'))
check('keep: valid research story', not quality.is_correction_notice('Photochemical isomerization of alkyl pyridines', 'Researchers report a new light-driven reaction that converts pyridines with high yield. The team says the method could help drug discovery.'))
check('keep: reporting that mentions a retraction deep in the text', not quality.is_correction_notice('Study confirms gene link to heart disease', 'The new results support earlier findings. The original 2019 paper on the topic was retracted after questions about its data, but two independent teams have since reproduced the effect.'))

# narrator greeting strip: only the narrator opening, never quoted or later text
check('strip: Good evening opening', quality.strip_greeting('Good evening. Today we talk about trade talks in Islamabad.') == 'Today we talk about trade talks in Islamabad.')
check('strip: Good morning with comma', quality.strip_greeting('Good morning, here is the news about the monsoon.') == 'here is the news about the monsoon.')
check('keep: no greeting', quality.strip_greeting('The Sensex rose on Friday after the rate decision.') == 'The Sensex rose on Friday after the rate decision.')
check('keep: greeting inside quoted text', quality.strip_greeting('The minister said "good morning to all" before announcing the plan.') == 'The minister said "good morning to all" before announcing the plan.')
check('keep: greeting later in paragraph', quality.strip_greeting('Markets rose. Good evening was how the anchor signed off.') == 'Markets rose. Good evening was how the anchor signed off.')
check('strip: greeting with family address', quality.strip_greeting('Good morning, family. Today we look at the markets.') == 'Today we look at the markets.')
check('strip: greeting with everyone', quality.strip_greeting('Good morning everyone. Here is the news.') == 'Here is the news.')
check('keep: unknown language passes through', quality.strip_greeting('Good evening. कुछ समाचार।', 'hi') == 'Good evening. कुछ समाचार।')

print('all tests passed')
