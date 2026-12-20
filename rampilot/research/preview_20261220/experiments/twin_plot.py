from match_twin import *
import matplotlib.pyplot as plt

x = record["today"]
j = np.searchsorted(x[:, 0], 960)
w = x[j - 95 : j + 1800][None]
o = simulate(w, grid())
y = o["lane"][:, 0, 1]
t = np.arange(1800) / 10
fig, ax = plt.subplots(2, 1, figsize=(11, 5.7), gridspec_kw={"height_ratios": [1, 1.6]})
fig.subplots_adjust(top=0.74, left=0.095, right=0.97, bottom=0.13, hspace=0.62)
fig.text(
    0.04,
    0.925,
    "In-Flight Comp left the repeated swings in place",
    fontsize=19,
    weight="bold",
    color="#14293f",
)
fig.text(
    0.04,
    0.862,
    "December 20    /    9:16–9:19 AM    /    62 mph    /    Lane position relative to the detected center",
    fontsize=11,
    color="#485d6b",
)
for a, start, end in [(ax[0], 0, 180), (ax[1], 15, 55)]:
    a.axhline(0, lw=0.8, color="#91a1ac")
    a.fill_between(
        t,
        *np.percentile(y, [0, 100], axis=0),
        color="#d07418",
        alpha=0.22,
        label="24-model range"
    )
    a.plot(t, o["lane"][0, 0, 0], lw=1.6, color="#154575", label="Recorded")
    a.plot(
        t, np.median(y, 0), color="#b74a0a", lw=1.5, ls="--", label="Simulated median"
    )
    a.set_xlim(start, end)
    a.set_ylabel("Offset (cm)")
    a.set_ylim(-52, 30)
    a.spines[["top", "right", "left"]].set_visible(False)
    a.grid(axis="y", color="#dde4ea", lw=0.5)
    a.tick_params(length=0)
ax[1].set_title(
    "Detail   /   9:16:15–9:16:55 AM", loc="left", fontsize=11, weight="bold"
)
ax[1].set_xlabel("Seconds after 9:16 AM")
ax[0].legend(loc="lower left", bbox_to_anchor=(0, 1.01), ncol=3, frameon=False)
fig.savefig("Ram_Twin.png", dpi=170)
