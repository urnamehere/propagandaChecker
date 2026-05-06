from collections import Counter
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd


class SignalAnalyzer:
    def __init__(
        self,
        gdelt_articles: List[Dict],
        gdelt_timeline: pd.DataFrame,
        gdelt_countries: Dict[str, int],
        mc_stories: List[Dict],
        mc_timeline: pd.DataFrame,
        query: str,
        start_date,
        end_date,
    ):
        self.gdelt_articles = gdelt_articles
        self.gdelt_timeline = gdelt_timeline
        self.mc_stories = mc_stories
        self.mc_timeline = mc_timeline
        self.query = query
        self.start_date = start_date
        self.end_date = end_date

        self.all_titles = self._collect_titles()
        self.all_domains = self._collect_domains()
        # Prefer GDELT country timeline (richer data) over article metadata
        self.country_counts = gdelt_countries if gdelt_countries else self._collect_countries_from_articles()
        self.combined_timeline = self._merge_timelines()

    # ── Data collection helpers ──────────────────────────────────────────────

    def _collect_titles(self) -> List[str]:
        titles = []
        for a in self.gdelt_articles:
            t = (a.get("title") or "").strip()
            if len(t) > 10:
                titles.append(t)
        for s in self.mc_stories:
            t = (s.get("title") or "").strip()
            if len(t) > 10:
                titles.append(t)
        return titles

    def _collect_domains(self) -> List[str]:
        from src.mediacloud_client import MediaCloudClient
        domains = []
        for a in self.gdelt_articles:
            d = (a.get("domain") or "").strip().lower()
            if d:
                domains.append(d)
        for s in self.mc_stories:
            d = MediaCloudClient.extract_domain(s)
            if d and d != "unknown":
                domains.append(d)
        return domains

    def _collect_countries_from_articles(self) -> Dict[str, int]:
        counts: Counter = Counter()
        for a in self.gdelt_articles:
            c = (a.get("sourcecountry") or "").strip()
            if c:
                counts[c] += 1
        return dict(counts)

    def _merge_timelines(self) -> pd.DataFrame:
        dfs = []
        if not self.gdelt_timeline.empty:
            dfs.append(self.gdelt_timeline.copy())
        if not self.mc_timeline.empty:
            dfs.append(self.mc_timeline.copy())

        if not dfs:
            return pd.DataFrame(columns=["date", "count"])
        if len(dfs) == 1:
            return dfs[0].sort_values("date").reset_index(drop=True)

        merged = dfs[0].merge(dfs[1], on="date", how="outer", suffixes=("_g", "_m"))
        merged["count"] = merged.get("count_g", 0).fillna(0) + merged.get("count_m", 0).fillna(0)
        merged = merged[["date", "count"]].sort_values("date").reset_index(drop=True)
        return merged

    # ── Signal 1: Narrative Concentration ───────────────────────────────────

    def narrative_concentration(self) -> Tuple[float, List[str], str]:
        titles = self.all_titles
        if len(titles) < 5:
            return 0.0, [], "Insufficient article titles to measure narrative patterns (fewer than 5 found)."

        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity

            vectorizer = TfidfVectorizer(
                ngram_range=(2, 3), max_features=60, stop_words="english", min_df=1
            )
            tfidf = vectorizer.fit_transform(titles)
            sim = cosine_similarity(tfidf)
            np.fill_diagonal(sim, 0)

            n = len(titles)
            avg_sim = float(sim.sum()) / (n * (n - 1)) if n > 1 else 0.0
            # avg_sim of ~0.08 maps to ~32 (mild), ~0.18 maps to ~72 (high)
            score = min(100.0, avg_sim * 400.0)

            names = vectorizer.get_feature_names_out()
            phrase_scores = np.asarray(tfidf.sum(axis=0)).flatten()
            top_idx = phrase_scores.argsort()[::-1][:8]
            top_phrases = [names[i] for i in top_idx]

            return score, top_phrases, self._narrative_verdict(score)
        except Exception as e:
            return 0.0, [], f"Analysis error: {e}"

    def _narrative_verdict(self, s: float) -> str:
        if s >= 70:
            return (
                "HIGHLY COORDINATED MESSAGING DETECTED. An overwhelming proportion of articles share "
                "near-identical language and framing. This level of uniformity does not emerge organically — "
                "it is the signature of a coordinated narrative push or centrally distributed talking points."
            )
        if s >= 45:
            return (
                "COORDINATED FRAMING DETECTED. Significant narrative uniformity across sources. "
                "Multiple independent outlets are repeating the same framings, phrases, and angles — "
                "a strong indicator of synchronized messaging."
            )
        if s >= 25:
            return (
                "MILD NARRATIVE CLUSTERING. Some repetition of specific framings detected, but diversity "
                "remains. Could reflect legitimate shared sourcing (e.g., AP wire) or soft coordination."
            )
        return (
            "DIVERSE NARRATIVES. Coverage varies meaningfully across sources. "
            "No coordinated messaging pattern detected."
        )

    # ── Signal 2: Source Homogeneity ─────────────────────────────────────────

    def source_homogeneity(self) -> Tuple[float, Dict[str, int], str]:
        domains = self.all_domains
        if not domains:
            return 0.0, {}, "No source data available."

        counts: Counter = Counter(domains)
        total = len(domains)
        shares = [c / total for c in counts.values()]
        hhi = sum(s ** 2 for s in shares) * 10_000  # 0–10,000

        # HHI < 1000 → unconcentrated; > 2500 → highly concentrated
        score = min(100.0, hhi / 100.0)
        top = dict(counts.most_common(10))
        return score, top, self._homogeneity_verdict(score, len(counts), total)

    def _homogeneity_verdict(self, s: float, unique: int, total: int) -> str:
        if s >= 70:
            return (
                f"DANGEROUSLY CONCENTRATED SOURCING. Only {unique} outlets account for {total} articles. "
                "Coverage is dominated by a tight cluster of sources — a pattern consistent with "
                "manufactured consensus, narrative capture, or coordinated amplification from a small number of nodes."
            )
        if s >= 40:
            return (
                f"MODERATELY CONCENTRATED. {unique} unique sources across {total} articles. "
                "Coverage lacks meaningful diversity and is skewed toward a limited set of outlets."
            )
        return (
            f"DIVERSE SOURCING. {unique} independent sources across {total} articles. "
            "Coverage appears to originate from a broad, decentralized range of outlets."
        )

    # ── Signal 3: Velocity Spikes ─────────────────────────────────────────────

    def velocity_spikes(self) -> Tuple[float, pd.DataFrame, str]:
        df = self.combined_timeline.copy()
        if df.empty or len(df) < 5:
            return 0.0, pd.DataFrame(), "Insufficient timeline data for velocity analysis."

        df = df.sort_values("date").reset_index(drop=True)
        counts = df["count"].astype(float)

        rolling_mean = counts.rolling(window=7, min_periods=1).mean()
        rolling_std = counts.rolling(window=7, min_periods=1).std().fillna(1.0).replace(0, 1.0)
        z = ((counts - rolling_mean) / rolling_std).fillna(0)

        df["z_score"] = z.values
        df["rolling_mean"] = rolling_mean.values

        max_z = float(z.max())
        # z=5.5 → ~100
        score = min(100.0, max_z * 18.0)
        spike_rows = df[df["z_score"] > 2.0].copy()

        return score, df, self._velocity_verdict(score, spike_rows, max_z)

    def _velocity_verdict(self, s: float, spikes: pd.DataFrame, max_z: float) -> str:
        n = len(spikes)
        if s >= 70:
            dates_str = ", ".join(spikes["date"].dt.strftime("%b %d").tolist()[:4])
            return (
                f"VIRAL AMPLIFICATION DETECTED. Coverage surged {max_z:.1f} standard deviations above baseline "
                f"on {n} occasion(s) ({dates_str}). Spikes of this magnitude do not emerge organically — "
                "this pattern is consistent with coordinated publication pushes, astroturfing, or sudden "
                "platform/algorithm-driven amplification."
            )
        if s >= 35:
            return (
                f"ABNORMAL VELOCITY. Coverage showed unusual acceleration (max {max_z:.1f}σ above baseline). "
                "Elevated but not conclusive of coordination on its own."
            )
        return (
            f"ORGANIC DISTRIBUTION. Coverage velocity shows no statistically significant spikes "
            f"(max {max_z:.1f}σ). Publication pattern appears to follow normal news-cycle dynamics."
        )

    # ── Signal 4: Suppression Signal ─────────────────────────────────────────

    def suppression_signal(self) -> Tuple[float, Dict[str, Any], str]:
        df = self.combined_timeline.copy()
        if df.empty or len(df) < 8:
            return 0.0, {}, "Insufficient timeline data for suppression analysis."

        df = df.sort_values("date").reset_index(drop=True)
        counts = df["count"].astype(float).tolist()
        n = len(counts)

        h1 = float(np.mean(counts[: n // 2]))
        h2 = float(np.mean(counts[n // 2 :]))
        q1 = float(np.mean(counts[: max(1, n // 4)]))
        q4 = float(np.mean(counts[max(1, 3 * n // 4) :]))

        pct_half = (h2 - h1) / h1 * 100 if h1 > 0 else 0.0
        pct_qrt = (q4 - q1) / q1 * 100 if q1 > 0 else 0.0
        worst_drop = min(pct_half, pct_qrt)

        if worst_drop < -15:
            score = min(100.0, abs(worst_drop) * 1.2)
        else:
            score = 0.0

        stats = {
            "first_half_avg": round(h1, 1),
            "second_half_avg": round(h2, 1),
            "pct_change": round(pct_half, 1),
            "early_avg": round(q1, 1),
            "late_avg": round(q4, 1),
        }
        return score, stats, self._suppression_verdict(score, pct_half, h1, h2)

    def _suppression_verdict(self, s: float, pct: float, h1: float, h2: float) -> str:
        if s >= 70:
            return (
                f"ACTIVE SUPPRESSION DETECTED. Coverage dropped {abs(pct):.0f}% — from an average of "
                f"{h1:.0f} to {h2:.0f} articles per day. A decline of this magnitude and consistency is "
                "not a natural news-cycle fade. This topic is being actively de-amplified, de-indexed, "
                "or editorially spiked across the media landscape."
            )
        if s >= 35:
            return (
                f"SUPPRESSION SIGNAL. Coverage declined {abs(pct):.0f}% over the analysis window. "
                "Notable, but ambiguous — could reflect natural story fatigue or deliberate throttling."
            )
        if pct > 15:
            return (
                f"AMPLIFICATION (NOT SUPPRESSION). Coverage is actively growing (+{pct:.0f}%). "
                "No suppression detected — this topic is gaining media traction."
            )
        return (
            "STABLE COVERAGE. No significant suppression pattern detected. "
            "Coverage levels remain consistent across the analysis period."
        )

    # ── Signal 5: Geographic Asymmetry ───────────────────────────────────────

    def geographic_asymmetry(self) -> Tuple[float, Dict[str, int], str]:
        counts = self.country_counts
        if not counts or len(counts) < 2:
            return 0.0, counts, "Insufficient geographic data (fewer than 2 countries detected)."

        values = sorted(counts.values())
        n = len(values)
        total = sum(values)
        if total == 0:
            return 0.0, {}, "No coverage data."

        mean_val = total / n
        gini = sum(abs(values[i] - values[j]) for i in range(n) for j in range(n)) / (2 * n * n * mean_val)
        # Gini of 0.83 → ~100
        score = min(100.0, float(gini) * 120.0)

        top = dict(sorted(counts.items(), key=lambda x: -x[1])[:10])
        return score, top, self._geo_verdict(score, top, total, n)

    def _geo_verdict(self, s: float, top: Dict, total: int, n_countries: int) -> str:
        leaders = list(top.keys())[:2]
        if s >= 70:
            return (
                f"EXTREME GEOGRAPHIC ASYMMETRY. Coverage is overwhelmingly concentrated in "
                f"{' and '.join(leaders)}, while being near-absent across most of the world "
                f"({n_countries} countries detected total). This geographic blackout pattern is a "
                "hallmark of information warfare — targeted amplification in specific regions paired "
                "with systematic omission everywhere else."
            )
        if s >= 40:
            return (
                f"UNEVEN GEOGRAPHIC DISTRIBUTION. Coverage is heavily weighted toward "
                f"{', '.join(leaders)}. Significant portions of global media are not covering this story, "
                "raising questions about deliberate regional framing."
            )
        return (
            f"BROAD GEOGRAPHIC COVERAGE. Coverage is distributed across {n_countries} countries "
            "with no major regional blackout detected."
        )

    # ── Master analysis ───────────────────────────────────────────────────────

    def analyze_all(self) -> Dict[str, Any]:
        n_score, n_phrases, n_label = self.narrative_concentration()
        h_score, h_sources, h_label = self.source_homogeneity()
        v_score, v_df, v_label = self.velocity_spikes()
        s_score, s_stats, s_label = self.suppression_signal()
        g_score, g_data, g_label = self.geographic_asymmetry()

        weights = {"narrative": 0.25, "homogeneity": 0.20, "velocity": 0.20, "suppression": 0.20, "geographic": 0.15}
        scores = {
            "narrative": n_score,
            "homogeneity": h_score,
            "velocity": v_score,
            "suppression": s_score,
            "geographic": g_score,
        }
        overall = sum(weights[k] * scores[k] for k in scores)

        return {
            "overall_score": overall,
            "overall_verdict": self._overall_verdict(overall),
            "scores": scores,
            "narrative": {"score": n_score, "top_phrases": n_phrases, "label": n_label},
            "homogeneity": {"score": h_score, "top_sources": h_sources, "label": h_label},
            "velocity": {"score": v_score, "timeline_df": v_df, "label": v_label},
            "suppression": {"score": s_score, "stats": s_stats, "label": s_label},
            "geographic": {"score": g_score, "country_data": g_data, "label": g_label},
            "raw": {
                "gdelt_articles": self.gdelt_articles,
                "mc_stories": self.mc_stories,
                "timeline": self.combined_timeline,
            },
        }

    def _overall_verdict(self, score: float) -> Tuple[str, str, str]:
        if score >= 70:
            return (
                "PROPAGANDA / ACTIVE SUPPRESSION — HIGH CONFIDENCE",
                "Multiple high-confidence signals converge. Coverage of this topic is inconsistent with "
                "organic, independent journalism. The data strongly indicates a coordinated information "
                "operation, manufactured consensus, deliberate suppression, or some combination of all three.",
                "red",
            )
        if score >= 50:
            return (
                "STRONG INDICATORS — MULTIPLE ANOMALIES DETECTED",
                "Several significant anomalies detected across independent signals. This topic shows "
                "characteristics of coordinated narrative amplification and/or deliberate coverage "
                "restriction. The weight of evidence warrants serious scrutiny.",
                "orange",
            )
        if score >= 30:
            return (
                "MODERATE SIGNALS — WARRANTS INVESTIGATION",
                "Some anomalous patterns are present but not conclusive on their own. Coverage deviates "
                "from normal parameters in ways that deserve closer examination of sources, timing, and framing.",
                "yellow",
            )
        return (
            "NO SIGNIFICANT INDICATORS DETECTED",
            "Coverage patterns fall within normal parameters across all measured signals. "
            "No strong evidence of coordinated propaganda or active suppression for this topic "
            "in the specified period.",
            "green",
        )
