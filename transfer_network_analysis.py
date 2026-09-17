"""
台大 轉系 / 雙主修 / 輔系 流向圖：只需要 ntu_transfer_double_minor.csv

Repo：https://github.com/LaipoHsun/Directed-Network-Graph-Double-Majors-Minors-and-Transfers-at-NTU
網頁：https://laipohsun.github.io/Directed-Network-Graph-Double-Majors-Minors-and-Transfers-at-NTU/

輸出（output/）：
  network_{全部,轉系,雙主修,輔系}_spring.png   有向網路圖（依社群分區的力導向佈局）
  college_flow_{全部,轉系,雙主修,輔系}.png     學院間流向熱力圖

用法：
    python transfer_network_analysis.py
    python transfer_network_analysis.py --csv 路徑/ntu_transfer_double_minor.csv --admitted-only
"""
import argparse
import re
from pathlib import Path

import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from matplotlib.colors import to_rgb
from matplotlib.patches import Circle
from scipy.optimize import linear_sum_assignment

plt.rcParams["font.sans-serif"] = ["Heiti TC", "PingFang TC", "Hiragino Sans TC", "Microsoft JhengHei",
                                   "Noto Sans CJK TC", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

HERE = Path(__file__).resolve().parent
CSV_NAME = "ntu_transfer_double_minor.csv"
TYPES = ["轉系", "雙主修", "輔系"]
SEED = 42

# ---- 系所 -> 學院（節點顏色與熱力圖順序）----
COLLEGE_OF = {
    "文學院": ["中文系", "外文系", "歷史系", "哲學系", "人類系", "圖資系", "日文系", "戲劇系"],
    "理學院": ["數學系", "物理系", "化學系", "地質系", "地理系", "大氣系", "心理系"],
    "社科院": ["政治系", "經濟系", "社會系", "社工系", "社科院學士學位學程"],
    "醫學院/公衛": ["醫學系", "牙醫系", "藥學系", "醫技系", "護理系", "物治系", "職治系", "公衛系"],
    "工學院": ["土木系", "機械系", "化工系", "工海系", "材料系", "醫工系"],
    "生農學院": ["農藝系", "生工系", "農化系", "森林環資系", "動科系", "畜產系", "農經系", "園藝系",
              "獸醫系", "生傳系", "生機系", "昆蟲系", "植微系", "農推系", "生農學院學士學位學程"],
    "管理學院": ["工管系", "會計系", "財金系", "國企系", "資管系"],
    "電資學院": ["電機系", "資工系"],
    "法律學院": ["法律系"],
    "生科院": ["生科系", "生技系", "生化系"],
    "其他學程": ["創新領域學士學位學程", "校學士學位學程"],
}
DEPT2COLLEGE = {d: c for c, ds in COLLEGE_OF.items() for d in ds}
COLLEGE_ORDER = list(COLLEGE_OF)
COLLEGE_COLOR = {c: plt.get_cmap("tab20").colors[i * 2 % 20] for i, c in enumerate(COLLEGE_ORDER)}


def base_dept(name):
    """外文系文學組 -> 外文系；工管系企管組 -> 工管系"""
    return name if pd.isna(name) else re.sub(r"系.+組$", "系", name)


def college(dept):
    return DEPT2COLLEGE.get(base_dept(dept), "其他學程")


def find_csv(arg):
    if arg:
        return Path(arg)
    for p in [HERE / CSV_NAME, HERE / "data" / CSV_NAME, Path.cwd() / CSV_NAME, Path.cwd() / "data" / CSV_NAME]:
        if p.exists():
            return p
    raise FileNotFoundError(f"找不到 {CSV_NAME}，請放在程式旁邊或 data/ 底下，或用 --csv 指定")


def load(csv, merge_groups=True):
    df = pd.read_csv(csv, encoding="utf-8-sig")
    df["admitted_bool"] = df["admitted"].eq("是")
    if merge_groups:
        df["origin_dept"] = df["origin_dept"].map(base_dept)
        df["target_dept"] = df["target_dept"].map(base_dept)
    return df


# =========================================================================
# 網路
# =========================================================================
def build_graph(df):
    e = (df.dropna(subset=["origin_dept", "target_dept"])
           .query("origin_dept != target_dept")
           .groupby(["origin_dept", "target_dept"]).size())
    G = nx.DiGraph()
    for (o, t), w in e.items():
        G.add_edge(o, t, weight=int(w))
    return G


def undirected(G):
    """A→B 與 B→A 合併成一條無向邊，權重相加"""
    U = nx.Graph()
    U.add_nodes_from(G.nodes)
    for u, v, d in G.edges(data=True):
        w = U.get_edge_data(u, v, {"weight": 0})["weight"]
        U.add_edge(u, v, weight=w + d["weight"])
    return U


def community_layout(H, communities):
    """
    解決「全部」網路擠成一團的問題：
    1. 每個社群自己做 Kamada-Kawai，再平均鋪滿社群圓（見 spread_in_circle）
    2. 以社群為單位做力導向（社群間流量越大越靠近），再把重疊的社群推開
    """
    U = undirected(H)
    comm_of = {n: i for i, c in enumerate(communities) for n in c}
    radius = [2.6 * np.sqrt(len(c)) + 1.0 for c in communities]

    # 社群之間的超級圖
    S = nx.Graph()
    S.add_nodes_from(range(len(communities)))
    for u, v, d in U.edges(data=True):
        a, b = comm_of[u], comm_of[v]
        if a != b:
            S.add_edge(a, b, weight=S.get_edge_data(a, b, {"weight": 0})["weight"] + d["weight"])
    for _, _, d in S.edges(data=True):
        d["weight"] = np.log1p(d["weight"])
    centers = nx.spring_layout(S, weight="weight", seed=SEED, k=2.0, iterations=300, scale=len(communities))
    centers = {i: np.array(p, dtype=float) for i, p in centers.items()}

    # 推開重疊的社群圓
    gap = 3.0  # 社群圓之間留白（也留位置給社群標題）
    for _ in range(500):
        moved = False
        for a in range(len(communities)):
            for b in range(a + 1, len(communities)):
                d = centers[b] - centers[a]
                dist = np.linalg.norm(d) or 1e-6
                need = radius[a] + radius[b] + 0.5 + gap
                if dist < need:
                    push = (need - dist) / 2 * d / dist
                    centers[a] -= push
                    centers[b] += push
                    moved = True
        if not moved:
            break

    pos = {}
    for i, c in enumerate(communities):
        sub = U.subgraph(c)
        if len(c) == 1:
            local = {next(iter(c)): np.zeros(2)}
        elif len(c) == 2:
            a, b = sorted(c)
            local = {a: np.array([-1.0, 0]), b: np.array([1.0, 0])}
        else:
            # 用「跳數」距離排，節點分布較均勻（加權版本會讓大流量的系黏在一起）
            # 過濾後社群內可能斷成幾塊（例如只連到別的社群的系），接到一個虛擬中心，避免被甩到很遠
            sub = nx.Graph(sub)
            comps = list(nx.connected_components(sub))
            if len(comps) > 1:
                for comp in comps:
                    sub.add_edge("__hub__", max(comp, key=sub.degree))
            local = nx.kamada_kawai_layout(sub, weight=None)
            local.pop("__hub__", None)
            local = {n: np.array(p) for n, p in local.items()}
        pos.update(spread_in_circle(local, centers[i], radius[i] * 0.9))
    return pos, centers, radius


def spread_in_circle(local, center, r_in):
    """
    讓社群內節點間距盡量大且平均：
    在圓內產生均勻分布的向日葵點陣（每個點佔同樣面積），
    再用匈牙利演算法把 Kamada-Kawai 的位置一對一指派到最近的點，
    保留原本誰靠近誰的結構，但不會有節點擠在一起。
    """
    names = list(local)
    n = len(names)
    if n == 1:
        return {names[0]: np.array(center, dtype=float)}
    k = np.arange(n)
    golden = np.pi * (3 - np.sqrt(5))
    rr = r_in * np.sqrt((k + 0.5) / n)
    slots = np.c_[rr * np.cos(k * golden), rr * np.sin(k * golden)]

    arr = np.array([local[m] for m in names], dtype=float)
    arr -= arr.mean(axis=0)
    arr *= r_in / (np.linalg.norm(arr, axis=1).max() or 1)
    cost = ((arr[:, None, :] - slots[None, :, :]) ** 2).sum(axis=2)
    rows, cols = linear_sum_assignment(cost)
    return {names[r]: np.asarray(center) + slots[c] for r, c in zip(rows, cols)}


def draw_network(G, title, path):
    """畫出所有流向（不設人次門檻），標題只有類型名稱，不畫 legend"""
    H = G
    if H.number_of_edges() == 0:
        print(f"  [skip] {title}: 沒有流向")
        return

    communities = nx.community.louvain_communities(undirected(G), weight="weight", seed=SEED, resolution=1.0)
    communities = sorted(communities, key=len, reverse=True)
    comm_of = {n: i for i, c in enumerate(communities) for n in c}
    pos, centers, radius = community_layout(H, communities)

    instr = dict(H.in_degree(weight="weight"))
    nodes = list(H.nodes)
    sizes = [80 + 60 * np.sqrt(instr.get(n, 0)) for n in nodes]
    fig, ax = plt.subplots(figsize=(22, 22))

    # 社群底色與名稱（以流入最多的系命名）
    for i, c in enumerate(communities):
        ax.add_patch(Circle(centers[i], radius[i] + 0.25, color="#8a9a96", alpha=0.08, zorder=0, lw=0))
        top = sorted(c, key=lambda n: -instr.get(n, 0))[:2]
        if len(c) >= 3:
            ax.text(centers[i][0], centers[i][1] + radius[i] + 0.38, f"社群 {i + 1}｜{'、'.join(top)}",
                    ha="center", va="bottom", fontsize=14, color="#4a5754", fontweight="bold", zorder=5)

    wmax = max(d["weight"] for *_, d in H.edges(data=True))
    # 邊很多，用 sqrt 壓縮線寬；只有 1 人次的線更淡，讓主要流向浮出來
    width = lambda d: 0.4 + 5.0 * np.sqrt((d["weight"] - 1) / max(wmax - 1, 1))
    fade = lambda d: min(0.85, 0.18 + 0.12 * d["weight"])
    rgba = lambda color, a: (*to_rgb(color), a)
    inter = [(u, v, d) for u, v, d in H.edges(data=True) if comm_of[u] != comm_of[v]]
    intra = [(u, v, d) for u, v, d in H.edges(data=True) if comm_of[u] == comm_of[v]]

    # 社群之間的邊：灰色，放在底層
    nx.draw_networkx_edges(H, pos, edgelist=[(u, v) for u, v, _ in inter], ax=ax,
                           width=[width(d) * 0.7 for *_, d in inter],
                           edge_color=[rgba("#7d8a87", fade(d) * 0.45) for *_, d in inter],
                           arrows=True, arrowstyle="-|>", arrowsize=9, connectionstyle="arc3,rad=0.08",
                           nodelist=nodes, node_size=sizes)
    # 社群內部的邊：用原系學院的顏色
    nx.draw_networkx_edges(H, pos, edgelist=[(u, v) for u, v, _ in intra], ax=ax,
                           width=[width(d) for *_, d in intra],
                           edge_color=[rgba(COLLEGE_COLOR[college(u)], fade(d)) for u, _, d in intra],
                           arrows=True, arrowstyle="-|>", arrowsize=13, connectionstyle="arc3,rad=0.15",
                           nodelist=nodes, node_size=sizes)

    nx.draw_networkx_nodes(H, pos, nodelist=nodes, ax=ax, node_size=sizes,
                           node_color=[COLLEGE_COLOR[college(n)] for n in nodes],
                           edgecolors="white", linewidths=1.5)
    for n, size in zip(nodes, sizes):
        x, y = pos[n]
        offset = 0.07 + np.sqrt(size) / 900  # 標籤放在節點下方，避免蓋住圓
        ax.text(x, y - offset, n, ha="center", va="top", fontsize=12.5, zorder=6,
                path_effects=[pe.withStroke(linewidth=3.5, foreground="white")])

    ax.set_title(title, fontsize=26, fontweight="bold")
    ax.set_aspect("equal")
    ax.autoscale()
    ax.margins(0.06)
    ax.axis("off")
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  saved {path}  （{len(nodes)} 系, {H.number_of_edges()} 條邊, {len(communities)} 個社群）")


# =========================================================================
# 學院流向熱力圖
# =========================================================================
def draw_college_flow(df, title, path):
    d = df.dropna(subset=["origin_dept"])
    mat = (pd.crosstab(d["origin_dept"].map(college), d["target_dept"].map(college))
             .reindex(index=COLLEGE_ORDER, columns=COLLEGE_ORDER, fill_value=0))
    fig, ax = plt.subplots(figsize=(11, 9.5))
    im = ax.imshow(np.log1p(mat.values), cmap="Blues")
    ax.set_xticks(range(len(mat.columns)), mat.columns, rotation=45, ha="right", fontsize=12)
    ax.set_yticks(range(len(mat.index)), mat.index, fontsize=12)
    vmax = np.log1p(mat.values).max() or 1
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            v = mat.iat[i, j]
            if v:
                ax.text(j, i, v, ha="center", va="center", fontsize=10,
                        color="white" if np.log1p(v) > 0.6 * vmax else "black")
    ax.set_xlabel("目標學院", fontsize=13)
    ax.set_ylabel("原學院", fontsize=13)
    ax.set_title(title, fontsize=15)
    fig.colorbar(im, ax=ax, shrink=0.7, label="log(1 + 人次)")
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  saved {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help=f"{CSV_NAME} 的路徑（預設自動尋找）")
    ap.add_argument("--out", default=str(HERE / "output"), help="輸出資料夾")
    ap.add_argument("--no-merge-groups", action="store_true", help="不要把『XX系YY組』併回『XX系』")
    ap.add_argument("--admitted-only", action="store_true", help="只用錄取者")
    args = ap.parse_args()

    csv = find_csv(args.csv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    df = load(csv, merge_groups=not args.no_merge_groups)
    if args.admitted_only:
        df = df[df["admitted_bool"]]
    tag = "錄取者" if args.admitted_only else "所有申請"
    print(f"讀取 {csv}（{len(df)} 筆）")

    subsets = {"全部": df, **{ty: df[df["type"] == ty] for ty in TYPES}}
    for name, sub in subsets.items():
        draw_network(build_graph(sub), name, out / f"network_{name}_spring.png")
        draw_college_flow(sub, f"學院間流向（{name}，{tag}）", out / f"college_flow_{name}.png")


if __name__ == "__main__":
    main()
