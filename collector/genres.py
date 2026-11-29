"""Genre guesser v2 (rule based, no AI). Score per genre: source priors plus weighted keyword hits in title and snippet.
Strong keywords 2 points, weak keywords 1. The source's FIRST listed genre is its primary prior (1.5), later ones 0.5.
A genre needs 2.0 points to be listed (the primary prior alone, 1.5, is kept only if nothing else qualifies). Top 3 are returned.
Mumbai and Maharashtra are treated as the 'mumbai' section. Other regional news stays under 'india'."""
import re
STRONG = {
 'mumbai': r"\b(mumbai(?! indians)|navi mumbai|thane|bmc|mmr|mhada|best bus|mumbai local|western railway|central railway|bandra|andheri|dadar|kalyan|dombivli|vasai|virar|palghar|raigad|pune|nagpur|nashik|maharashtra|shinde|fadnavis|marathi)\b",
 'sports': r"\b(cricket|ipl|test match|odi|t20|bcci|icc|wicket|innings|football|fifa|isl|tennis|wimbledon|badminton|hockey|olympic|kabaddi|grand slam|formula 1|f1|premier league|champions league|batter|bowler|captain)\b",
 'business': r"\b(sensex|nifty|rbi|repo rate|inflation|gdp|stock market|shares|ipo|rupee|sebi|tariff|startup|quarterly results|profit|revenue|market cap|mutual fund|earnings|crore|economy|recession|credit rating)\b",
 'health': r"\b(hospital|disease|vaccine|cancer|health|medical|virus|outbreak|diabetes|who says|icmr|dengue|covid|doctors|patients|medicine)\b",
 'tech': r"\b(artificial intelligence|chip|semiconductor|cyber|software|robot|openai|smartphone|iphone|android|app|data breach|hacked|startup|chatgpt|gemini|5g|laptop|processor)\b",
 'science': r"\b(nasa|isro|space|astronom|physics|biology|chemistry|scientists|study finds|researchers|telescope|satellite|asteroid|mars|moon|species|fossil|ozone|atmosphere|glacier)\b",
 'environment': r"\b(climate|pollution|emission|wildlife|forest|biodiversity|renewable|aqi|air quality|global warming|carbon|monsoon|flood|heatwave|cyclone|deforestation)\b",
 'education': r"\b(exam|neet|jee|cbse|ugc|university|admission|scholarship|school|students|college|syllabus|board results|nta)\b",
 'entertainment': r"\b(film|movie|bollywood|actor|actress|singer|netflix|web series|box office|album|trailer|ott|director|released in theatres|tollywood|concert)\b",
 'infra': r"\b(metro|railway|airport|highway|expressway|flyover|bridge|housing|redevelopment|infrastructure|bullet train|road project|construction|tunnel)\b",
 'factcheck': r"\b(fact.?check|misleading claim|fake news|debunk|viral video|false claim)\b",
 'politics': r"\b(election|parliament|lok sabha|rajya sabha|minister|bjp|congress|ncp|shiv sena|aap|assembly|bill passed|opposition|chief minister|cabinet|supreme court|high court|verdict)\b",
 'world': r"\b(ukraine|russia|gaza|israel|china|pakistan|us president|white house|trump|biden|united nations|nato|eu |european union|iran|taliban|bangladesh|sri lanka|nepal|beijing|washington|london|france|germany|japan|britain|canada|australia|brazil|egypt|turkey|saudi|syria|iraq|lebanon|south korea|north korea|myanmar|afghanistan)\b",
 'india': r"\b(india|indian|delhi|new delhi|modi|centre|states|nation)\b",
}
WEAK = {'sports': r"\b(goal|match|win|won|league|tournament|coach|team)\b", 'business': r"\b(bank|market|price|trade|loan|jobs|funding)\b", 'science': r"\b(research|study|discovery|experiment)\b",
        'tech': r"\b(google|microsoft|meta|apple|digital|online|ai)\b", 'health': r"\b(health|care|mental)\b", 'entertainment': r"\b(show|series|music|star|fans)\b", 'politics': r"\b(govt|government|party|leader|vote)\b"}
STR = {g: re.compile(r, re.I) for g, r in STRONG.items()}; WK = {g: re.compile(r, re.I) for g, r in WEAK.items()}
def guess(title, snippet, src_genres, src_type=''):
    sc = {}
    for i, g in enumerate(src_genres):
        if g != 'top': sc[g] = sc.get(g, 0) + (1.5 if i == 0 else 0.5)
    text = title + ' . ' + (snippet or '')
    for g, rx in STR.items():
        if g == 'factcheck' and src_type != 'factcheck' and not rx.search(title): continue
        n_t = len(rx.findall(title)); n_s = len(rx.findall(snippet or ''))
        if n_t or n_s: sc[g] = sc.get(g, 0) + (2.0 if n_t else 1.0) + 0.3 * min(n_t + n_s - 1, 2) * (1 if n_t + n_s > 1 else 0)
    for g, rx in WK.items():
        if rx.search(text): sc[g] = sc.get(g, 0) + 0.5
    if src_type == 'factcheck': sc['factcheck'] = sc.get('factcheck', 0) + 2
    if 'india' in sc and sc['india'] < 2.5 and any(k in sc for k in ('mumbai',)): sc['india'] = sc['india'] - 0.5   # Mumbai news is not also generic india unless the source says so
    keep = sorted([(g, v) for g, v in sc.items() if v >= 2.0], key=lambda x: -x[1])
    if not keep and sc: keep = [max(sc.items(), key=lambda x: x[1])]
    return [g for g, _ in keep[:3]] or ['india']
