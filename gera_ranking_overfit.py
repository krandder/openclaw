#!/usr/bin/env python3
import os
import csv
import psycopg2
import numpy as np
from collections import defaultdict

# ===== Config =====
DB_HOST = os.getenv("DB_HOST", "177.154.180.250")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "gmro_m2")
DB_USER = os.getenv("DB_USER", "kelvinbot")
DB_PASS = os.getenv("DB_PASS", "eeH1eek0")

UNIV = 130
BASE_LIMIT = 500
MIN_NEIGHBORS = 8
OUT_CSV = "scenario_rank_less_overfit_filtered_params.tsv"

# Filtro para cenários base
PNL_MIN = 4000
PNLDD_MIN = 4.0

# Filtro de transições permitido no ranking:
# contexts_n > 400 e mean_abs_delta_pnldd < 0.5
MIN_CONTEXTS = 400
MAX_MEAN_ABS_DELTA_PNLDD = 0.5

# Cobertura mínima exigida das transições comuns entre todos os bases
# proporção = len(common_allowed) / len(allowed)
# 1.0 => exige 100% (sem opção de cobertura parcial)
MIN_COMMON_ALLOWED_RATIO = 1.0

# Diagnóstico: transições quase completas entre os bases (para orientar preenchimento de cenários)
TOP_NEAR_COMPLETE_TRANSITIONS = 30
NEAR_COMPLETE_MIN_RATIO = 0.90
OUT_TRANSITIONS_COVERAGE_TSV = "transitions_coverage_required_for_all_bases.tsv"


def parse_parametros_str(pstr: str):
    d = {}
    for tok in pstr.split("|"):
        if "=" not in tok:
            continue
        a, b = tok.split("=", 1)
        try:
            d[int(a)] = int(b)
        except Exception:
            pass
    return d


def main():
    conn = psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASS,
    )
    cur = conn.cursor()

    # Reconsulta total do banco (sem cache local)
    cur.execute(
        """
        SELECT
            c.id,
            c.numero,
            c.parametros_str,
            c.pnl::double precision AS pnl,
            c.sharpe::double precision AS sharpe,
            c.drawdown::double precision AS drawdown,
            (c.pnl::double precision / NULLIF(c.drawdown::double precision, 0)) AS pnl_dd
        FROM m2_cenarios c
        WHERE c.iduniverso = %s
          AND c.parametros_str IS NOT NULL
          AND c.pnl IS NOT NULL
          AND c.drawdown IS NOT NULL
          AND c.drawdown > 0
        """,
        (UNIV,),
    )
    rows = cur.fetchall()

    # Dicionário id de parâmetro -> descrição legível
    cur.execute("SELECT id::int, parametro FROM m2_parametros")
    param_name = {int(pid): (name if name is not None else "") for pid, name in cur.fetchall()}

    cur.close()
    conn.close()

    # Parse + coleta de parâmetros
    sc = []
    all_pids = set()
    for sid, numero, pstr, pnl, sharpe, dd, pdd in rows:
        d = parse_parametros_str(pstr)
        if not d:
            continue
        all_pids.update(d.keys())
        sc.append((sid, int(numero), float(pnl), sharpe, float(dd), float(pdd), d))

    pids = sorted(all_pids)
    if not pids:
        raise RuntimeError("Nenhum parâmetro encontrado.")

    # Domínio e adjacência por parâmetro
    vals_by_pid = defaultdict(set)
    for *_, d in sc:
        for pid, val in d.items():
            vals_by_pid[pid].add(val)

    adj_by_pid = {}
    for pid in pids:
        arr = sorted(vals_by_pid[pid])
        m = {}
        for i, v in enumerate(arr):
            lo = arr[i - 1] if i > 0 else None
            up = arr[i + 1] if i + 1 < len(arr) else None
            m[v] = (lo, up)
        adj_by_pid[pid] = m

    # Vetor completo -> média de pnl_dd (deduplica cenários idênticos em parâmetros)
    vec_vals_pdd = defaultdict(list)
    for _, _, _, _, _, pdd, d in sc:
        vec = tuple(d.get(pid, None) for pid in pids)
        if None in vec:
            continue
        vec_vals_pdd[vec].append(pdd)

    vec_pdd = {vec: (sum(vs) / len(vs)) for vec, vs in vec_vals_pdd.items()}

    # Estatísticas de transição (um parâmetro adjacente)
    # key = (pid, vmin, vmax) -> [sum_abs_delta_pnldd, n]
    trans = defaultdict(lambda: [0.0, 0])

    for vec, base_pdd in vec_pdd.items():
        L = list(vec)
        for j, pid in enumerate(pids):
            bv = L[j]
            lo, up = adj_by_pid[pid].get(bv, (None, None))
            for nv in (lo, up):
                if nv is None:
                    continue
                L[j] = nv
                npdd = vec_pdd.get(tuple(L))
                if npdd is not None:
                    v1, v2 = (bv, nv) if bv < nv else (nv, bv)
                    k = (pid, v1, v2)
                    trans[k][0] += abs(npdd - base_pdd)
                    trans[k][1] += 1
            L[j] = bv

    # Conjunto permitido para compor vizinhança
    allowed = set()
    for k, (sabs, n) in trans.items():
        mean_abs = sabs / n
        if n > MIN_CONTEXTS and mean_abs < MAX_MEAN_ABS_DELTA_PNLDD:
            allowed.add(k)

    # Matriz por cenário
    nums, pnls, sharpes, dds, M = [], [], [], [], []
    for _, numero, pnl, sharpe, dd, _, d in sc:
        vec = tuple(d.get(pid, None) for pid in pids)
        if None in vec:
            continue
        nums.append(numero)
        pnls.append(float(pnl))
        sharpes.append(None if sharpe is None else float(sharpe))
        dds.append(float(dd))
        M.append(vec)

    nums = np.array(nums, dtype=np.int64)
    pnls = np.array(pnls, dtype=np.float64)
    dds = np.array(dds, dtype=np.float64)
    M = np.array(M, dtype=np.int64)

    # Bases: top PnL, filtradas por PNL_MIN e PNLDD_MIN
    pnldd = pnls / dds
    base_candidates = np.where((pnls > PNL_MIN) & (pnldd > PNLDD_MIN))[0]
    base_idx = base_candidates[np.argsort(-pnls[base_candidates])][:BASE_LIMIT]
    all_idx = np.arange(len(nums))

    if len(base_idx) == 0:
        raise RuntimeError("Nenhum cenário base atende aos filtros PNL_MIN e PNLDD_MIN.")

    # Passo prévio: transições permitidas que existem para TODOS os cenários base
    # (interseção entre o conjunto global 'allowed' e as transições adjacentes de cada base)
    common_allowed = set(allowed)

    # Cobertura de cada transição 'allowed' ao longo dos bases
    # transition_support[k] = em quantos bases a transição k está presente
    transition_support = {k: 0 for k in allowed}
    # Lista de bases (numero) onde a transição NÃO está presente
    transition_missing_bases = {k: [] for k in allowed}

    for ri in base_idx:
        bvec = M[ri]
        base_trans = set()
        for j, pid in enumerate(pids):
            bv = int(bvec[j])
            lo, up = adj_by_pid[pid].get(bv, (None, None))
            for nv in (lo, up):
                if nv is None:
                    continue
                v1, v2 = (bv, int(nv)) if bv < int(nv) else (int(nv), bv)
                base_trans.add((pid, v1, v2))

        # interseção global
        common_allowed &= base_trans

        # suporte por transição (somente as globalmente aprovadas)
        present_allowed = (base_trans & allowed)
        for k in present_allowed:
            transition_support[k] += 1

        missing_allowed = (allowed - present_allowed)
        bnum = int(nums[ri])
        for k in missing_allowed:
            transition_missing_bases[k].append(bnum)

    if len(allowed) == 0:
        raise RuntimeError("Nenhuma transição atende ao filtro global (MIN_CONTEXTS/MAX_MEAN_ABS_DELTA_PNLDD).")

    common_ratio = len(common_allowed) / len(allowed)
    if common_ratio < MIN_COMMON_ALLOWED_RATIO:
        raise RuntimeError(
            "Cobertura insuficiente de transições comuns entre bases. "
            f"Aprovadas globais: {len(allowed)} | "
            f"Comuns entre bases: {len(common_allowed)} | "
            f"% aprovadas presentes em todos os bases: {common_ratio:.2%} | "
            f"Qtd de bases avaliados: {len(base_idx)} | "
            f"Mínimo exigido: {MIN_COMMON_ALLOWED_RATIO:.2%}."
        )

    ranking = []

    # Diagnóstico de cobertura/vizinhança por base
    base_diag = []
    fail_no_cand_1_3 = 0
    fail_no_valid_neigh = 0
    fail_min_neighbors = 0

    for ri in base_idx:
        bvec = M[ri]
        diffmask = M != bvec
        diffcnt = diffmask.sum(axis=1)

        # candidato difere em 1..3 parâmetros
        cand = all_idx[(diffcnt >= 1) & (diffcnt <= 3)]
        cand_n = int(len(cand))
        neigh = []

        for ci in cand:
            dcount = int(diffcnt[ci])
            dpos = np.where(diffmask[ci])[0]
            ok = True

            for j in dpos:
                pid = pids[j]
                bv = int(bvec[j])
                cv = int(M[ci, j])

                # precisa ser adjacente
                lo, up = adj_by_pid[pid].get(bv, (None, None))
                if cv != lo and cv != up:
                    ok = False
                    break

                # transição precisa estar no conjunto comum a todos os bases
                v1, v2 = (bv, cv) if bv < cv else (cv, bv)
                if (pid, v1, v2) not in common_allowed:
                    ok = False
                    break

            if ok:
                neigh.append((ci, dcount))

        neigh_n = int(len(neigh))
        base_diag.append((ri, cand_n, neigh_n))

        if cand_n == 0:
            fail_no_cand_1_3 += 1
        elif neigh_n == 0:
            fail_no_valid_neigh += 1
        elif neigh_n < MIN_NEIGHBORS:
            fail_min_neighbors += 1

        if neigh_n >= MIN_NEIGHBORS:
            w = np.array([1.0 / dc for _, dc in neigh], dtype=np.float64)
            deltas = np.array([abs(pnls[ci] - pnls[ri]) for ci, _ in neigh], dtype=np.float64)
            wmad = float((w * deltas).sum() / w.sum())
            ranking.append((ri, neigh_n, wmad))

    ranking.sort(key=lambda x: (x[2], -x[1], int(nums[x[0]])))

    with open(OUT_CSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["rank", "numero", "neighbors_n", "wmad_pnl", "pnl", "sharpe", "drawdown"])
        for i, (ri, nn, wmad) in enumerate(ranking, start=1):
            sh = "" if sharpes[ri] is None else f"{sharpes[ri]:.8f}"
            w.writerow([
                i,
                int(nums[ri]),
                nn,
                f"{wmad:.8f}",
                f"{pnls[ri]:.8f}",
                sh,
                f"{dds[ri]:.8f}",
            ])

    # Relatório completo de cobertura das transições necessárias para TODOS os bases
    # (transições com missing_count > 0 são as que faltam para cobertura 100% entre os bases)
    with open(OUT_TRANSITIONS_COVERAGE_TSV, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow([
            "pid", "param_name", "v1", "v2", "present_count", "missing_count", "present_ratio",
            "is_common_to_all_bases", "missing_base_numeros"
        ])
        cov_rows = []
        for (pid, v1, v2), supp in transition_support.items():
            missing = transition_missing_bases[(pid, v1, v2)]
            miss_n = len(missing)
            ratio = (supp / len(base_idx)) if len(base_idx) > 0 else 0.0
            is_common = 1 if (pid, v1, v2) in common_allowed else 0
            cov_rows.append((pid, v1, v2, supp, miss_n, ratio, is_common, missing))

        # prioridade: menor missing (mais perto de completar), depois maior ratio
        cov_rows.sort(key=lambda x: (x[4], -x[5], x[0], x[1], x[2]))

        for pid, v1, v2, supp, miss_n, ratio, is_common, missing in cov_rows:
            w.writerow([
                pid,
                param_name.get(pid, ""),
                v1,
                v2,
                supp,
                miss_n,
                f"{ratio:.8f}",
                is_common,
                "|".join(str(n) for n in missing),
            ])

    print(f"Arquivo gerado: {OUT_CSV}")
    print(f"Linhas: {len(ranking)}")
    print(f"Transições globais filtradas (allowed): {len(allowed)}")
    print(f"Relatório de cobertura de transições: {OUT_TRANSITIONS_COVERAGE_TSV}")
    print(f"Transições comuns a todos os bases (common_allowed): {len(common_allowed)}")
    print(f"Cobertura common/allowed: {common_ratio:.2%} (mínimo exigido: {MIN_COMMON_ALLOWED_RATIO:.2%})")
    print(f"Bases avaliados: {len(base_idx)}")

    # Diagnóstico: transições quase completas (presentes em quase todos os bases)
    if len(base_idx) > 0 and len(allowed) > 0:
        near = []
        for k, supp in transition_support.items():
            ratio = supp / len(base_idx)
            if ratio >= NEAR_COMPLETE_MIN_RATIO and ratio < 1.0:
                miss = len(base_idx) - supp
                near.append((ratio, supp, miss, k))

        near.sort(key=lambda x: (-x[0], x[2], x[3]))
        top_near = near[:TOP_NEAR_COMPLETE_TRANSITIONS]

        print(
            f"Transições quase completas (>= {NEAR_COMPLETE_MIN_RATIO:.0%} e <100%): "
            f"{len(near)}"
        )
        if top_near:
            print(
                f"Top {len(top_near)} quase completas (ratio, presentes, faltantes, pid, v1, v2):"
            )
            for ratio, supp, miss, (pid, v1, v2) in top_near:
                print(
                    f"  ratio={ratio:.2%} | present={supp} | missing={miss} | "
                    f"pid={pid} | v1={v1} | v2={v2}"
                )
        else:
            # fallback: mostrar as mais próximas, mesmo abaixo do threshold NEAR_COMPLETE_MIN_RATIO
            closest = []
            for k, supp in transition_support.items():
                ratio = supp / len(base_idx)
                miss = len(base_idx) - supp
                if ratio < 1.0:
                    closest.append((ratio, supp, miss, k))
            closest.sort(key=lambda x: (-x[0], x[2], x[3]))
            top_closest = closest[:TOP_NEAR_COMPLETE_TRANSITIONS]
            print(
                f"Nenhuma transição atingiu {NEAR_COMPLETE_MIN_RATIO:.0%}. "
                f"Top {len(top_closest)} mais próximas de completar:"
            )
            for ratio, supp, miss, (pid, v1, v2) in top_closest:
                print(
                    f"  ratio={ratio:.2%} | present={supp} | missing={miss} | "
                    f"pid={pid} | v1={v1} | v2={v2}"
                )

    if len(ranking) == 0:
        print("DIAGNÓSTICO: nenhuma base atingiu os critérios de vizinhança.")
        print(f"- Sem candidatos com 1..3 diferenças: {fail_no_cand_1_3}")
        print(f"- Com candidatos, mas 0 vizinhos válidos (adjacência + common_allowed): {fail_no_valid_neigh}")
        print(f"- Com vizinhos válidos, porém abaixo de MIN_NEIGHBORS={MIN_NEIGHBORS}: {fail_min_neighbors}")

        neigh_counts = np.array([n for _, _, n in base_diag], dtype=np.int64) if base_diag else np.array([], dtype=np.int64)
        cand_counts = np.array([c for _, c, _ in base_diag], dtype=np.int64) if base_diag else np.array([], dtype=np.int64)
        if len(base_diag) > 0:
            print(
                "- Distribuição de vizinhos válidos por base "
                f"(min/p25/med/p75/max): "
                f"{int(neigh_counts.min())}/"
                f"{int(np.percentile(neigh_counts, 25))}/"
                f"{int(np.percentile(neigh_counts, 50))}/"
                f"{int(np.percentile(neigh_counts, 75))}/"
                f"{int(neigh_counts.max())}"
            )
            print(
                "- Distribuição de candidatos 1..3 diferenças por base "
                f"(min/p25/med/p75/max): "
                f"{int(cand_counts.min())}/"
                f"{int(np.percentile(cand_counts, 25))}/"
                f"{int(np.percentile(cand_counts, 50))}/"
                f"{int(np.percentile(cand_counts, 75))}/"
                f"{int(cand_counts.max())}"
            )

            # Top bases mais próximas de passar no critério MIN_NEIGHBORS
            top = sorted(base_diag, key=lambda x: (-x[2], int(nums[x[0]])))[:10]
            print("- Top 10 bases por vizinhos válidos (mesmo sem passar MIN_NEIGHBORS):")
            for ri, cand_n, neigh_n in top:
                print(f"  numero={int(nums[ri])} | cand_1a3={cand_n} | neigh_valid={neigh_n}")


if __name__ == "__main__":
    main()
