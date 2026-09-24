"""Figures Matplotlib (FR, palette déficients-couleurs, PNG + PDF 300 dpi)."""
from __future__ import annotations

from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats as sst

from common import ALGOS, ALGO_LABELS, PHASES, DELAYS, MEM_METRIC, CPU_METRICS, valid

C_ALGO = {"X25519": "#0072B2", "X25519MLKEM768": "#D55E00"}
C_PHASE = {
    "tcp_handshake_ms": "#CC79A7",
    "tls_handshake_ms": "#0072B2",
    "tls_to_app_ms": "#E69F00",
    "app_response_ms": "#009E73",
}
PHASE_SHORT = {
    "tcp_handshake_ms": "TCP (SYN\u2192SYN-ACK)",
    "tls_handshake_ms": "TLS (ClientHello\u2192Finished)",
    "tls_to_app_ms": "TLS\u2192requ\u00eate",
    "app_response_ms": "r\u00e9ponse serveur",
}

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "figure.dpi": 100,
})


def _save(fig: plt.Figure, out: Path, name: str) -> None:
    png = out / f"{name}.png"
    pdf = out / f"{name}.pdf"
    fig.savefig(png, dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(pdf, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[plots] {png.name} + {pdf.name}")


def fig1_violin(df: pd.DataFrame, out: Path) -> None:
    """e2e_ms par algorithme, un panneau par délai, pertes en abscisse."""
    v = valid(df)
    delays = sorted(v["egress_delay_ms"].unique().tolist())
    if not delays:
        print("[plots] fig1: aucune donnee valide")
        return
    fig, axes = plt.subplots(1, len(delays), figsize=(16, 4), sharey=True)
    if len(delays) == 1:
        axes = [axes]
    for ax, delay in zip(axes, delays):
        sub = v[v["egress_delay_ms"] == delay]
        losses = sorted(sub["egress_loss_pct"].unique().tolist())
        for algo in ALGOS:
            data = [sub[(sub["algorithm"] == algo) & (sub["egress_loss_pct"] == l)]["e2e_ms"].to_numpy()
                    for l in losses]
            if not data or all(len(x) == 0 for x in data):
                continue
            pos = [l + (0.15 if algo == ALGOS[0] else -0.15) for l in range(len(losses))]
            parts = ax.violinplot(
                data, positions=pos, widths=0.28, showextrema=False, showmeans=False, showmedians=True)
            for pc, c in zip(parts["bodies"], [C_ALGO[algo]] * len(losses)):
                pc.set_facecolor(c)
                pc.set_alpha(0.55)
            parts["cmedians"].set_color(C_ALGO[algo])
        ax.set_title(f"délai émis {delay} ms", fontsize=9)
        ax.set_xticks(range(len(losses)))
        ax.set_xticklabels([str(l) for l in losses])
        ax.tick_params(axis="x", labelsize=8)
        if ax is axes[0]:
            ax.set_ylabel("e2e_ms (ms)")
        ax.set_xlabel("perte (%)")
    handles = [plt.Line2D([0], [0], color=C_ALGO[a], lw=4, label=ALGO_LABELS[a]) for a in ALGOS]
    fig.legend(handles=list(reversed(handles)), loc="upper center", ncol=2, frameon=False,
               bbox_to_anchor=(0.5, 1.02))
    fig.subplots_adjust(top=0.88, wspace=0.12)
    _save(fig, out, "fig1_violin_e2e")


def fig2_delta(df: pd.DataFrame, tests: pd.DataFrame, out: Path) -> None:
    """Δ apparié hybride − classique sur e2e_ms, IC95, par cellule."""
    v = valid(df)
    t_e2e = tests[tests["metric"] == "e2e_ms"] if "metric" in tests.columns else tests
    sig_map = dict(zip(
        t_e2e[["egress_delay_ms", "egress_loss_pct"]].itertuples(index=False),
        t_e2e["p_t_fdr"] < 0.05 if "p_t_fdr" in t_e2e.columns else [False] * len(t_e2e)))
    rows = []
    for _, (delay, loss) in tests[["egress_delay_ms", "egress_loss_pct"]].drop_duplicates().iterrows():
        sub = v[(v["egress_delay_ms"] == delay) & (v["egress_loss_pct"] == loss)]
        p = sub.pivot_table(index="run_id", columns="algorithm", values="e2e_ms", aggfunc="first")
        d = p["X25519MLKEM768"] - p["X25519"]
        d = d.dropna().to_numpy()
        if d.size:
            m, sd = d.mean(), d.std(ddof=1)
            lo, hi = sst.t.interval(0.95, len(d) - 1, loc=m, scale=sd / np.sqrt(len(d)))
            rows.append(((delay, loss), f"{delay}/{loss}", m, lo, hi))
    x = [r[1] for r in rows]
    y = [r[2] for r in rows]
    err = np.array([(r[2] - r[3], r[4] - r[2]) for r in rows]).T
    colors = ["#D55E00" if sig_map.get(r[0], False) else "#BBBBBB" for r in rows]
    fig, ax = plt.subplots(figsize=(11, 4.4))
    ax.errorbar(x, y, yerr=err, fmt="none", ecolor="#444444", capsize=3, zorder=1)
    ax.scatter(x, y, c=colors, s=45, zorder=2, edgecolor="#222222", linewidth=0.5)
    ax.axhline(0, color="#333333", lw=1)
    ax.set_xlabel("condition délai(ms)/perte(%)")
    ax.set_ylabel("Δ e2e_ms (hybride − classique)")
    ax.set_title("Différence appariée de temps de connexion, moyenne ± IC95 %", fontsize=10)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color="#D55E00", label="significatif (FDR)"),
                       Patch(color="#BBBBBB", label="non significatif")], frameon=False, loc="best")
    fig.tight_layout()
    _save(fig, out, "fig2_delta_apparie")


def fig3_delai(df: pd.DataFrame, out: Path) -> None:
    """e2e_ms vs délai (perte=0), moyenne ± IC95 + référence théorique 2D+c."""
    v = valid(df)
    v0 = v[v["egress_loss_pct"] == 0]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for algo in ALGOS:
        g = v0[v0["algorithm"] == algo]
        dd = [d for d in DELAYS if g[g["egress_delay_ms"] == d]["e2e_ms"].size >= 2]
        if not dd:
            continue
        means, los, his = [], [], []
        for d in dd:
            s = g[g["egress_delay_ms"] == d]["e2e_ms"]
            m, sd, n = s.mean(), s.std(ddof=1), s.size
            se = sd / np.sqrt(n)
            lo, hi = sst.t.interval(0.95, n - 1, loc=m, scale=se)
            means.append(m); los.append(lo); his.append(hi)
        c0 = means[0]
        xx = np.array(dd, dtype=float)
        ax.errorbar(dd, means, yerr=[np.subtract(means, los), np.subtract(his, means)],
                    marker="o", capsize=3, color=C_ALGO[algo], label=ALGO_LABELS[algo])
        ax.plot(xx, 2 * xx + c0, ls="--", color=C_ALGO[algo], alpha=0.55,
                label=f"référence 2·D + {c0:.1f} ms")
    ax.set_xlabel("délai émis unidirectionnel D (ms)")
    ax.set_ylabel("e2e_ms (moyenne ± IC95 %)")
    ax.set_title("Temps de connexion de bout en bout vs délai (perte = 0 %)")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    _save(fig, out, "fig3_delai_e2e")


def fig4_perte(df: pd.DataFrame, out: Path) -> None:
    """e2e_ms vs perte pour délai = 100 ms (panneau principal) et 50 ms."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
    for ax, delay in zip(axes, [100, 50]):
        sub = valid(df)[(valid(df)["egress_delay_ms"] == delay)]
        for algo in ALGOS:
            g = sub[sub["algorithm"] == algo]
            losses = sorted(g["egress_loss_pct"].unique().tolist())
            means, los, his = [], [], []
            for l in losses:
                s = g[g["egress_loss_pct"] == l]["e2e_ms"]
                m, sd, n = s.mean(), s.std(ddof=1), s.size
                se = sd / np.sqrt(n)
                lo, hi = sst.t.interval(0.95, n - 1, loc=m, scale=se)
                means.append(m); los.append(lo); his.append(hi)
            ax.errorbar(losses, means, yerr=[np.subtract(means, los), np.subtract(his, means)],
                        marker="o", capsize=3, color=C_ALGO[algo], label=ALGO_LABELS[algo])
        ax.set_title(f"délai émis {delay} ms")
        ax.set_xlabel("perte (%)")
        if ax is axes[0]:
            ax.set_ylabel("e2e_ms (moyenne ± IC95 %)")
    fig.suptitle("Temps de connexion vs perte")
    fig.subplots_adjust(top=0.86, wspace=0.14)
    handles = [plt.Line2D([0], [0], color=C_ALGO[a], lw=2, label=ALGO_LABELS[a]) for a in ALGOS]
    fig.legend(handles=list(reversed(handles)), loc="upper center", ncol=2, frameon=False,
               bbox_to_anchor=(0.5, 0.95))
    _save(fig, out, "fig4_perte_e2e")


def fig5_phases(df: pd.DataFrame, out: Path) -> None:
    """Répartition temporelle par phase pour 3 conditions, empilé par algorithme."""
    v = valid(df)
    targets = [(0, 0), (100, 0), (100, 10)]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    x, colors, labels = 0, [], []
    for i, (delay, loss) in enumerate(targets):
        for algo in ALGOS:
            g = v[(v["egress_delay_ms"] == delay) & (v["egress_loss_pct"] == loss)
                  & (v["algorithm"] == algo)]
            cum = 0.0
            for ph in PHASES:
                val = float(g[ph].mean())
                if val > 0:
                    ax.bar(x, val, bottom=cum, color=C_PHASE[ph], edgecolor="white", linewidth=0.4)
                    cum += val
            colors.append([])
            labels.append(f"{'hybride' if algo == ALGOS[1] else 'classique'} d{delay}/l{loss}")
            x += 1
    ax.set_xticks(range(6))
    ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8)
    handles = [plt.Rectangle((0, 0), 1, 1, color=C_PHASE[p], label=PHASE_SHORT[p]) for p in PHASES]
    ax.legend(handles=handles, frameon=False, loc="upper left", fontsize=8)
    ax.set_ylabel("durée moyenne (ms)")
    ax.set_title("Décomposition temporelle par phase des échanges TLS 1.3")
    fig.tight_layout()
    _save(fig, out, "fig5_phases")


def fig6_ecdf(df: pd.DataFrame, out: Path) -> None:
    """Distribution de tls_handshake_ms à d0/l0 : signature crypto de l'algorithme."""
    v = valid(df)
    sub = v[(v["egress_delay_ms"] == 0) & (v["egress_loss_pct"] == 0)]
    if not len(sub):
        print("[plots] fig6: aucune donnee a 0/0")
        return
    n_cla = int(len(sub[sub["algorithm"] == ALGOS[0]]))
    n_hye = int(len(sub[sub["algorithm"] == ALGOS[1]]))
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    for algo in ALGOS:
        s = np.sort(sub[sub["algorithm"] == algo]["tls_handshake_ms"].to_numpy())
        ecdf = np.arange(1, s.size + 1) / s.size
        ax.step(s, ecdf, where="post", color=C_ALGO[algo], lw=1.8, label=ALGO_LABELS[algo])
        ax.axvline(np.median(s), color=C_ALGO[algo], ls=":", alpha=0.7)
    ax.set_xlabel("tls_handshake_ms (ClientHello → Finished serveur)")
    ax.set_ylabel("ECDF")
    ax.set_title(f"Durée du handshake TLS 1.3 à délai 0 / perte 0 % (n = {n_cla}/{n_hye})")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    _save(fig, out, "fig6_ecdf_tls_handshake")


def fig7_sanity(df: pd.DataFrame, out: Path) -> None:
    """Validation : tls_to_app ≈ D (pente 1) et e2e ≈ 2D + c (pente 2)."""
    v = valid(df)
    v0 = v[v["egress_loss_pct"] == 0]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    for algo in ALGOS:
        g = v0[v0["algorithm"] == algo]
        dd = sorted(g["egress_delay_ms"].unique().tolist())
        if not dd:
            continue
        ms = [g[g["egress_delay_ms"] == d]["tls_to_app_ms"].mean() for d in dd]
        es = [g[g["egress_delay_ms"] == d]["e2e_ms"].mean() for d in dd]
        axes[0].plot(dd, ms, marker="o", color=C_ALGO[algo], label=ALGO_LABELS[algo])
        axes[1].plot(dd, es, marker="o", color=C_ALGO[algo], label=ALGO_LABELS[algo])
    axes[0].plot(DELAYS, DELAYS, ls="--", color="#333333", lw=1, label="référence D")
    axes[1].plot(DELAYS, [2 * d + 6.0 for d in DELAYS], ls="--", color="#333333", lw=1,
                 label="référence 2D + 6 ms")
    axes[0].set_title("tls_to_app_ms vs D (pente ≈ 1)")
    axes[1].set_title("e2e_ms vs D (pente ≈ 2)")
    for ax in axes:
        ax.set_xlabel("délai émis D (ms)")
        ax.legend(frameon=False, fontsize=8)
    axes[0].set_ylabel("moyenne (ms)")
    fig.suptitle("Étalonnage du harnais (netem unidirectionnel)")
    fig.subplots_adjust(top=0.84, wspace=0.2)
    _save(fig, out, "fig7_sanity")


def fig8_dispersion(df: pd.DataFrame, out: Path) -> None:
    """Hetereoscedasticite : ecart-type vs moyenne de e2e_ms par cellule."""
    v = valid(df)
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    for (algo, delay, loss), g in v.groupby(["algorithm", "egress_delay_ms", "egress_loss_pct"]):
        m, sd = g["e2e_ms"].mean(), g["e2e_ms"].std(ddof=1)
        ax.scatter(m, sd, color=C_ALGO[algo], s=34, zorder=2, edgecolor="#222222", linewidth=0.4)
        ax.annotate(f"{delay}/{loss}", (m, sd), textcoords="offset points", xytext=(4, 4), fontsize=6)
    handles = [plt.Line2D([0], [0], marker="o", color="w", mfc=C_ALGO[a], mec="#222222",
                          label=ALGO_LABELS[a], ms=7, lw=0) for a in ALGOS]
    ax.legend(handles=handles, frameon=False, loc="best")
    ax.set_xlabel("moyenne e2e_ms par cellule")
    ax.set_ylabel("ecart-type e2e_ms par cellule")
    ax.set_title("Dispersion vs moyenne (conditions etiquetees delai/perte)")
    fig.tight_layout()
    _save(fig, out, "fig8_dispersion")


def fig9_memoire(df: pd.DataFrame, out: Path) -> None:
    """Pic RSS client (MaxRSS) par algorithme — boites a moustaches groupees par condition."""
    v = valid(df)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=False)
    # Left panel: MaxRSS by algo across all conditions
    ax = axes[0]
    for i, algo in enumerate(ALGOS):
        data = v[v["algorithm"] == algo][MEM_METRIC].dropna().to_numpy()
        bp = ax.boxplot(data, positions=[i], widths=0.5, patch_artist=True,
                        boxprops=dict(facecolor=C_ALGO[algo], alpha=0.55),
                        medianprops=dict(color=C_ALGO[algo], linewidth=1.8),
                        whiskerprops=dict(color=C_ALGO[algo]),
                        capprops=dict(color=C_ALGO[algo]),
                        flierprops=dict(marker=".", markersize=3, markerfacecolor=C_ALGO[algo], alpha=0.5))
    ax.set_xticks(range(len(ALGOS)))
    ax.set_xticklabels([ALGO_LABELS[a] for a in ALGOS], fontsize=8)
    ax.set_ylabel("client_maxrss_kb (Ko)")
    ax.set_title("Pic RSS du processus openssl s_client\n(toutes conditions)")
    ax.grid(axis="y", alpha=0.3)
    ax.grid(axis="x", visible=False)
    # Right panel: MaxRSS by condition (delay x loss)
    ax = axes[1]
    xtick_labels = []
    for ci, (delay, loss) in enumerate(v[["egress_delay_ms", "egress_loss_pct"]].drop_duplicates()
                                       .sort_values(["egress_delay_ms", "egress_loss_pct"]).itertuples(index=False)):
        sub = v[(v["egress_delay_ms"] == delay) & (v["egress_loss_pct"] == loss)]
        for ai, algo in enumerate(ALGOS):
            data = sub[sub["algorithm"] == algo][MEM_METRIC].dropna().to_numpy()
            if data.size == 0:
                continue
            pos = ci * 2 + ai
            bp = ax.boxplot(data, positions=[pos], widths=0.7, patch_artist=True,
                            boxprops=dict(facecolor=C_ALGO[algo], alpha=0.55),
                            medianprops=dict(color=C_ALGO[algo], linewidth=1.8),
                            whiskerprops=dict(color=C_ALGO[algo]),
                            capprops=dict(color=C_ALGO[algo]),
                            flierprops=dict(marker=".", markersize=3, markerfacecolor=C_ALGO[algo], alpha=0.5))
        xtick_labels.append(f"{delay}/{loss}")
    ax.set_xticks([ci * 2 + 0.5 for ci in range(len(xtick_labels))])
    ax.set_xticklabels(xtick_labels, fontsize=7, rotation=30, ha="right")
    ax.set_xlabel("condition delai(ms)/perte(%)")
    ax.set_ylabel("client_maxrss_kb (Ko)")
    ax.set_title("Pic RSS par condition")
    ax.grid(axis="y", alpha=0.3)
    ax.grid(axis="x", visible=False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=C_ALGO[a], alpha=0.55, label=ALGO_LABELS[a]) for a in ALGOS]
    fig.legend(handles=handles, loc="upper center", ncol=2, frameon=False,
               bbox_to_anchor=(0.5, 1.02))
    fig.suptitle("Consommation memoire cote client (pic RSS)", fontsize=11, y=1.04)
    fig.subplots_adjust(top=0.88, wspace=0.35)
    _save(fig, out, "fig9_memoire")


def fig10_delta_memoire(df: pd.DataFrame, tests: pd.DataFrame, out: Path) -> None:
    """Delta apparie hybride - classique sur client_maxrss_kb, IC95, par condition."""
    v = valid(df)
    t_mem = tests[tests["metric"] == MEM_METRIC] if "metric" in tests.columns else pd.DataFrame()
    sig_map = {}
    if len(t_mem):
        sig_map = dict(zip(
            t_mem[["egress_delay_ms", "egress_loss_pct"]].itertuples(index=False),
            t_mem["p_t_fdr"] < 0.05 if "p_t_fdr" in t_mem.columns else [False] * len(t_mem)))
    rows = []
    for _, (delay, loss) in v[["egress_delay_ms", "egress_loss_pct"]].drop_duplicates().iterrows():
        sub = v[(v["egress_delay_ms"] == delay) & (v["egress_loss_pct"] == loss)]
        p = sub.pivot_table(index="run_id", columns="algorithm", values=MEM_METRIC, aggfunc="first")
        if "X25519" not in p.columns or "X25519MLKEM768" not in p.columns:
            continue
        d = p["X25519MLKEM768"] - p["X25519"]
        d = d.dropna().to_numpy()
        if d.size:
            m, sd = d.mean(), d.std(ddof=1)
            lo, hi = sst.t.interval(0.95, len(d) - 1, loc=m, scale=sd / np.sqrt(len(d)))
            rows.append(((delay, loss), f"{delay}/{loss}", m, lo, hi))
    if not rows:
        print("[plots] fig10: aucune donnee pour delta memoire")
        return
    x = [r[1] for r in rows]
    y = [r[2] for r in rows]
    err = np.array([(r[2] - r[3], r[4] - r[2]) for r in rows]).T
    colors = ["#D55E00" if sig_map.get(r[0], False) else "#BBBBBB" for r in rows]
    fig, ax = plt.subplots(figsize=(11, 4.4))
    ax.errorbar(x, y, yerr=err, fmt="none", ecolor="#444444", capsize=3, zorder=1)
    ax.scatter(x, y, c=colors, s=45, zorder=2, edgecolor="#222222", linewidth=0.5)
    ax.axhline(0, color="#333333", lw=1)
    ax.set_xlabel("condition delai(ms)/perte(%)")
    ax.set_ylabel("Delta client_maxrss_kb (hybride - classique)")
    ax.set_title("Difference appariee de memoire client, moyenne +/- IC95 %", fontsize=10)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color="#D55E00", label="significatif (FDR)"),
                       Patch(color="#BBBBBB", label="non significatif")], frameon=False, loc="best")
    fig.tight_layout()
    _save(fig, out, "fig10_delta_memoire")


def run(df: pd.DataFrame, tests: pd.DataFrame, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    fig1_violin(df, out)
    fig2_delta(df, tests, out)
    fig3_delai(df, out)
    fig4_perte(df, out)
    fig5_phases(df, out)
    fig6_ecdf(df, out)
    fig7_sanity(df, out)
    fig8_dispersion(df, out)
    if MEM_METRIC in df.columns:
        fig9_memoire(df, out)
        fig10_delta_memoire(df, tests, out)
    else:
        print("[plots] metriques ressource absentes, fig9/fig10 ignorees")