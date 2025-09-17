
import os, re
from typing import List, Dict
import numpy as np
import matplotlib.pyplot as plt

# ---------------------- Config ----------------------
FIG_DIR = "figures"
os.makedirs(FIG_DIR, exist_ok=True)

LIGHT_LOGS  = ["light_1.log", "light_2.log", "light_3.log", "light.log"]
STRONG_LOGS = ["strong_1.log", "strong_2.log", "strong_3.log", "strong.log"]
SERVER_STATS = "server_stats.log"

# ---------------------- Helpers ----------------------
STIME_SUMMARY_RE = re.compile(
    r"(?P<conns>\d+)\s+connections\s+in\s+(?P<secs>\d+(?:\.\d+)?)s;\s*(?P<cps>\d+(?:\.\d+)?)\s+connections/user\s+sec(?:,\s*bytes\s+read\s+(?P<bytes_total>\d+))?",
    re.IGNORECASE
)
BPC_RE = re.compile(r"(?P<bpc>\d+)\s+bytes\s+read\s+per\s+connection", re.IGNORECASE)

def parse_stime_file(path: str) -> List[Dict]:
    """Parse an openssl s_time log file; return list of runs with cps and bytes/connection."""
    runs = []
    if not os.path.isfile(path):
        return runs
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()

    for m in STIME_SUMMARY_RE.finditer(text):
        cps = float(m.group("cps"))
        conns = int(m.group("conns"))
        # Try to find "bytes read per connection" shortly after the summary line
        snippet = text[m.end(): m.end()+300]
        bpc = 0
        bpc_m = BPC_RE.search(snippet)
        if bpc_m:
            bpc = int(bpc_m.group("bpc"))
        else:
            total = m.group("bytes_total")
            if total is not None and conns > 0:
                bpc = int(round(int(total) / conns))
        runs.append({"cps": cps, "bpc": bpc})
    return runs

def gather_runs(files: List[str], profile: str) -> List[Dict]:
    out, ridx = [], 0
    for fname in files:
        if not os.path.isfile(fname): 
            continue
        for r in parse_stime_file(fname):
            out.append({
                "run_id": f"{profile[0].upper()}{ridx}",
                "profile": profile,
                "cps": r["cps"],
                "bpc": r["bpc"],
                "source": fname
            })
            ridx += 1
    return out

def t_critical_95(df: int) -> float:
    """Two-sided 95% t critical; small lookup + normal fallback."""
    table = {
        1:12.706, 2:4.303, 3:3.182, 4:2.776, 5:2.571, 6:2.447, 7:2.365, 8:2.306,
        9:2.262, 10:2.228, 11:2.201, 12:2.179, 13:2.160, 14:2.145, 15:2.131,
        16:2.120, 17:2.110, 18:2.101, 19:2.093, 20:2.086, 25:2.060, 30:2.042
    }
    if df in table:
        return table[df]
    return 1.96 if df > 30 else 2.086  # rough fallback

def ci95_halfwidth(values: np.ndarray) -> float:
    n = len(values)
    if n < 2: return 0.0
    s = values.std(ddof=1)
    return t_critical_95(n-1) * (s / np.sqrt(n))

# ---------------------- Server stats parser ----------------------
CPU_RE = re.compile(r"(?P<cpu>\d+(?:\.\d+)?)%")
MEM_RE = re.compile(r"(?P<mem>\d+(?:\.\d+)?)MiB", re.IGNORECASE)
NET_RE = re.compile(r"(?P<in>\d+)\s*MB\s*/\s*(?P<out>\d+)\s*MB", re.IGNORECASE)

def parse_server_stats(path: str):
    cpu, mem, net_in, net_out = [], [], [], []
    if not os.path.isfile(path):
        return cpu, mem, net_in, net_out
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            cm = CPU_RE.search(line)
            mm = MEM_RE.search(line)
            nm = NET_RE.search(line)
            if cm: cpu.append(float(cm.group("cpu")))
            if mm: mem.append(float(mm.group("mem")))
            if nm:
                net_in.append(float(nm.group("in")))
                net_out.append(float(nm.group("out")))
    n = min(len(cpu), len(mem), len(net_in), len(net_out))
    return cpu[:n], mem[:n], net_in[:n], net_out[:n]

# ---------------------- Plotters (matplotlib only) ----------------------
def plot_box_cps(strong: List[float], light: List[float], outpath: str):
    data, labels = [], []
    if strong: data.append(strong); labels.append("Strong (AES-256-GCM)")
    if light:  data.append(light);  labels.append("Light (AES-128-GCM)")
    if not data: return
    plt.figure(figsize=(6,4))
    plt.boxplot(data, labels=labels)
    plt.ylabel("Connections per second (cps)")
    plt.title("Handshake Throughput Distributions")
    plt.tight_layout()
    plt.savefig(outpath, dpi=300)
    plt.close()

def plot_mean_ci_cps(strong: List[float], light: List[float], outpath: str, title="Mean cps with 95% CI"):
    labels, means, errs = [], [], []
    if strong:
        s = np.array(strong); labels.append("Strong (AES-256-GCM)")
        means.append(s.mean()); errs.append(ci95_halfwidth(s))
    if light:
        l = np.array(light); labels.append("Light (AES-128-GCM)")
        means.append(l.mean()); errs.append(ci95_halfwidth(l))
    if not labels: return
    x = np.arange(len(labels))
    plt.figure(figsize=(6,4))
    plt.bar(x, means, yerr=errs, capsize=6)
    plt.xticks(x, labels, rotation=0)
    plt.ylabel("Connections per second (cps)")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(outpath, dpi=300)
    plt.close()

def plot_scatter_cps(strong: List[float], light: List[float], outpath: str):
    if not strong and not light: return
    plt.figure(figsize=(6,4))
    if strong:
        xs = np.zeros(len(strong))
        plt.scatter(xs, strong, s=40, alpha=0.85, label="Strong")
    if light:
        xl = np.ones(len(light))
        plt.scatter(xl, light, s=40, alpha=0.85, label="Light")
    plt.xticks([0,1], ["Strong","Light"])
    plt.ylabel("Connections per second (cps)")
    plt.title("Per-Run cps (trials by profile)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(outpath, dpi=300)
    plt.close()

def plot_cpu_timeseries(cpu: List[float], outpath: str):
    if not cpu: return
    t = np.arange(len(cpu))
    plt.figure(figsize=(7,3.8))
    plt.plot(t, cpu, linewidth=1.5)
    plt.xlabel("Sample index")
    plt.ylabel("CPU (%)")
    plt.title("Server CPU% Over Time During Benches")
    plt.tight_layout()
    plt.savefig(outpath, dpi=300)
    plt.close()

def plot_net_cumulative(net_in: List[float], net_out: List[float], outpath: str):
    if not net_in or not net_out: return
    t = np.arange(len(net_in))
    plt.figure(figsize=(7,3.8))
    plt.plot(t, net_in, linewidth=1.5, label="Net In (MB)")
    plt.plot(t, net_out, linewidth=1.5, label="Net Out (MB)")
    plt.xlabel("Sample index")
    plt.ylabel("Cumulative MB")
    plt.title("Cumulative Network I/O")
    plt.legend()
    plt.tight_layout()
    plt.savefig(outpath, dpi=300)
    plt.close()

def plot_bytes_per_conn(all_bpc: List[int], outpath: str):
    if not all_bpc: return
    x = np.arange(len(all_bpc))
    plt.figure(figsize=(6,4))
    plt.plot(x, all_bpc, marker="o", linewidth=1.5)
    plt.xlabel("Run index")
    plt.ylabel("Bytes per connection")
    plt.title("Bytes per Connection Across Runs")
    plt.tight_layout()
    plt.savefig(outpath, dpi=300)
    plt.close()

# ---------------------- Main ----------------------
def main():
    # Parse logs
    light_rows  = gather_runs(LIGHT_LOGS,  "light")
    strong_rows = gather_runs(STRONG_LOGS, "strong")
    strong_cps = [r["cps"] for r in strong_rows]
    light_cps  = [r["cps"] for r in light_rows]
    all_bpc    = [r["bpc"] for r in (strong_rows + light_rows) if r["bpc"] is not None]

    # Graphs from cps
    plot_box_cps(strong_cps, light_cps, os.path.join(FIG_DIR, "figure_cps_box.png"))
    plot_mean_ci_cps(strong_cps, light_cps, os.path.join(FIG_DIR, "figure_mean_cps_ci.png"))
    plot_scatter_cps(strong_cps, light_cps, os.path.join(FIG_DIR, "figure_cps_scatter.png"))

    # Bytes/connection graph (flat 0 for handshake-only; >0 when -www enabled)
    plot_bytes_per_conn(all_bpc, os.path.join(FIG_DIR, "figure_bytes_per_connection.png"))

    # Server telemetry graphs
    cpu, mem, net_in, net_out = parse_server_stats(SERVER_STATS)
    plot_cpu_timeseries(cpu, os.path.join(FIG_DIR, "figure_cpu_timeseries.png"))
    plot_net_cumulative(net_in, net_out, os.path.join(FIG_DIR, "figure_net_cumulative.png"))

    # Console summary
    def brief(name, arr):
        return f"{name}: n={len(arr)}, mean={np.mean(arr):.1f}, sd={np.std(arr, ddof=1):.1f}" if len(arr)>1 else f"{name}: n={len(arr)}"
    if strong_cps or light_cps:
        print(brief("Strong cps", np.array(strong_cps)) if strong_cps else "Strong cps: n=0")
        print(brief("Light  cps", np.array(light_cps))  if light_cps  else "Light  cps: n=0")
    if cpu:
        print(f"CPU%: peak={max(cpu):.1f}, mean={np.mean(cpu):.1f}")
    if mem:
        print(f"Mem MiB: min={min(mem):.3f}, max={max(mem):.3f}")
    if net_in and net_out:
        print(f"Net MB: Δin={net_in[-1]-net_in[0]:.1f}, Δout={net_out[-1]-net_out[0]:.1f}")
    print(f"Saved figures in: {FIG_DIR}")

if __name__ == "__main__":
    main()




